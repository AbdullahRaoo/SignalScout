"""Polite HTTP client: robots.txt compliance, per-domain rate limiting, 24h cache.

Every outbound fetch in SignalScout goes through PoliteClient. It obeys
robots.txt (fail-open only when robots.txt itself is missing), throttles to
<=1 request/second per domain, sends a real identifying User-Agent, and caches
GET responses for 24h in a local SQLite file.
"""

from __future__ import annotations

import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

import requests
import requests_cache

from ..config import PROJECT_ROOT, Settings, settings as default_settings


@dataclass
class FetchResult:
    ok: bool
    status: int = 0
    text: str = ""
    url: str = ""  # final URL after redirects
    from_cache: bool = False
    blocked_by_robots: bool = False
    throttled: bool = False
    error: str = ""
    json: Optional[object] = None


# Some hosts ask for more headroom than the default 1 req/s (GDELT ~1 per 5s).
DOMAIN_INTERVALS = {"api.gdeltproject.org": 6.0}


@dataclass
class PoliteClient:
    settings: Settings = default_settings
    min_interval: float = 1.0  # seconds between network requests per domain
    _last_net: dict = field(default_factory=dict)
    _robots: dict = field(default_factory=dict)
    _session: Optional[requests_cache.CachedSession] = None

    def __post_init__(self) -> None:
        self._session = requests_cache.CachedSession(
            cache_name=str(PROJECT_ROOT / "http_cache"),
            backend="sqlite",
            expire_after=86_400,  # 24h
            allowable_methods=("GET",),
            stale_if_error=True,
        )
        self._session.headers.update({"User-Agent": self.settings.user_agent})

    # ---- robots.txt ----------------------------------------------------
    def _robots_for(self, url: str) -> Optional[urllib.robotparser.RobotFileParser]:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base in self._robots:
            return self._robots[base]
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(base + "/robots.txt",
                             headers={"User-Agent": self.settings.user_agent}, timeout=10)
            if r.status_code >= 400:
                rp = None  # no robots.txt -> allow (standard convention)
            else:
                rp.parse(r.text.splitlines())
        except requests.RequestException:
            rp = None
        self._robots[base] = rp
        return rp

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        if rp is None:
            return True
        return rp.can_fetch(self.settings.user_agent, url)

    # ---- rate limiting -------------------------------------------------
    def _interval(self, domain: str) -> float:
        return DOMAIN_INTERVALS.get(domain, self.min_interval)

    def _throttle(self, domain: str) -> None:
        last = self._last_net.get(domain, 0.0)
        wait = self._interval(domain) - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)

    # ---- fetch ---------------------------------------------------------
    def get(self, url: str, *, as_json: bool = False, timeout: int = 30,
            allow_redirects: bool = True) -> FetchResult:
        domain = urlparse(url).netloc
        if not self.allowed(url):
            return FetchResult(ok=False, url=url, blocked_by_robots=True,
                               error="disallowed by robots.txt")

        r = None
        for attempt in range(2):  # one retry on a transient 429/5xx
            self._throttle(domain)
            try:
                r = self._session.get(url, timeout=timeout, allow_redirects=allow_redirects)
            except requests.RequestException as e:
                return FetchResult(ok=False, url=url, error=str(e))
            if not getattr(r, "from_cache", False):
                self._last_net[domain] = time.monotonic()
            if r.status_code in (429, 503) and attempt == 0:
                time.sleep(self._interval(domain))
                continue
            break

        from_cache = getattr(r, "from_cache", False)

        result = FetchResult(
            ok=r.status_code < 400,
            status=r.status_code,
            url=str(r.url),
            from_cache=from_cache,
        )
        if not result.ok:
            result.error = f"HTTP {r.status_code}"
            return result
        # Some APIs (GDELT) answer HTTP 200 with a plain-text throttle notice
        # instead of JSON, so status alone is not enough to trust a response.
        if as_json:
            try:
                result.json = r.json()
            except ValueError:
                snippet = (r.text or "")[:160].replace("\n", " ")
                result.ok = False
                result.throttled = "limit requests" in snippet.lower()
                result.error = ("rate-limited by host" if result.throttled
                                else f"non-JSON response: {snippet}")
        else:
            result.text = r.text
        return result


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
