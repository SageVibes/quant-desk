import json
import pytest
from quant_desk.spec import StrategySpec, SpecError

def test_roundtrip_sma():
    spec = StrategySpec(ticker="AAPL", kind="sma_crossover",
                        params={"fast": 20, "slow": 50})
    s = spec.to_json()
    back = StrategySpec.from_json(s)
    assert back == spec
    assert json.loads(s)["kind"] == "sma_crossover"

def test_from_json_rejects_unknown_kind():
    bad = '{"ticker": "AAPL", "kind": "astrology", "params": {}}'
    with pytest.raises(SpecError):
        StrategySpec.from_json(bad)

def test_from_json_rejects_missing_params():
    bad = '{"ticker": "AAPL", "kind": "sma_crossover", "params": {"fast": 20}}'
    with pytest.raises(SpecError):
        StrategySpec.from_json(bad)  # slow missing
