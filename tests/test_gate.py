import numpy as np
import pandas as pd
from quant_desk.spec import StrategySpec
from quant_desk.gate import run_gate, GateResult

def _series(values, start="2024-01-01"):
    idx = pd.date_range(start, periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

def test_gate_passes_when_strategy_beats_flat_benchmark_out_of_sample():
    # Asset rises through both halves; SPY flat. Out-of-sample (2nd half) the
    # strategy is long an uptrend and beats the flat index -> PASS.
    asset = _series(np.linspace(100, 300, 240))
    bench = _series(np.full(240, 100.0))
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert isinstance(res, GateResult)
    assert res.beat_spy is True
    assert res.positive_sharpe is True
    assert res.passed is True
    assert res.oos_start and res.oos_end          # an out-of-sample window was judged

def test_gate_blocks_when_strategy_loses_to_benchmark():
    asset = _series(np.linspace(100, 95, 240))    # drifts down
    bench = _series(np.linspace(100, 160, 240))   # index up
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert res.beat_spy is False
    assert res.passed is False

def test_walk_forward_blocks_in_sample_only_winner():
    # Looks great in the FIRST half (rallies 100->200) then rolls over in the
    # HELD-OUT second half (200->110). SPY climbs steadily throughout. A trend
    # strategy that shone in-sample fails out-of-sample -> BLOCKED. This is the
    # XOM problem the walk-forward gate is designed to catch.
    first = np.linspace(100, 200, 120)
    second = np.linspace(200, 110, 120)
    asset = _series(np.concatenate([first, second]))
    bench = _series(np.linspace(100, 180, 240))   # index up in the OOS half too
    spec = StrategySpec("X", "sma_crossover", {"fast": 10, "slow": 30})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert res.beat_spy is False                  # judged on the failing 2nd half
    assert res.passed is False

def test_transaction_costs_reduce_strategy_return():
    # A choppy series makes an SMA crossover trade repeatedly; charging cost per
    # trade must lower the net return, and trades must be counted.
    rng = np.random.default_rng(0)
    chop = 100 + np.cumsum(rng.normal(0, 2, 240))
    asset = _series(chop)
    bench = _series(np.full(240, 100.0))
    spec = StrategySpec("X", "sma_crossover", {"fast": 5, "slow": 15})
    free = run_gate(spec, prices=asset, benchmark=bench, cost_bps=0.0)
    pricey = run_gate(spec, prices=asset, benchmark=bench, cost_bps=300.0)
    assert pricey.n_trades > 0
    assert pricey.strat_stats["total_return"] < free.strat_stats["total_return"]

def test_drawdown_measured_against_holding_the_stock():
    # Stock climbs, crashes, partly recovers across a long-enough window that the
    # out-of-sample slice still captures the dynamic. The strategy's drawdown is
    # compared to buy-and-holding the same stock (hold_stats), not to SPY.
    base = list(np.linspace(100, 160, 80)) + list(np.linspace(160, 80, 80)) + \
        list(np.linspace(80, 150, 80))
    asset = _series(base)
    bench = _series(np.full(len(base), 100.0))
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert res.hold_stats and "max_drawdown" in res.hold_stats
    assert res.hold_stats["max_drawdown"] <= res.strat_stats["max_drawdown"]
    assert res.dd_ok is True
