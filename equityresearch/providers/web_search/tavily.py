"""Tavily implementation."""

from typing import Any

from tavily import TavilyClient

from equityresearch.providers.web_search.base import SearchResult, WebSearchProvider


class TavilySearchProvider(WebSearchProvider):
    """Web search via Tavily."""

    name = "tavily"

    def __init__(self, api_key: str) -> None:
        self._client = TavilyClient(api_key=api_key)

    def search(
        self,
        query: str,
        max_results: int = 5,
        *,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> list[SearchResult]:
        """Runs a web search."""
        kwargs: dict[str, Any] = {"max_results": max_results}
        if include_domains:
            kwargs["include_domains"] = include_domains
        if exclude_domains:
            kwargs["exclude_domains"] = exclude_domains
        resp = self._client.search(query, **kwargs)
        return [
            SearchResult(
                title=r.get("title", ""),
                url=r["url"],
                content=r.get("content", ""),
                score=r.get("score"),
                published_date=r.get("published_date"),
            )
            for r in resp.get("results", [])
        ]
