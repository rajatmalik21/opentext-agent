
"""Public OpenText Developer Portal documentation search client.

Indexes public dx_document results only. Uses the existing polite HTTP
transport, robots.txt checks, caching, and retry behaviour.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode, urljoin

from .client import ClientConfig, FetchResult, SearchClient
from .normalize import clean_text

DEVELOPER_PORTAL = "https://developer.opentext.com"
SEARCH_PATH = "/dxse/api/v1/devex/search"


def _as_object(value: Any) -> dict[str, Any]:
    """Decode rawResult when the API returns it as a JSON string."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except ValueError:
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def _first_text(*values: Any) -> str:
    """Return the first useful text value."""
    for value in values:
        if isinstance(value, str) and value.strip():
            return clean_text(value)
    return ""


def _extract_results(payload: Any) -> tuple[list[dict[str, Any]], int | None]:
    """Read the Developer Portal's nested search response."""
    if not isinstance(payload, dict):
        return [], None

    results = payload.get("results", {})
    if not isinstance(results, dict):
        return [], None

    all_results = results.get("all_results", {})
    if not isinstance(all_results, dict):
        return [], None

    content = all_results.get("content", [])
    if not isinstance(content, list):
        return [], None

    total = all_results.get("totalElements")
    if not isinstance(total, int):
        total = all_results.get("total")
    if not isinstance(total, int):
        total = None

    normalized: list[dict[str, Any]] = []

    for result in content:
        if not isinstance(result, dict):
            normalized.append({})
            continue

        raw = _as_object(result.get("rawResult"))

        # Preserve page length for pagination, but do not index non-documents.
        if raw.get("type") not in {"dx_document", "dx_api_spec_operation"}:
            normalized.append({})
            continue

        title = _first_text(
            result.get("resultTitle"),
            raw.get("display_name"),
            raw.get("name"),
        )

        raw_url = _first_text(
            result.get("resultUrl"),
            raw.get("devPathPermalink"),
        )
        if not title or not raw_url:
            normalized.append({})
            continue

        url = urljoin(DEVELOPER_PORTAL + "/", raw_url)

        # allContent contains the full article body, including code examples.
        body = _first_text(
            raw.get("allContent"),
            result.get("summary"),
            raw.get("description"),
        )

        product = _first_text(
            raw.get("productName"),
            raw.get("product_name"),
            raw.get("productDisplayName"),
            result.get("sourceName"),
        )

        normalized.append(
            {
                "id": str(raw.get("id") or url),
                "title": title,
                "url": url,
                "summary": body,
                "product": product or None,
                "type": "developer documentation",
            }
        )

    return normalized, total


class DeveloperDocsClient(SearchClient):
    """Search public OpenText Developer Portal documentation."""

    def __init__(self, config: ClientConfig | None = None, **kwargs: Any) -> None:
        if config is None:
            config = ClientConfig(base_url=DEVELOPER_PORTAL)
        super().__init__(config=config, **kwargs)

    def fetch_page(
        self, start: int, max_results: int, text: str = "*"
    ) -> FetchResult:
        # The shared ingestion pipeline uses 1-based page positions.
        # The Developer Portal API uses a zero-based itemOffset.
        params = {
            "q": text if text != "*" else "Content Server",
            "aggregateResults": "true",
            "pageSize": str(max_results),
            "itemOffset": str(max(0, start - 1)),
        }
        query = urlencode(params)
        path_q = f"{SEARCH_PATH}?{query}"
        url = self.config.base_url.rstrip("/") + path_q

        self._check_robots(path_q)

        cached = self._cache_get(url)
        if cached is not None:
            payload = cached
            from_cache = True
        else:
            response = self._send(url)
            try:
                payload = response.json()
            except ValueError as exc:
                raise ValueError(
                    "Developer Portal search response was not valid JSON"
                ) from exc
            self._cache_put(url, payload)
            from_cache = False

        items, total = _extract_results(payload)

        # Adapt the portal response to the existing generic ingestion pipeline.
        adapted_payload = {"results": items, "total": total}
        return FetchResult(url, adapted_payload, from_cache)
