import numpy as np
import pandas as pd
from quant_desk.metrics import stats

def _equity_from_returns(rets):
    idx = pd.date_range("2024-01-01", periods=len(rets), freq="D")
    r = pd.Series(rets, index=idx, dtype=float)
    return (1 + r).cumprod(), r

def test_total_return_positive():
    eq, r = _equity_from_returns([0.01] * 10)
    s = stats(eq, r)
    assert s["total_return"] > 0.09
    assert s["max_drawdown"] == 0.0

def test_drawdown_is_negative_after_a_fall():
    eq, r = _equity_from_returns([0.10, -0.20, 0.05])
    s = stats(eq, r)
    assert s["max_drawdown"] < 0.0

def test_sharpe_zero_when_no_volatility():
    eq, r = _equity_from_returns([0.0] * 10)
    s = stats(eq, r)
    assert s["sharpe"] == 0.0
