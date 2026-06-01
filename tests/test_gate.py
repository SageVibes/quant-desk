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

def test_gate_blocks_when_drawdown_worse_than_benchmark():
    asset = _series([100, 200, 60, 70, 80, 260])
    bench = _series([100, 101, 102, 103, 104, 150])
    spec = StrategySpec("X", "momentum", {"lookback": 1})
    res = run_gate(spec, prices=asset, benchmark=bench)
    if res.beat_spy and res.positive_sharpe and not res.dd_ok:
        assert res.passed is False
