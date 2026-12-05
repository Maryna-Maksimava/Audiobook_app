"""Events between services: outbox row in the caller's transaction, relay loop publishes to RabbitMQ.

Exchange `audiobook.events` (topic, durable). Routing key = topic (`book.uploaded`).
Message id = outbox row id = event id (the consumer's inbox key). Header `trace_id`.
"""
import asyncio
import json
import logging

import aio_pika
from psycopg.types.json import Jsonb

from . import log

EXCHANGE = "audiobook.events"
lg = logging.getLogger("events")


async def emit(conn, topic: str, payload: dict) -> None:
    """Call inside the transaction that changes the state the event reports."""
    await conn.execute("insert into outbox (topic, payload, trace_id) values (%s, %s, %s)",
                       (topic, Jsonb(payload), log.trace_id.get()))


async def relay(pool, amqp_url: str, idle_s: float = 0.5) -> None:
    """At-least-once: a row is marked published only after the broker confirmed it."""
    while True:
        try:
            mq = await aio_pika.connect_robust(amqp_url)
            async with mq:
                ch = await mq.channel(publisher_confirms=True)
                ex = await ch.declare_exchange(EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True)
                while True:
                    async with pool.connection() as c:
                        rows = await (await c.execute(
                            "select id, topic, payload, trace_id from outbox where published_at is null "
                            "order by created_at limit 50 for update skip locked")).fetchall()
                        for r in rows:
                            await ex.publish(aio_pika.Message(
                                body=json.dumps(r["payload"]).encode(),
                                message_id=str(r["id"]), type=r["topic"],
                                content_type="application/json",
                                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                                headers={"trace_id": r["trace_id"] or "-"}), routing_key=r["topic"])
                            tok = log.trace_id.set(r["trace_id"] or "-")
                            lg.info("published %s %s", r["topic"], r["id"])
                            log.trace_id.reset(tok)
                        if rows:
                            await c.execute("update outbox set published_at = now() where id = any(%s)",
                                            ([r["id"] for r in rows],))
                    if not rows:
                        await asyncio.sleep(idle_s)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            lg.warning("relay: %s; retry in 2 s", e)
            await asyncio.sleep(2)


async def consume(pool, amqp_url: str, queue: str, handlers: dict) -> None:
    """One durable queue per service, bound to the topics it handles.

    Per message, one transaction: insert the event id into `inbox`; if it was new, run the handler.
    The ack is sent after the commit, so a crash in between redelivers and the inbox row skips it.
    A handler that raises: the message goes back to the queue after 1 s (no dead-letter queue yet).
    """
    while True:
        try:
            mq = await aio_pika.connect_robust(amqp_url)
            async with mq:
                ch = await mq.channel()
                await ch.set_qos(prefetch_count=10)
                ex = await ch.declare_exchange(EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True)
                q = await ch.declare_queue(queue, durable=True)
                for topic in handlers:
                    await q.bind(ex, topic)
                async with q.iterator() as it:
                    async for m in it:
                        tok = log.trace_id.set(str((m.headers or {}).get("trace_id", "-")))
                        try:
                            async with pool.connection() as c:
                                cur = await c.execute(
                                    "insert into inbox (event_id) values (%s) on conflict do nothing",
                                    (m.message_id,))
                                if cur.rowcount:
                                    await handlers[m.routing_key](c, json.loads(m.body))
                                    lg.info("handled %s %s", m.routing_key, m.message_id)
                                else:
                                    lg.info("duplicate %s %s skipped", m.routing_key, m.message_id)
                            await m.ack()
                        except Exception:
                            lg.exception("handler failed: %s %s", m.routing_key, m.message_id)
                            await asyncio.sleep(1)
                            await m.nack(requeue=True)
                        finally:
                            log.trace_id.reset(tok)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            lg.warning("consume: %s; retry in 2 s", e)
            await asyncio.sleep(2)
