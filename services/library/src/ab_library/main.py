from ab_common.app import create_app

from . import books

app = create_app("library", routers=[books.router], outbox=True)
