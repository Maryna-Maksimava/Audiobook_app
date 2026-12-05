from ab_common.app import create_app

from . import books, text

app = create_app("library", routers=[books.router, text.router], outbox=True, consume={
    "book.extracted": text.on_book_extracted,
    "book.extract_failed": text.on_book_extract_failed,
})
