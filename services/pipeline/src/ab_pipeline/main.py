from ab_common.app import create_app

from . import jobs

DESCRIPTION = """Job queue of the processing stages (extract → analyse → annotate → synth) and the
protocol the workers use to take and report jobs.

A worker asks for a job (`claim`), gets a lease, extends it with `heartbeat` while it works, and ends with
`complete` or `fail`. A lease that is not extended runs out and the job goes back to the queue; after
3 failed attempts, or at once when the worker says a retry cannot help, the job fails. A worker that lost its
lease gets `409` and drops its work. Called by the workers only, not by the web app.

Details and diagrams: `docs/as-built.md` §8."""

TAGS = [{"name": "worker protocol", "description": "claim, heartbeat, complete, fail"},
        {"name": "debug", "description": "views for tests and the developer"},
        {"name": "health", "description": "service check"}]

app = create_app("pipeline", routers=[jobs.router], outbox=True, description=DESCRIPTION, tags=TAGS,
                 consume={"book.uploaded": jobs.on_book_uploaded,
                          "book.voices_set": jobs.on_book_voices_set,
                          "book.deleted": jobs.on_book_deleted,
                          "segment.wanted": jobs.on_segment_wanted},
                 tasks=[jobs.sweeper])
