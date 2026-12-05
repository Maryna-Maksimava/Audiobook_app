"""JSON log lines; every line carries service + trace id."""
import contextvars
import json
import logging
import sys
import time

trace_id: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")


class _Json(logging.Formatter):
    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, r: logging.LogRecord) -> str:
        d = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(r.created)) + f".{int(r.msecs):03d}Z",
            "lvl": r.levelname,
            "svc": self.service,
            "trace": trace_id.get(),
            "log": r.name,
            "msg": r.getMessage(),
        }
        if r.exc_info:
            d["exc"] = self.formatException(r.exc_info)
        return json.dumps(d, ensure_ascii=False)


def setup(service: str, level: str = "INFO") -> None:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(_Json(service))
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)   # one line per poll otherwise
    for n in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(n)
        lg.handlers[:] = []
        lg.propagate = True
