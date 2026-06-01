from quant_desk.spec import StrategySpec
from quant_desk.gate import GateResult
from quant_desk.narrate import explain_spec, explain_gate

def _result(passed, beat=True, sharpe=True, dd=True):
    return GateResult(
        spec=StrategySpec("AAPL", "sma_crossover", {"fast": 20, "slow": 50}),
        window_start="2025-06-02", window_end="2026-06-01",
        strat_stats={"total_return": 0.19, "sharpe": 1.2, "max_drawdown": -0.16},
        bench_stats={"total_return": 0.29, "sharpe": 2.2, "max_drawdown": -0.09},
        beat_spy=beat, positive_sharpe=sharpe, dd_ok=dd, passed=passed,
    )

def test_explain_spec_is_plain_english():
    spec = StrategySpec("AAPL", "sma_crossover", {"fast": 20, "slow": 50})
    text = explain_spec(spec)
    assert "20" in text and "50" in text
    assert "average" in text.lower()

def test_explain_gate_blocked_states_reason_and_verdict():
    text = explain_gate(_result(passed=False, beat=False))
    assert "BLOCK" in text.upper()
    assert "19" in text and "29" in text

def test_explain_gate_pass_unlocks():
    text = explain_gate(_result(passed=True))
    assert "PASS" in text.upper() or "unlock" in text.lower()
