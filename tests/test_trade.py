import pytest
from quant_desk.spec import StrategySpec
from quant_desk.gate import GateResult
from quant_desk.trade import place_paper_order, TradeBlocked

def _result(passed):
    return GateResult(
        spec=StrategySpec("AAPL", "momentum", {"lookback": 10}),
        window_start="2025-06-02", window_end="2026-06-01",
        strat_stats={"total_return": 0.7, "sharpe": 1.1, "max_drawdown": -0.1},
        bench_stats={"total_return": 0.4, "sharpe": 0.9, "max_drawdown": -0.2},
        beat_spy=True, positive_sharpe=True, dd_ok=True, passed=passed,
    )

def test_blocked_when_gate_failed():
    with pytest.raises(TradeBlocked):
        place_paper_order(_result(passed=False), qty=1, keys=None)

def test_dry_run_when_no_keys_but_gate_passed():
    msg = place_paper_order(_result(passed=True), qty=1, keys=None)
    assert "DRY RUN" in msg.upper()
    assert "AAPL" in msg

def test_calls_alpaca_when_keys_present(monkeypatch):
    calls = {}
    class FakeClient:
        def __init__(self, *a, **k): pass
        def submit_order(self, order_data):
            calls["submitted"] = order_data
            return type("O", (), {"id": "fake-123"})()
    import quant_desk.trade as trade
    monkeypatch.setattr(trade, "_make_client", lambda keys: FakeClient())
    monkeypatch.setattr(trade, "_market_order",
                        lambda ticker, qty: {"symbol": ticker, "qty": qty})
    msg = place_paper_order(_result(passed=True), qty=2,
                            keys={"key": "k", "secret": "s"})
    assert calls["submitted"]["symbol"] == "AAPL"
    assert "fake-123" in msg
