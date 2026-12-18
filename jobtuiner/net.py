"""Polite HTTP client: per-host rate limit, retries with backoff, honest User-Agent."""
from __future__ import annotations

import threading
import time
from urllib.parse import urlparse

import requests


class FetchError(RuntimeError):
    pass


class Http:
    def __init__(self, user_agent: str, min_interval: float = 1.0, timeout: float = 30.0):
        self.user_agent = user_agent
        self.min_interval = float(min_interval)
        self.timeout = float(timeout)
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept": "application/json, application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
            }
        )
        self._lock = threading.Lock()
        self._host_state: dict[str, tuple[threading.Lock, float]] = {}
        self._blocks: dict[str, int] = {}
        self.request_count = 0

    def _host_lock(self, host: str) -> threading.Lock:
        with self._lock:
            if host not in self._host_state:
                self._host_state[host] = (threading.Lock(), 0.0)
            return self._host_state[host][0]

    def _wait_turn(self, host: str) -> None:
        lock = self._host_lock(host)
        with lock:
            with self._lock:
                _, last = self._host_state[host]
            now = time.monotonic()
            wait = self.min_interval - (now - last)
            if wait > 0:
                time.sleep(wait)
            with self._lock:
                _, last = self._host_state[host]
                self._host_state[host] = (lock, time.monotonic())

    def get(self, url: str) -> requests.Response:
        host = urlparse(url).netloc.lower()
        if self._blocks.get(host, 0) >= 3:
            raise FetchError(f"{host}: disabled for this run after 3 consecutive blocks")
        last_exc: Exception | None = None
        for attempt in range(3):
            self._wait_turn(host)
            try:
                self.request_count += 1
                resp = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as exc:
                last_exc = exc
                time.sleep(2.0 * (attempt + 1))
                continue
            if resp.status_code == 200:
                with self._lock:
                    self._blocks[host] = 0
                return resp
            if resp.status_code in (429, 403, 401):
                with self._lock:
                    self._blocks[host] = self._blocks.get(host, 0) + 1
                if resp.status_code == 429 and attempt < 2:
                    time.sleep(8.0 * (attempt + 1))
                    continue
                raise FetchError(f"HTTP {resp.status_code} for {url}")
            if resp.status_code >= 500 and attempt < 2:
                time.sleep(3.0 * (attempt + 1))
                continue
            raise FetchError(f"HTTP {resp.status_code} for {url}")
        raise FetchError(f"request failed for {url}: {last_exc}")

    def get_json(self, url: str):
        resp = self.get(url)
        try:
            return resp.json()
        except ValueError as exc:
            raise FetchError(f"invalid JSON from {url}: {exc}") from exc

    def get_text(self, url: str) -> str:
        resp = self.get(url)
        resp.encoding = resp.encoding or "utf-8"
        return resp.text
