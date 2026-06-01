from dataclasses import dataclass
from typing import Optional
import pandas as pd
from .spec import StrategySpec
from .strategies import build_signal
from .metrics import stats
from .data import load_prices

@dataclass
class GateResult:
    spec: StrategySpec
    window_start: str
    window_end: str
    strat_stats: dict
    bench_stats: dict
    beat_spy: bool
    positive_sharpe: bool
    dd_ok: bool
    passed: bool

def run_gate(spec: StrategySpec, window: str = "1y",
             prices: Optional[pd.Series] = None,
             benchmark: Optional[pd.Series] = None) -> GateResult:
    """Backtest spec deterministically; decide PASS/FAIL on three criteria.

    PASS requires ALL of: beat SPY total return, positive Sharpe,
    max drawdown no worse than SPY's. prices/benchmark may be injected
    (tests); otherwise loaded from yfinance.
    """
    px = prices if prices is not None else load_prices(spec.ticker, window)
    spy = benchmark if benchmark is not None else load_prices("SPY", window)
    spy = spy.reindex(px.index).ffill()

    asset_ret = px.pct_change().fillna(0.0)
    pos = build_signal(spec, px)
    strat_ret = pos * asset_ret
    strat_equity = (1 + strat_ret).cumprod()

    spy_ret = spy.pct_change().fillna(0.0)
    spy_equity = (1 + spy_ret).cumprod()

    s = stats(strat_equity, strat_ret)
    b = stats(spy_equity, spy_ret)

    beat = s["total_return"] > b["total_return"]
    pos_sharpe = s["sharpe"] > 0
    dd_ok = s["max_drawdown"] >= b["max_drawdown"]
    passed = beat and pos_sharpe and dd_ok

    return GateResult(
        spec=spec,
        window_start=str(px.index[0].date()),
        window_end=str(px.index[-1].date()),
        strat_stats=s, bench_stats=b,
        beat_spy=beat, positive_sharpe=pos_sharpe, dd_ok=dd_ok, passed=passed,
    )
