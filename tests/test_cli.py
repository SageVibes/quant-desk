import json
import numpy as np
import pandas as pd
import pytest
from quant_desk import cli

def _series(values):
    idx = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

@pytest.fixture(autouse=True)
def fake_data(monkeypatch):
    def fake_load(ticker, period="1y"):
        if ticker == "SPY":
            return _series(np.full(120, 100.0))
        return _series(np.linspace(100, 200, 120))
    monkeypatch.setattr("quant_desk.gate.load_prices", fake_load)

def test_backtest_default_strategy_prints_verdict(capsys):
    rc = cli.main(["backtest", "AAPL"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Safety gate" in out
    assert "PASS" in out.upper() or "BLOCK" in out.upper()

def test_backtest_accepts_spec_json(capsys):
    spec = json.dumps({"ticker": "AAPL", "kind": "momentum",
                       "params": {"lookback": 5}})
    rc = cli.main(["backtest", "AAPL", "--spec", spec])
    assert rc == 0
    assert "Safety gate" in capsys.readouterr().out

def test_trade_blocked_exits_nonzero(capsys, monkeypatch):
    def losing(ticker, period="1y"):
        if ticker == "SPY":
            return _series(np.linspace(100, 200, 120))
        return _series(np.linspace(100, 90, 120))
    monkeypatch.setattr("quant_desk.gate.load_prices", losing)
    rc = cli.main(["trade", "AAPL", "--paper"])
    assert rc == 1
    assert "BLOCK" in capsys.readouterr().out.upper()
