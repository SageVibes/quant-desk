import numpy as np
import pandas as pd
from quant_desk.spec import StrategySpec
from quant_desk.gate import run_gate, GateResult

def _series(values, start="2024-01-01"):
    idx = pd.date_range(start, periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

def test_gate_passes_when_strategy_beats_flat_benchmark():
    asset = _series(np.linspace(100, 200, 120))
    bench = _series(np.full(120, 100.0))
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert isinstance(res, GateResult)
    assert res.beat_spy is True
    assert res.positive_sharpe is True
    assert res.passed is True

def test_gate_blocks_when_strategy_loses_to_benchmark():
    asset = _series(np.linspace(100, 95, 120))
    bench = _series(np.linspace(100, 150, 120))
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert res.beat_spy is False
    assert res.passed is False

def test_drawdown_measured_against_holding_the_stock():
    # Stock climbs, then crashes, then partly recovers. A momentum rule exits
    # during the decline, so the STRATEGY's drawdown is shallower than (or equal
    # to) buy-and-holding the same stock. The gate compares drawdown to holding
    # the stock (hold_stats), not to the flat SPY benchmark.
    asset = _series([100, 110, 125, 140, 150, 90, 70, 60, 75, 95, 120, 150])
    bench = _series(np.full(len(asset.values), 100.0))
    spec = StrategySpec("X", "momentum", {"lookback": 3})
    res = run_gate(spec, prices=asset, benchmark=bench)
    # hold_stats is populated and reflects buy-and-hold the underlying
    assert res.hold_stats and "max_drawdown" in res.hold_stats
    # holding the stock through the crash is at least as deep as the timed strategy
    assert res.hold_stats["max_drawdown"] <= res.strat_stats["max_drawdown"]
    # therefore the drawdown criterion (calmer than holding) is satisfied
    assert res.dd_ok is True
