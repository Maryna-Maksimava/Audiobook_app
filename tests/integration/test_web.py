"""The gateway serves the web app (S6): index.html for the app's own paths, hashed assets cached for good,
unknown /api/ paths still 404."""
import re

import httpx

from tests.integration.conftest import GATEWAY


def test_app_paths_answer_index_html():
    for path in ("/", "/books/00000000-0000-0000-0000-000000000000", "/about", "/new"):
        r = httpx.get(GATEWAY + path)
        assert r.status_code == 200 and '<div id="app">' in r.text, path
        assert r.headers["cache-control"] == "no-cache"


def test_assets_are_cached_and_api_misses_stay_404():
    html = httpx.get(GATEWAY + "/").text
    js = re.search(r'src="(/assets/[^"]+\.js)"', html).group(1)
    r = httpx.get(GATEWAY + js)
    assert r.status_code == 200 and "immutable" in r.headers["cache-control"]
    assert "javascript" in r.headers["content-type"]
    assert httpx.get(GATEWAY + "/assets/nosuch.js").status_code == 404
    assert httpx.get(GATEWAY + "/api/nosuch/x").status_code == 404
