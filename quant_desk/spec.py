import json
from dataclasses import dataclass, field
from typing import Dict

class SpecError(ValueError):
    """Raised when a strategy spec is malformed or unsupported."""

# Required param names per strategy kind. Single source of truth.
REQUIRED_PARAMS = {
    "sma_crossover": {"fast", "slow"},
    "rsi_threshold": {"period", "buy_below", "sell_above"},
    "momentum": {"lookback"},
}

@dataclass(frozen=True)
class StrategySpec:
    ticker: str
    kind: str
    params: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        if self.kind not in REQUIRED_PARAMS:
            raise SpecError(f"unknown strategy kind: {self.kind!r}")
        missing = REQUIRED_PARAMS[self.kind] - set(self.params)
        if missing:
            raise SpecError(f"{self.kind} missing params: {sorted(missing)}")

    def to_json(self) -> str:
        return json.dumps(
            {"ticker": self.ticker, "kind": self.kind, "params": self.params}
        )

    @classmethod
    def from_json(cls, s: str) -> "StrategySpec":
        try:
            d = json.loads(s)
        except json.JSONDecodeError as e:
            raise SpecError(f"invalid JSON: {e}") from e
        try:
            return cls(ticker=d["ticker"], kind=d["kind"],
                       params=d.get("params", {}))
        except KeyError as e:
            raise SpecError(f"missing field: {e}") from e
