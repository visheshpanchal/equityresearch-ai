from datetime import date

import pandas as pd
import pytest

from equityresearch.providers.market_data import (
    MarketDataProvider,
    get_market_data_provider,
    yahoo,
)
from equityresearch.providers.market_data.yahoo import YFinanceProvider
from equityresearch.providers.web_search import get_web_search_provider


def test_market_data_factory_default() -> None:
    assert isinstance(get_market_data_provider(), YFinanceProvider)


def test_market_data_factory_unknown() -> None:
    with pytest.raises(ValueError):
        get_market_data_provider("nope")


def test_yfinance_maps_history(monkeypatch: pytest.MonkeyPatch) -> None:
    df = pd.DataFrame(
        {"Open": [1.0], "High": [2.0], "Low": [0.5], "Close": [1.5], "Volume": [100]},
        index=pd.DatetimeIndex(["2025-01-02"]),
    )

    class FakeTicker:
        def __init__(self, _: str) -> None: ...
        def history(self, **_: object) -> pd.DataFrame:
            return df

    monkeypatch.setattr(yahoo.yf, "Ticker", FakeTicker)
    bars = YFinanceProvider().get_price_history("AAPL")
    assert bars[0].date == date(2025, 1, 2)
    assert bars[0].close == 1.5


def test_web_search_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "")
    with pytest.raises(ValueError):
        get_web_search_provider("tavily")


def test_market_data_is_abstract() -> None:
    with pytest.raises(TypeError):
        MarketDataProvider()  # type: ignore[abstract]
