import pandas as pd
import yfinance as yf

def load_prices(ticker: str, period: str = "1y") -> pd.Series:
    """Daily adjusted-close series for one ticker. Free, no API key."""
    df = yf.download(ticker, period=period, interval="1d",
                     auto_adjust=True, progress=False)
    if df.empty:
        raise ValueError(f"no data for {ticker!r} (check the symbol)")
    return df["Close"].squeeze()
