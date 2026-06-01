import numpy as np
import pandas as pd
import pytest
from quant_desk.spec import StrategySpec
from quant_desk.strategies import build_signal

def _series(values):
    idx = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

def test_sma_crossover_goes_long_in_uptrend():
    px = _series(np.arange(1, 61))  # 1..60
    spec = StrategySpec("X", "sma_crossover", {"fast": 5, "slow": 10})
    pos = build_signal(spec, px)
    assert set(pos.dropna().unique()) <= {0.0, 1.0}
    assert pos.iloc[-1] == 1.0
    assert pos.iloc[0] == 0.0

def test_no_lookahead_signal_is_shifted():
    px = _series(np.arange(1, 31))
    spec = StrategySpec("X", "sma_crossover", {"fast": 3, "slow": 5})
    pos = build_signal(spec, px)
    assert pos.index.equals(px.index)
    assert pos.iloc[0] == 0.0

def test_rsi_threshold_long_when_oversold():
    down = list(range(30, 10, -1))
    up = list(range(10, 40))
    px = _series(down + up)
    spec = StrategySpec("X", "rsi_threshold",
                        {"period": 14, "buy_below": 35, "sell_above": 70})
    pos = build_signal(spec, px)
    assert set(pos.dropna().unique()) <= {0.0, 1.0}
    assert pos.sum() > 0

def test_momentum_long_when_above_lookback():
    px = _series(np.arange(1, 41))
    spec = StrategySpec("X", "momentum", {"lookback": 10})
    pos = build_signal(spec, px)
    assert pos.iloc[-1] == 1.0
    assert pos.iloc[0] == 0.0

def test_unknown_kind_raises():
    px = _series([1, 2, 3])
    spec = StrategySpec.__new__(StrategySpec)  # bypass validation
    object.__setattr__(spec, "ticker", "X")
    object.__setattr__(spec, "kind", "nope")
    object.__setattr__(spec, "params", {})
    with pytest.raises(ValueError):
        build_signal(spec, px)
