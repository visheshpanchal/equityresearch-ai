"""Market data provider interface. Subclass to add a new data source."""

from abc import ABC, abstractmethod
from datetime import date

from pydantic import BaseModel


class PriceBar(BaseModel):
    """One OHLCV bar."""

    ticker: str
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


class CompanyProfile(BaseModel):
    """Basic company metadata."""

    ticker: str
    name: str | None = None
    sector: str | None = None
    industry: str | None = None
    exchange: str | None = None
    currency: str | None = None
    market_cap: float | None = None
    summary: str | None = None


class MarketDataProvider(ABC):
    """Source of prices and company data."""

    name: str

    @abstractmethod
    def get_price_history(
        self,
        ticker: str,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[PriceBar]:
        """Fetches historical OHLCV bars.

        Args:
            ticker: Exchange symbol, e.g. `AAPL` or `RELIANCE.NS`.
            start: First date (inclusive). Provider default if None.
            end: Last date (exclusive). Today if None.
            interval: Bar size, e.g. `1d`, `1wk`.

        Returns:
            Bars sorted by date ascending.
        """

    @abstractmethod
    def get_company_profile(self, ticker: str) -> CompanyProfile:
        """Fetches company metadata for `ticker`."""
