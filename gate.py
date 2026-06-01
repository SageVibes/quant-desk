"""
quant-desk gate — proof spike.

Takes a STRATEGY SPEC (the kind a Claude Code subagent desk would emit),
backtests it deterministically on free yfinance data with plain pandas,
and decides PASS/FAIL vs buying-and-holding SPY.

No API key. No paid data. No vectorbt. Every number is explainable.
"""
import sys
import yfinance as yf
import numpy as np
import pandas as pd


def load_prices(ticker: str, period: str = "1y") -> pd.Series:
    """Daily adjusted close for one ticker."""
    df = yf.download(ticker, period=period, interval="1d",
                     auto_adjust=True, progress=False)
    if df.empty:
        raise SystemExit(f"no data for {ticker}")
    return df["Close"].squeeze()


def sma_crossover_signal(px: pd.Series, fast: int, slow: int) -> pd.Series:
    """Strategy spec -> position series (1 = long, 0 = flat).

    This is the deterministic rule the LLM desk would design once.
    Long when fast SMA is above slow SMA, flat otherwise.
    """
    fast_ma = px.rolling(fast).mean()
    slow_ma = px.rolling(slow).mean()
    pos = (fast_ma > slow_ma).astype(float)
    return pos.shift(1).fillna(0.0)  # act next bar — no look-ahead


def stats(equity: pd.Series, daily_ret: pd.Series) -> dict:
    total_ret = equity.iloc[-1] / equity.iloc[0] - 1.0
    sharpe = 0.0
    if daily_ret.std() > 0:
        sharpe = np.sqrt(252) * daily_ret.mean() / daily_ret.std()
    roll_max = equity.cummax()
    max_dd = ((equity - roll_max) / roll_max).min()
    return {"total_return": total_ret, "sharpe": sharpe, "max_drawdown": max_dd}


def backtest(ticker: str, fast: int = 20, slow: int = 50) -> None:
    px = load_prices(ticker)
    spy = load_prices("SPY").reindex(px.index).ffill()

    asset_ret = px.pct_change().fillna(0.0)
    pos = sma_crossover_signal(px, fast, slow)
    strat_ret = pos * asset_ret
    strat_equity = (1 + strat_ret).cumprod()

    spy_ret = spy.pct_change().fillna(0.0)
    spy_equity = (1 + spy_ret).cumprod()

    s = stats(strat_equity, strat_ret)
    b = stats(spy_equity, spy_ret)

    beat_spy = s["total_return"] > b["total_return"]
    positive_sharpe = s["sharpe"] > 0
    passed = beat_spy and positive_sharpe

    print(f"\n  STRATEGY: SMA {fast}/{slow} crossover on {ticker}")
    print(f"  WINDOW:   {px.index[0].date()} -> {px.index[-1].date()} "
          f"({len(px)} trading days)\n")
    print(f"  {'metric':<16}{ticker:>12}{'SPY (hold)':>14}")
    print(f"  {'-'*42}")
    print(f"  {'total return':<16}{s['total_return']:>11.1%}{b['total_return']:>14.1%}")
    print(f"  {'sharpe':<16}{s['sharpe']:>12.2f}{b['sharpe']:>14.2f}")
    print(f"  {'max drawdown':<16}{s['max_drawdown']:>11.1%}{b['max_drawdown']:>14.1%}")
    print(f"\n  GATE: beat SPY? {beat_spy}   positive Sharpe? {positive_sharpe}")
    print(f"  {'>>> PASS — trade unlocked' if passed else '>>> FAIL — trade blocked'}\n")


if __name__ == "__main__":
    backtest(sys.argv[1] if len(sys.argv) > 1 else "AAPL")
