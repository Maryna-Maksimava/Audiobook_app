"""OpenAPI 3.0 documents: the 3.1 -> 3.0 rewrite, validity, and docs/api/ in step with the code."""
import importlib
import json
import pathlib

import pytest
from openapi_spec_validator import validate

from ab_common.openapi import downgrade

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("export_openapi", ROOT / "tools" / "export_openapi.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


def test_nullable_forms():
    doc = downgrade({"openapi": "3.1.0", "components": {"schemas": {"B": {"properties": {
        "title": {"anyOf": [{"type": "string"}, {"type": "null"}], "title": "Title"},
        "failure": {"anyOf": [{"$ref": "#/components/schemas/F"}, {"type": "null"}]},
        "n": {"type": ["integer", "null"]},
        "x": {"anyOf": [{"type": "string"}, {"type": "integer"}, {"type": "null"}]},
    }}}}})
    p = doc["components"]["schemas"]["B"]["properties"]
    assert doc["openapi"] == "3.0.3"
    assert p["title"] == {"type": "string", "title": "Title", "nullable": True}
    assert p["failure"] == {"allOf": [{"$ref": "#/components/schemas/F"}], "nullable": True}
    assert p["n"] == {"type": "integer", "nullable": True}
    assert p["x"] == {"anyOf": [{"type": "string"}, {"type": "integer"}], "nullable": True}


def test_const_examples_bounds_binary():
    s = downgrade({"paths": {"/x": {"post": {"requestBody": {"content": {"m": {"schema": {"properties": {
        "k": {"const": "a"}, "e": {"type": "string", "examples": ["one", "two"]},
        "g": {"type": "number", "exclusiveMinimum": 0},
        "f": {"type": "string", "contentMediaType": "application/octet-stream"},
    }}}}}}}}})["paths"]["/x"]["post"]["requestBody"]["content"]["m"]["schema"]["properties"]
    assert s["k"] == {"enum": ["a"]}
    assert s["e"] == {"type": "string", "example": "one"}
    assert s["g"] == {"type": "number", "minimum": 0, "exclusiveMinimum": True}
    assert s["f"] == {"type": "string", "format": "binary"}


def test_property_named_like_a_keyword_is_kept():
    doc = downgrade({"components": {"schemas": {"S": {"properties": {"const": {"type": "string"}}}}}})
    assert doc["components"]["schemas"]["S"]["properties"] == {"const": {"type": "string"}}


@pytest.fixture(scope="module")
def documents():
    return {name: json.loads(text) for name, text in export.documents().items()}


@pytest.mark.parametrize("service", ["auth", "library", "pipeline"])
def test_documents_are_valid_openapi_3_0(documents, service):
    doc = documents[service]
    validate(doc)
    assert doc["openapi"] == "3.0.3" and doc["servers"][0]["url"] == f"/api/{service}"
    assert doc["info"]["description"]
    for path, ops in doc["paths"].items():
        for method, op in ops.items():
            assert op.get("tags"), f"{method} {path} has no tag"
            assert op.get("description") or op.get("summary"), f"{method} {path} has no text"


def test_library_paths_and_shapes(documents):
    doc = documents["library"]
    assert {"/books", "/books/{book_id}", "/books/{book_id}/chapters/{position}"} <= set(doc["paths"])
    assert doc["paths"]["/books/{book_id}"]["delete"]["responses"].keys() >= {"204", "404"}
    assert "/books/{book_id}/manifest" not in doc["paths"]      # removed (D28): the web app reads chapters
    book = doc["components"]["schemas"]["Book"]["properties"]
    assert book["failure"]["nullable"] is True and book["status"]["enum"] == ["uploaded", "extracting",
                                                                             "ready", "failed"]


def test_docs_api_files_match_the_code(documents):
    """docs/api/ is written by `make openapi`; a change of an endpoint without it fails here and in CI."""
    for name, doc in documents.items():
        on_disk = json.loads((ROOT / "docs" / "api" / f"{name}.json").read_text(encoding="utf-8"))
        assert on_disk == doc, f"docs/api/{name}.json is out of date: run `make openapi`"
