"""Yahoo Finance implementation via `yfinance`."""

from datetime import date
from typing import Any

import yfinance as yf

from equityresearch.providers.market_data.base import (
    CompanyProfile,
    MarketDataProvider,
    PriceBar,
)


class YFinanceProvider(MarketDataProvider):
    """Market data from Yahoo Finance."""

    name = "yfinance"

    def get_price_history(
        self,
        ticker: str,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[PriceBar]:
        """Fetches historical OHLCV bars."""
        kwargs: dict[str, Any] = {"interval": interval, "auto_adjust": True}
        if start:
            kwargs["start"] = start
            kwargs["end"] = end
        else:
            kwargs["period"] = "1y"
        df = yf.Ticker(ticker).history(**kwargs)
        return [
            PriceBar(
                ticker=ticker,
                date=idx.date(),
                open=row["Open"],
                high=row["High"],
                low=row["Low"],
                close=row["Close"],
                volume=int(row["Volume"]),
            )
            for idx, row in df.iterrows()
        ]

    def get_company_profile(self, ticker: str) -> CompanyProfile:
        """Fetches company metadata for `ticker`."""
        info = yf.Ticker(ticker).info or {}
        return CompanyProfile(
            ticker=ticker,
            name=info.get("longName") or info.get("shortName"),
            sector=info.get("sector"),
            industry=info.get("industry"),
            exchange=info.get("exchange"),
            currency=info.get("currency"),
            market_cap=info.get("marketCap"),
            summary=info.get("longBusinessSummary"),
        )
