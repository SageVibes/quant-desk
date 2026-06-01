from dataclasses import dataclass, field
from typing import Optional
import pandas as pd
from .spec import StrategySpec
from .strategies import build_signal
from .metrics import stats
from .data import load_prices

@dataclass
class GateResult:
    spec: StrategySpec
    window_start: str          # full data window (for context)
    window_end: str
    strat_stats: dict          # OUT-OF-SAMPLE, net of trading costs
    bench_stats: dict          # OUT-OF-SAMPLE SPY (buy & hold)
    beat_spy: bool
    positive_sharpe: bool
    dd_ok: bool
    passed: bool
    hold_stats: dict = field(default_factory=dict)   # OOS buy & hold the same stock
    oos_start: str = ""        # held-out test window actually judged
    oos_end: str = ""
    cost_bps: float = 0.0      # round-trip-ish cost charged per position change
    n_trades: int = 0          # position changes within the OOS window


def run_gate(spec: StrategySpec, window: str = "2y",
             prices: Optional[pd.Series] = None,
             benchmark: Optional[pd.Series] = None,
             cost_bps: float = 10.0,
             oos_fraction: float = 0.5) -> GateResult:
    """Walk-forward, cost-aware backtest gate.

    The strategy's signal is computed on the FULL price history (so indicators
    have their warm-up), but the PASS/FAIL decision is made only on the held-out
    final ``oos_fraction`` of the window — data the strategy's verdict was not
    chosen from. Trading costs of ``cost_bps`` are charged on every position
    change. PASS requires, ON THE OUT-OF-SAMPLE SLICE, all of: beat SPY total
    return, positive Sharpe, and max drawdown no worse than buy-and-holding the
    same stock. This blocks strategies that only look good in-sample.

    prices/benchmark may be injected (tests); otherwise loaded from yfinance.
    """
    px = prices if prices is not None else load_prices(spec.ticker, window)
    spy = benchmark if benchmark is not None else load_prices("SPY", window)
    spy = spy.reindex(px.index).ffill()

    asset_ret = px.pct_change().fillna(0.0)
    pos = build_signal(spec, px)                       # uses full history for indicators
    trades = pos.diff().abs().fillna(0.0)              # 1.0 each time we enter/exit
    cost_rate = cost_bps / 10000.0
    strat_ret = pos * asset_ret - trades * cost_rate   # net of trading costs
    spy_ret = spy.pct_change().fillna(0.0)

    # Held-out out-of-sample slice = the final oos_fraction of the window.
    n = len(px)
    split = int(n * (1.0 - oos_fraction))
    if n - split < 2:        # series too short to split — judge on the whole thing
        split = 0
    sl = slice(split, None)

    oos_strat = strat_ret.iloc[sl]
    oos_asset = asset_ret.iloc[sl]
    oos_spy = spy_ret.iloc[sl]
    oos_index = px.index[sl]

    strat_equity = (1 + oos_strat).cumprod()
    spy_equity = (1 + oos_spy).cumprod()
    hold_equity = (1 + oos_asset).cumprod()            # buy & hold the same stock, OOS

    s = stats(strat_equity, oos_strat)
    b = stats(spy_equity, oos_spy)
    h = stats(hold_equity, oos_asset)

    beat = s["total_return"] > b["total_return"]       # return vs SPY (out-of-sample)
    pos_sharpe = s["sharpe"] > 0
    dd_ok = s["max_drawdown"] >= h["max_drawdown"]      # calmer than holding the stock
    passed = beat and pos_sharpe and dd_ok

    return GateResult(
        spec=spec,
        window_start=str(px.index[0].date()),
        window_end=str(px.index[-1].date()),
        strat_stats=s, bench_stats=b, hold_stats=h,
        beat_spy=beat, positive_sharpe=pos_sharpe, dd_ok=dd_ok, passed=passed,
        oos_start=str(oos_index[0].date()), oos_end=str(oos_index[-1].date()),
        cost_bps=cost_bps, n_trades=int(trades.iloc[sl].sum()),
    )
