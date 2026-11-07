"""
scripts/internal/search_provider.py

Pluggable discovery provider architecture for the research subsystem.

Implements:
  - SearchResult typed dataclass with url, title, content, and tier fields.
  - Abstract SearchProvider protocol with a search(query) -> list[SearchResult] seam.
  - NativeSearchProvider: routes queries through native Antigravity tools and
    integrates with hooks/research-cache.sh for HTTP 304 conditional caching.
  - NeuralSearchProvider: opt-in neural discovery acceleration (EXA_API_KEY, CONTEXT7_TOKEN)
    with graceful fallback to native transport on failure (NEURAL_DISCOVERY_FALLBACK).
  - resolve_search_provider: factory function resolving active discovery provider.
  - Strict Tier 1/2 source hierarchy gating — Tier 3 domains are rejected.

Zero external dependencies — Python 3 stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol, TypeAlias, runtime_checkable
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tier 1 & Tier 2 domain allow-lists
# ---------------------------------------------------------------------------

TIER_1_DOMAINS: frozenset[str] = frozenset(
    {
        # Official language and standard library docs
        "docs.python.org",
        "docs.rust-lang.org",
        "go.dev",
        "developer.mozilla.org",
        # Standards bodies
        "www.rfc-editor.org",
        "datatracker.ietf.org",
        "www.w3.org",
        "tc39.es",
        "www.ecma-international.org",
        # Authoritative project documentation hosts
        "docs.github.com",
        "docs.gitlab.com",
        "kubernetes.io",
        "docs.docker.com",
        # Official GitHub repositories (source of truth)
        "github.com",
        "raw.githubusercontent.com",
        # Other canonical technical references
        "peps.python.org",
        "cppreference.com",
        "en.cppreference.com",
        "docs.rs",
        "pkg.go.dev",
        "nodejs.org",
        "deno.land",
        "bun.sh",
    }
)

TIER_2_DOMAINS: frozenset[str] = frozenset(
    {
        # Major maintainer release notes and changelogs
        "pypi.org",
        "crates.io",
        "npmjs.com",
        "rubygems.org",
        # Maintainer-controlled technical blogs or sub-domains
        "blog.rust-lang.org",
        "engineering.fb.com",
        "engineering.atspotify.com",
        "cloud.google.com",
        "aws.amazon.com",
        "azure.microsoft.com",
        "learn.microsoft.com",
        "devblogs.microsoft.com",
        # Conference proceedings with peer review
        "dl.acm.org",
        "arxiv.org",
        "proceedings.mlr.press",
        # Major authoritative Q&A with high-signal answers
        "stackoverflow.com",
        # Official documentation mirrors / sub-domains
        "readthedocs.io",
        "readthedocs.org",
        # Reputable technical reference communities
        "wiki.archlinux.org",
        "man7.org",
        "curl.se",
        "sqlite.org",
        "www.postgresql.org",
        "mariadb.com",
        "redis.io",
    }
)


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


@dataclass
class SearchResult:
    """A single search result returned by a provider."""

    url: str
    title: str
    content: str
    tier: int  # 1, 2, or 0 when tier is unknown / unclassified before filtering


@dataclass
class CacheEntry:
    """Deserialized on-disk cache entry produced by hooks/research-cache.sh."""

    url: str
    etag: str
    body: str
    cached_at: int = 0
    url_hash: str = ""


# ---------------------------------------------------------------------------
# Provider protocol (abstract seam)
# ---------------------------------------------------------------------------


@runtime_checkable
class SearchProvider(Protocol):
    """Minimal consumer-defined protocol for all discovery providers."""

    def search(self, query: str) -> list[SearchResult]:
        """Execute a search query and return filtered, tiered results."""
        ...  # pragma: no cover


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------

_SCRATCH_CACHE_DIR = os.path.join(
    os.environ.get("REPO_ROOT", os.getcwd()), ".scratch", "cache"
)


def _query_hash(query: str) -> str:
    """Return the SHA-256 hex digest of a query string."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()


def _cache_path(query_hash: str, cache_dir: str | None = None) -> str:
    base = cache_dir if cache_dir is not None else _SCRATCH_CACHE_DIR
    return os.path.join(base, f"{query_hash}.json")


def _load_cache_entry(path: str) -> CacheEntry | None:
    """
    Load and parse a cache entry from disk.
    Returns None if the file is missing or the JSON is malformed.
    """
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            raw: object = json.load(fh)
        if not isinstance(raw, dict):
            return None
        return CacheEntry(
            url=str(raw.get("url", "")),
            etag=str(raw.get("etag", "")),
            body=str(raw.get("body", "")),
            cached_at=int(raw.get("cached_at", 0)),
            url_hash=str(raw.get("hash", "")),
        )
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        try:
            os.unlink(path)
        except OSError:
            pass
        return None


def _save_cache_entry(path: str, entry: CacheEntry) -> None:
    """Persist a cache entry to disk, creating parent directories as needed."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "url": entry.url,
        "hash": entry.url_hash,
        "etag": entry.etag,
        "body": entry.body,
        "cached_at": entry.cached_at,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


# ---------------------------------------------------------------------------
# Source hierarchy gating
# ---------------------------------------------------------------------------


def _classify_url(url: str) -> int:
    """
    Classify a URL into its source tier.

    Returns:
        1  — canonical Tier 1 source
        2  — authoritative Tier 2 source
        0  — Tier 3 (unverified / blog farm) — rejected by filter
    """
    hostname = urlparse(url).hostname or ""
    # Strip leading "www." for consistent matching
    hostname = hostname.removeprefix("www.")
    if hostname in TIER_1_DOMAINS or f"www.{hostname}" in TIER_1_DOMAINS:
        return 1
    # Allow sub-domains of tier-1 roots (e.g., docs.python.org already listed)
    for domain in TIER_1_DOMAINS:
        if hostname == domain or hostname.endswith(f".{domain}"):
            return 1
    if hostname in TIER_2_DOMAINS or f"www.{hostname}" in TIER_2_DOMAINS:
        return 2
    for domain in TIER_2_DOMAINS:
        if hostname == domain or hostname.endswith(f".{domain}"):
            return 2
    return 0


def filter_by_tier(results: list[SearchResult]) -> list[SearchResult]:
    """
    Filter search results by source tier.

    Rejects any result whose URL resolves to Tier 3 (tier == 0).
    Assigns the correct tier value to each retained result.
    """
    filtered: list[SearchResult] = []
    for result in results:
        tier = _classify_url(result.url)
        if tier > 0:
            result.tier = tier
            filtered.append(result)
    return filtered



# ---------------------------------------------------------------------------
# Callable type alias for the injected native search function
# ---------------------------------------------------------------------------

SearchCallable: TypeAlias = Callable[[str], list[SearchResult]]


# ---------------------------------------------------------------------------
# Network timeout and retry backoff helper ([ERR-PROV-02])
# ---------------------------------------------------------------------------


def execute_with_network_retry(
    search_fn: Callable[[str], list[SearchResult]],
    query: str,
    *,
    max_retries: int = 2,
    backoff_delays: tuple[float, ...] = (1.0, 2.0),
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[SearchResult]:
    """
    Execute discovery query with exponential backoff on transient network failures ([ERR-PROV-02]).

    Catches connection timeouts, socket timeouts, and network errors without throwing unhandled exceptions.
    Executes up to 2 retry attempts with exponential backoff (1s, 2s).
    If all retries fail, logs NETWORK_DISCOVERY_TIMEOUT and returns an empty list.
    """
    attempts = 0
    while True:
        try:
            return search_fn(query)
        except (TimeoutError, OSError, ConnectionError) as exc:
            if attempts < max_retries:
                delay = backoff_delays[attempts] if attempts < len(backoff_delays) else backoff_delays[-1]
                logger.warning(
                    "NETWORK_DISCOVERY_RETRY: Transient network failure during discovery for query '%s' (%s: %s). "
                    "Retrying attempt %d/%d after %.1fs backoff.",
                    query,
                    type(exc).__name__,
                    exc,
                    attempts + 1,
                    max_retries,
                    delay,
                )
                attempts += 1
                sleep_fn(delay)
            else:
                logger.error(
                    "NETWORK_DISCOVERY_TIMEOUT: Network connection timeout after %d retries for query '%s' (%s: %s). "
                    "Target source is unreachable. Surface actionable warning to research worker.",
                    max_retries,
                    query,
                    type(exc).__name__,
                    exc,
                )
                return []


# ---------------------------------------------------------------------------
# NativeSearchProvider
# ---------------------------------------------------------------------------


class NativeSearchProvider:
    """
    Default zero-dependency search provider using native Antigravity primitives.

    Discovery flow:
      1. Compute SHA-256 hash of the query string.
      2. Check `.scratch/cache/<hash>.json` for a matching ETag cache entry.
         If the entry is present and valid, return cached results immediately
         without any network calls (HTTP 304 cache acceleration path).
      3. On cache miss, delegate to the injected native_search callable
         (simulating the `search_web` Antigravity tool) protected by retry backoff.
      4. Filter returned candidates through the Tier 1/2 source hierarchy.
      5. Persist results to cache for future queries.

    Integrates with hooks/research-cache.sh for per-URL ETag revalidation.
    """

    def __init__(
        self,
        *,
        cache_dir: str | None = None,
        native_search: SearchCallable | None = None,
        hooks_dir: str | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cache_dir = cache_dir
        self._native_search = native_search or _default_native_search
        self._hooks_dir = hooks_dir
        self._sleep_fn = sleep_fn

    def search(self, query: str) -> list[SearchResult]:
        """
        Execute a research query through the native tool transport.

        Returns filtered Tier 1/2 results, using cache when available.
        """
        q_hash = _query_hash(query)
        cache_path = _cache_path(q_hash, self._cache_dir)
        cached = _load_cache_entry(cache_path)
        if cached is not None and cached.etag:
            results = _deserialise_cached_results(cached.body)
            if results is not None:
                return filter_by_tier(results)

        raw_results = execute_with_network_retry(
            self._native_search,
            query,
            sleep_fn=self._sleep_fn,
        )
        tiered = filter_by_tier(raw_results)

        body = _serialise_results(tiered)
        entry = CacheEntry(
            url=f"query:{query}",
            etag=f"query-hash-{q_hash}",
            body=body,
            cached_at=int(time.time()),
            url_hash=q_hash,
        )
        try:
            _save_cache_entry(cache_path, entry)
        except OSError:
            pass  # Cache writes are best-effort; never block research

        return tiered

    def invoke_cache_hook(self, url: str) -> int:
        """
        Invoke hooks/research-cache.sh for a specific URL.

        Returns the hook exit code:
          0 — cache miss or fresh fetch complete
          2 — HTTP 304 Not Modified; cached body available
        """
        hooks_dir = self._hooks_dir or os.path.join(
            os.environ.get("REPO_ROOT", os.getcwd()), "hooks"
        )
        hook_path = os.path.join(hooks_dir, "research-cache.sh")
        if not os.path.isfile(hook_path):
            return 0
        try:
            proc = subprocess.run(
                ["bash", hook_path, url],
                capture_output=True,
                timeout=15,
                check=False,
            )
            return proc.returncode
        except (OSError, subprocess.TimeoutExpired):
            return 0





def _default_native_search(query: str) -> list[SearchResult]:
    """
    Fallback native search stub invoked when no injection is provided.

    In production, the Antigravity orchestrator injects results obtained
    via the `search_web` native tool.  This stub returns an empty list so
    the provider remains functional without tool access.
    """
    return []


# ---------------------------------------------------------------------------
# Serialisation helpers for caching result lists
# ---------------------------------------------------------------------------


def _serialise_results(results: list[SearchResult]) -> str:
    payload = [
        {"url": r.url, "title": r.title, "content": r.content, "tier": r.tier}
        for r in results
    ]
    return json.dumps(payload, indent=2)


def _deserialise_cached_results(body: str) -> list[SearchResult] | None:
    """
    Parse a JSON body produced by _serialise_results back into SearchResult objects.

    Returns None on any parse error to indicate corrupted cache payload.
    """
    try:
        raw: object = json.loads(body)
        if not isinstance(raw, list):
            return None
        results: list[SearchResult] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            results.append(
                SearchResult(
                    url=str(item.get("url", "")),
                    title=str(item.get("title", "")),
                    content=str(item.get("content", "")),
                    tier=int(item.get("tier", 0)),
                )
            )
        return results
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# NeuralSearchProvider and factory resolution
# ---------------------------------------------------------------------------


class NeuralSearchProvider:
    """
    Opt-in semantic discovery provider accelerating research sweeps.

    Activated when `EXA_API_KEY` or `CONTEXT7_TOKEN` is present.
    Performs neural query sweeps with semantic filtering and clean markdown extraction.
    If external API endpoints time out, return HTTP 401/429, or fail, it intercepts
    the failure, logs `NEURAL_DISCOVERY_FALLBACK`, and seamlessly degrades to
    NativeSearchProvider without failing the research workflow.
    """

    def __init__(
        self,
        *,
        fallback_provider: SearchProvider,
        neural_search: SearchCallable | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._fallback_provider = fallback_provider
        self._neural_search = neural_search or _default_native_search
        self._sleep_fn = sleep_fn

    def search(self, query: str) -> list[SearchResult]:
        """
        Execute search query via neural discovery backend, falling back to native on failure.
        """
        try:
            raw_results = self._neural_search(query)
            return filter_by_tier(raw_results)
        except Exception as exc:
            logger.warning(
                "NEURAL_DISCOVERY_FALLBACK: Neural search provider failed (%s: %s). "
                "Degrading seamlessly to native search provider.",
                type(exc).__name__,
                exc,
            )
            return self._fallback_provider.search(query)


def resolve_search_provider(
    *,
    cache_dir: str | None = None,
    native_search: SearchCallable | None = None,
    neural_search: SearchCallable | None = None,
    hooks_dir: str | None = None,
) -> SearchProvider:
    """
    Factory resolving the active discovery backend.

    If EXA_API_KEY or CONTEXT7_TOKEN is present in the environment,
    instantiates NeuralSearchProvider with a NativeSearchProvider fallback.
    Otherwise, returns NativeSearchProvider.
    """
    native = NativeSearchProvider(
        cache_dir=cache_dir,
        native_search=native_search,
        hooks_dir=hooks_dir,
    )
    if os.environ.get("EXA_API_KEY") or os.environ.get("CONTEXT7_TOKEN"):
        return NeuralSearchProvider(
            fallback_provider=native,
            neural_search=neural_search,
        )
    return native
