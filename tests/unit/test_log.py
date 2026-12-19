"""ab_common.log: one JSON object per line with service and trace id (as-built.md §3)."""
import json
import logging

from ab_common import log


def test_json_line_carries_service_and_trace(capsys):
    log.setup("library")
    tok = log.trace_id.set("abc123")
    try:
        logging.getLogger("library.books").info("book %s uploaded", "b1")
    finally:
        log.trace_id.reset(tok)
    line = capsys.readouterr().out.strip().splitlines()[-1]
    d = json.loads(line)
    assert d["svc"] == "library" and d["trace"] == "abc123"
    assert d["log"] == "library.books" and d["msg"] == "book b1 uploaded" and d["lvl"] == "INFO"
    assert d["ts"].endswith("Z")


def test_default_trace_and_exception(capsys):
    log.setup("pipeline")
    try:
        raise RuntimeError("bad")
    except RuntimeError:
        logging.getLogger("x").exception("failed")
    d = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert d["trace"] == "-" and "RuntimeError: bad" in d["exc"]


def test_cyrillic_is_not_escaped(capsys):
    log.setup("annotate")
    logging.getLogger("a").info("глава")
    assert "глава" in capsys.readouterr().out
