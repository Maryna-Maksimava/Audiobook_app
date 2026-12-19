"""OpenAPI 3.0 description of a service.

FastAPI writes OpenAPI 3.1 (JSON Schema 2020-12). The project asks for OpenAPI 3.0, and many tools still
read only 3.0, so `downgrade` rewrites the few 3.1 forms that FastAPI and Pydantic produce:

| 3.1                                   | 3.0                                  |
|---------------------------------------|--------------------------------------|
| `anyOf: [X, {type: null}]`            | X + `nullable: true`                 |
| `type: [X, "null"]`                   | `type: X` + `nullable: true`         |
| `const: v`                            | `enum: [v]`                          |
| `examples: [a, …]` (in a schema)      | `example: a`                         |
| `exclusiveMinimum: n` (a number)      | `minimum: n` + `exclusiveMinimum: true` |
| `contentMediaType` / `contentEncoding`| `format: binary`                     |

The result is checked with openapi-spec-validator in `tests/unit/test_openapi.py`. The served
`/openapi.json` and the files in `docs/api/` are the same document.
"""
from typing import Any

from fastapi import FastAPI

OPENAPI_VERSION = "3.0.3"
NULL = {"type": "null"}
# keys whose value is a map of names to schemas (the names are not keywords)
NAMED = {"properties", "patternProperties", "schemas", "definitions", "$defs"}


def _schema(s: dict) -> dict:
    if "anyOf" in s and NULL in s["anyOf"]:
        rest = [x for x in s.pop("anyOf") if x != NULL]
        if len(rest) == 1:
            inner = rest[0]
            if "$ref" in inner:                 # 3.0: siblings of $ref are ignored, so wrap it
                s["allOf"] = [inner]
            else:
                s.update({k: v for k, v in inner.items() if k not in s})
        else:
            s["anyOf"] = rest
        s["nullable"] = True
    if isinstance(s.get("type"), list):
        types = [t for t in s["type"] if t != "null"]
        if len(types) < len(s["type"]):
            s["nullable"] = True
        s["type"] = types[0] if len(types) == 1 else types
    if "const" in s:
        s["enum"] = [s.pop("const")]
    if isinstance(s.get("examples"), list):
        ex = s.pop("examples")
        if ex:
            s.setdefault("example", ex[0])
    for bound, plain in (("exclusiveMinimum", "minimum"), ("exclusiveMaximum", "maximum")):
        if isinstance(s.get(bound), (int, float)) and not isinstance(s.get(bound), bool):
            s[plain] = s[bound]
            s[bound] = True
    if s.pop("contentMediaType", None) is not None or s.pop("contentEncoding", None) is not None:
        s["format"] = "binary"
    return s


def _walk(node: Any, in_schema: bool = False) -> Any:
    if isinstance(node, list):
        return [_walk(x, in_schema) for x in node]
    if not isinstance(node, dict):
        return node
    if in_schema:
        node = _schema(node)
    out = {}
    for k, v in node.items():
        if k in NAMED and isinstance(v, dict):
            out[k] = {name: _walk(sub, True) for name, sub in v.items()}
        elif k in ("schema", "items", "additionalProperties", "not") and isinstance(v, dict):
            out[k] = _walk(v, True)
        elif k in ("anyOf", "oneOf", "allOf", "prefixItems") and isinstance(v, list):
            out[k] = [_walk(x, True) for x in v]
        else:
            out[k] = _walk(v, False)
    return out


def downgrade(doc: dict) -> dict:
    doc = _walk(doc)
    doc["openapi"] = OPENAPI_VERSION
    return doc


def install(app: FastAPI) -> None:
    """Serve the 3.0 document at /openapi.json (Swagger UI at /docs reads it)."""
    plain = app.openapi

    def openapi() -> dict:
        if app.openapi_schema is None:
            app.openapi_schema = downgrade(plain())
        return app.openapi_schema

    app.openapi = openapi
