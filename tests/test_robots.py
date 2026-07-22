"""robots.txt compliance — the client must refuse disallowed paths."""

from __future__ import annotations

import pytest

from signalscout.sources import http as http_mod
from signalscout.sources.http import PoliteClient

GOOGLE_NEWS_ROBOTS = """User-agent: *
Disallow: /
Allow: /$
Allow: /topics/
"""

PERMISSIVE_ROBOTS = """User-agent: *
Disallow: /private/
"""


class _FakeResp:
    def __init__(self, text="", status=200):
        self.text = text
        self.status_code = status


@pytest.fixture
def client(monkeypatch):
    c = PoliteClient()
    c.min_interval = 0.0  # no sleeping in tests

    class _Boom:
        def get(self, *a, **k):
            raise AssertionError("network must not be touched for a blocked URL")

    c._session = _Boom()
    return c


def _serve_robots(monkeypatch, body: str, status: int = 200):
    monkeypatch.setattr(http_mod.requests, "get",
                        lambda *a, **k: _FakeResp(body, status))


def test_disallowed_path_is_blocked(monkeypatch, client):
    _serve_robots(monkeypatch, GOOGLE_NEWS_ROBOTS)
    assert client.allowed("https://news.google.com/rss/search?q=x") is False


def test_blanket_disallow_is_treated_conservatively(monkeypatch, client):
    """`Disallow: /` followed by `Allow:` lines blocks everything.

    urllib.robotparser applies the FIRST matching rule rather than the longest
    one, so a blanket disallow wins. That is stricter than the RFC, and we keep
    it deliberately: over-blocking costs us a source (an honest abstention),
    while under-blocking would mean fetching something we were asked not to.
    """
    _serve_robots(monkeypatch, GOOGLE_NEWS_ROBOTS)
    assert client.allowed("https://news.google.com/topics/tech") is False


def test_missing_robots_fails_open(monkeypatch, client):
    _serve_robots(monkeypatch, "", status=404)
    assert client.allowed("https://api.example.com/v1/jobs") is True


def test_unrelated_path_allowed(monkeypatch, client):
    _serve_robots(monkeypatch, PERMISSIVE_ROBOTS)
    assert client.allowed("https://example.com/public/data") is True
    assert client.allowed("https://example.com/private/data") is False


def test_get_on_blocked_url_never_hits_network(monkeypatch, client):
    """The fake session raises if touched — so this passing proves we bailed early."""
    _serve_robots(monkeypatch, GOOGLE_NEWS_ROBOTS)
    res = client.get("https://news.google.com/rss/search?q=x")
    assert res.ok is False
    assert res.blocked_by_robots is True
