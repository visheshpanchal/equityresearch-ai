from equityresearch.config import get_settings
from equityresearch.providers.web_search.base import WebSearchProvider
from equityresearch.providers.web_search.tavily import TavilySearchProvider


def get_web_search_provider(name: str | None = None) -> WebSearchProvider:
    """Returns a provider by name, defaulting to `WEB_SEARCH_PROVIDER`."""
    s = get_settings()
    key = name or s.web_search_provider
    if key == TavilySearchProvider.name:
        if not s.tavily_api_key:
            raise ValueError("TAVILY_API_KEY is not set")
        return TavilySearchProvider(s.tavily_api_key.get_secret_value())
    raise ValueError(f"Unknown web search provider {key!r}")
