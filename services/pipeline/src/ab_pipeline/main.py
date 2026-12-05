from ab_common.app import create_app

from . import jobs

app = create_app("pipeline", routers=[jobs.router], outbox=True,
                 consume={"book.uploaded": jobs.on_book_uploaded}, tasks=[jobs.sweeper])
