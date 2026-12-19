"""Worker side of the job protocol (as-built.md §8): claim, heartbeat while working, complete or fail.

A worker is a plain loop, no server. handlers = {kind: fn(job) -> result dict}; an exception fails the attempt.
An exception may carry `code` (reported to the user) and `retry = False` (the job fails at once).
"""
import logging
import os
import socket
import threading
import time

import httpx

from . import log

lg = logging.getLogger("worker")


class Worker:
    def __init__(self, name: str, handlers: dict, models: tuple[str, ...] = (), *,
                 pipeline_url: str | None = None, lease_s: int = 60, idle_s: float = 1.0):
        self.name = f"{name}-{socket.gethostname()}-{os.getpid()}"
        self.handlers, self.models = handlers, list(models)
        self.lease_s, self.idle_s = lease_s, idle_s
        self.http = httpx.Client(base_url=pipeline_url or os.environ["PIPELINE_URL"], timeout=10)
        self.lost = threading.Event()   # set when the lease was lost: a long handler may check it and stop

    def _beat(self, job_id: str, stop: threading.Event) -> None:
        while not stop.wait(self.lease_s / 3):
            try:
                r = self.http.post(f"/jobs/{job_id}/heartbeat", json={"worker": self.name, "lease_s": self.lease_s})
                if r.status_code == 409:
                    lg.warning("job %s: lease lost", job_id)
                    self.lost.set()
                    return
            except httpx.HTTPError as e:
                lg.warning("heartbeat: %s", e)

    def run_one(self) -> bool:
        r = self.http.post("/jobs/claim", json={"worker": self.name, "kinds": list(self.handlers),
                                                 "models": self.models, "lease_s": self.lease_s})
        if r.status_code == 204:
            return False
        r.raise_for_status()
        job = r.json()
        log.trace_id.set(r.headers.get("X-Request-Id", "-"))
        lg.info("job %s (%s) attempt %d", job["id"], job["kind"], job["attempts"])
        self.lost.clear()
        stop = threading.Event()
        threading.Thread(target=self._beat, args=(job["id"], stop), daemon=True).start()
        t0 = time.monotonic()
        try:
            result = self.handlers[job["kind"]](job)
        except Exception as e:
            lg.exception("job %s failed", job["id"])
            stop.set()
            self.http.post(f"/jobs/{job['id']}/fail", json={
                "worker": self.name, "error": f"{type(e).__name__}: {e}"[:500],
                "code": getattr(e, "code", "internal"), "retry": getattr(e, "retry", True)})
            return True
        stop.set()
        r = self.http.post(f"/jobs/{job['id']}/complete", json={"worker": self.name, "result": result})
        lg.info("job %s done in %.1f s -> %d", job["id"], time.monotonic() - t0, r.status_code)
        return True

    def run(self) -> None:
        lg.info("worker %s: kinds %s models %s", self.name, list(self.handlers), self.models)
        while True:
            try:
                if not self.run_one():
                    time.sleep(self.idle_s)
            except httpx.HTTPError as e:
                lg.warning("pipeline not reachable: %s", e)
                time.sleep(3)
