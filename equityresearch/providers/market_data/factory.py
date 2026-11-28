from equityresearch.config import get_settings
from equityresearch.providers.market_data.base import MarketDataProvider
from equityresearch.providers.market_data.yahoo import YFinanceProvider

PROVIDERS: dict[str, type[MarketDataProvider]] = {
    YFinanceProvider.name: YFinanceProvider,
}


def get_market_data_provider(name: str | None = None) -> MarketDataProvider:
    """Returns a provider by name, defaulting to `MARKET_DATA_PROVIDER`."""
    key = name or get_settings().market_data_provider
    try:
        return PROVIDERS[key]()
    except KeyError:
        raise ValueError(f"Unknown market data provider {key!r}") from None
