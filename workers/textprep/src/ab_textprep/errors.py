"""Errors of text extraction with a code the user can be told about (web-api.md §4 `failure`).

`retry = False`: the same file gives the same error, so the job fails at once instead of three times.
An exception that is not one of these is `internal` and is retried (a bug or a passing fault).
"""


class ExtractError(Exception):
    code = "internal"
    retry = True


class BadFile(ExtractError):
    """The file is damaged or is not what its extension says."""
    code = "bad_file"
    retry = False


class NoTextLayer(ExtractError):
    """A PDF without text (a scan). OCR is out of scope (BA US-02)."""
    code = "no_text_layer"
    retry = False


class NotSupported(ExtractError):
    code = "type_not_supported"
    retry = False
