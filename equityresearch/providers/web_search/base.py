"""Web search provider interface. Subclass to add a new search engine."""

from abc import ABC, abstractmethod

from pydantic import BaseModel


class SearchResult(BaseModel):
    """A single web search hit."""

    title: str
    url: str
    content: str
    score: float | None = None
    published_date: str | None = None


class WebSearchProvider(ABC):
    """Searches the web."""

    name: str

    @abstractmethod
    def search(
        self,
        query: str,
        max_results: int = 5,
        *,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> list[SearchResult]:
        """Runs a web search.

        Args:
            query: Search query.
            max_results: Max hits to return.
            include_domains: Restrict results to these domains.
            exclude_domains: Drop results from these domains.

        Returns:
            Hits ordered by relevance.
        """
