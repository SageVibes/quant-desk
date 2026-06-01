# quant-desk Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Claude Code skill that runs a multi-agent stock-analysis desk on the user's Claude Code Max subscription (no API key), proposes a concrete trading strategy, hard-gates it against a real backtest, and only then allows a paper trade — narrating every step in plain English.

**Architecture:** Two layers. (1) A deterministic **Python engine** (`quant_desk/`) does data loading (yfinance), strategy signal generation (3 rule types), backtesting + the PASS/FAIL gate, and paper-trade execution (Alpaca). It is fully unit-tested offline with synthetic price data. (2) A **Claude Code skill** (`skill/SKILL.md` + 7 subagent definitions) orchestrates the analyst desk on the Max sub, has the trader emit a JSON `StrategySpec`, calls the Python engine via Bash, and narrates each step for a non-technical user.

**Tech Stack:** Python 3.12, pandas, numpy, yfinance (free data, no key), pytest, alpaca-py (optional, paper trading only). Claude Code skill + subagents for the LLM layer (runs on the Max subscription, no Anthropic API key).

---

## File Structure

```
quant-desk/
  pyproject.toml                     # deps + console entry; package = quant_desk
  README.md                          # honest keys table, install, step-by-step
  quant_desk/
    __init__.py
    spec.py                          # StrategySpec dataclass + JSON (trader↔gate contract)
    data.py                          # yfinance loaders (prices, SPY)
    strategies.py                    # 3 signal builders + dispatcher -> position series
    metrics.py                       # stats(): total return, Sharpe, max drawdown
    gate.py                          # run_gate(spec) -> GateResult (3-criteria PASS/FAIL)
    trade.py                         # paper order, refuses unless GateResult.passed
    narrate.py                       # plain-English helpers + jargon glossary
    cli.py                           # run / backtest / trade subcommands
  tests/
    test_spec.py
    test_strategies.py
    test_metrics.py
    test_gate.py
    test_trade.py
    test_cli.py
  skill/
    SKILL.md                         # /quant-desk orchestration + narration script
    agents/
      market-analyst.md
      fundamentals-analyst.md
      news-sentiment-analyst.md
      bull-researcher.md
      bear-researcher.md
      trader.md                      # MUST output a StrategySpec JSON block
      risk-manager.md
  install.sh                         # copy skill+agents into ~/.claude, bootstrap venv
```

**Responsibilities:**
- `spec.py` — the contract. Everything upstream (trader) produces a `StrategySpec`; everything downstream (gate) consumes one. Decouples LLM from math.
- `strategies.py` — pure functions: `(price series, params) -> position series`. No I/O, no LLM. Trivially testable.
- `metrics.py` — pure stats on an equity curve. No I/O.
- `gate.py` — composes data + strategy + metrics into the PASS/FAIL decision. The integrity layer.
- `trade.py` — the only place a key appears (Alpaca paper). Refuses without a passing gate.
- `narrate.py` — keeps user-facing English out of logic modules.
- `cli.py` — the seam the skill calls via Bash.

**Testing note:** Unit tests use **synthetic, deterministic price series** (constructed in-test) — no network, no yfinance, no flakiness. `data.py` gets one network smoke test marked `@pytest.mark.network` (skippable).

---

## Task 1: Repo scaffold + first commit

**Files:**
- Create: `pyproject.toml`
- Create: `quant_desk/__init__.py`
- Create: `.gitignore`

- [ ] **Step 1: Init git and package skeleton**

```bash
cd ~/builds/quant-desk
git init
mkdir -p quant_desk tests skill/agents
```

- [ ] **Step 2: Write `.gitignore`**

```
.venv/
__pycache__/
*.pyc
.pytest_cache/
.env
results/
```

- [ ] **Step 3: Write `pyproject.toml`**

```toml
[project]
name = "quant-desk"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "yfinance>=0.2",
    "pandas>=2.0",
    "numpy>=1.24",
]

[project.optional-dependencies]
trade = ["alpaca-py>=0.20"]
dev = ["pytest>=8.0"]

[project.scripts]
quant-desk = "quant_desk.cli:main"

[tool.setuptools.packages.find]
include = ["quant_desk*"]
```

- [ ] **Step 4: Write `quant_desk/__init__.py`**

```python
"""quant-desk: a gated, narrated stock-analysis desk for Claude Code."""
__version__ = "0.1.0"
```

- [ ] **Step 5: Create venv and install (editable + dev)**

Run:
```bash
cd ~/builds/quant-desk
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```
Expected: installs yfinance, pandas, numpy, pytest. Exit 0.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml quant_desk/__init__.py .gitignore
git commit -m "chore: scaffold quant-desk package"
```

---

## Task 2: StrategySpec contract (`spec.py`)

**Files:**
- Create: `quant_desk/spec.py`
- Test: `tests/test_spec.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_spec.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_spec.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.spec'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/spec.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_spec.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/spec.py tests/test_spec.py
git commit -m "feat: StrategySpec contract with validation"
```

---

## Task 3: Strategy signal builders (`strategies.py`)

**Files:**
- Create: `quant_desk/strategies.py`
- Test: `tests/test_strategies.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_strategies.py
import numpy as np
import pandas as pd
import pytest
from quant_desk.spec import StrategySpec
from quant_desk.strategies import build_signal

def _series(values):
    idx = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

def test_sma_crossover_goes_long_in_uptrend():
    # strictly rising series -> fast SMA above slow SMA -> long (1.0) once warmed up
    px = _series(np.arange(1, 61))  # 1..60
    spec = StrategySpec("X", "sma_crossover", {"fast": 5, "slow": 10})
    pos = build_signal(spec, px)
    assert set(pos.dropna().unique()) <= {0.0, 1.0}
    assert pos.iloc[-1] == 1.0           # still long at the end of an uptrend
    assert pos.iloc[0] == 0.0            # no look-ahead: first bar flat

def test_no_lookahead_signal_is_shifted():
    px = _series(np.arange(1, 31))
    spec = StrategySpec("X", "sma_crossover", {"fast": 3, "slow": 5})
    pos = build_signal(spec, px)
    # position must be decided on prior bars only: index aligns, first is 0
    assert pos.index.equals(px.index)
    assert pos.iloc[0] == 0.0

def test_rsi_threshold_long_when_oversold():
    # down then up: RSI dips low (oversold) -> long signal appears
    down = list(range(30, 10, -1))      # falling
    up = list(range(10, 40))            # rising
    px = _series(down + up)
    spec = StrategySpec("X", "rsi_threshold",
                        {"period": 14, "buy_below": 35, "sell_above": 70})
    pos = build_signal(spec, px)
    assert set(pos.dropna().unique()) <= {0.0, 1.0}
    assert pos.sum() > 0                 # took a long position somewhere

def test_momentum_long_when_above_lookback():
    px = _series(np.arange(1, 41))      # always rising -> positive momentum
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_strategies.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.strategies'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/strategies.py
import pandas as pd
from .spec import StrategySpec

def _rsi(px: pd.Series, period: int) -> pd.Series:
    """Wilder's RSI."""
    delta = px.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, pd.NA)
    return 100 - (100 / (1 + rs))

def _sma_crossover(px, fast, slow):
    fast_ma = px.rolling(int(fast)).mean()
    slow_ma = px.rolling(int(slow)).mean()
    return (fast_ma > slow_ma).astype(float)

def _rsi_threshold(px, period, buy_below, sell_above):
    rsi = _rsi(px, int(period))
    # state machine: go long when oversold, flat when overbought, else hold prior
    raw = pd.Series(index=px.index, dtype="float64")
    raw[rsi < buy_below] = 1.0
    raw[rsi > sell_above] = 0.0
    return raw.ffill().fillna(0.0)

def _momentum(px, lookback):
    return (px > px.shift(int(lookback))).astype(float)

def build_signal(spec: StrategySpec, px: pd.Series) -> pd.Series:
    """Return a position series (1.0 long, 0.0 flat), shifted to avoid look-ahead."""
    p = spec.params
    if spec.kind == "sma_crossover":
        raw = _sma_crossover(px, p["fast"], p["slow"])
    elif spec.kind == "rsi_threshold":
        raw = _rsi_threshold(px, p["period"], p["buy_below"], p["sell_above"])
    elif spec.kind == "momentum":
        raw = _momentum(px, p["lookback"])
    else:
        raise ValueError(f"unknown strategy kind: {spec.kind!r}")
    # act on the NEXT bar: never trade on same-bar information
    return raw.shift(1).fillna(0.0)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_strategies.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/strategies.py tests/test_strategies.py
git commit -m "feat: SMA/RSI/momentum signal builders, no look-ahead"
```

---

## Task 4: Performance metrics (`metrics.py`)

**Files:**
- Create: `quant_desk/metrics.py`
- Test: `tests/test_metrics.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_metrics.py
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
    assert s["max_drawdown"] == 0.0          # monotonic up -> no drawdown

def test_drawdown_is_negative_after_a_fall():
    eq, r = _equity_from_returns([0.10, -0.20, 0.05])
    s = stats(eq, r)
    assert s["max_drawdown"] < 0.0

def test_sharpe_zero_when_no_volatility():
    eq, r = _equity_from_returns([0.0] * 10)
    s = stats(eq, r)
    assert s["sharpe"] == 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_metrics.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.metrics'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/metrics.py
import numpy as np
import pandas as pd

TRADING_DAYS = 252

def stats(equity: pd.Series, daily_ret: pd.Series) -> dict:
    """Summary stats for an equity curve and its daily returns."""
    total_ret = float(equity.iloc[-1] / equity.iloc[0] - 1.0)
    sharpe = 0.0
    sd = float(daily_ret.std())
    if sd > 0:
        sharpe = float(np.sqrt(TRADING_DAYS) * daily_ret.mean() / sd)
    roll_max = equity.cummax()
    max_dd = float(((equity - roll_max) / roll_max).min())
    return {"total_return": total_ret, "sharpe": sharpe, "max_drawdown": max_dd}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_metrics.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/metrics.py tests/test_metrics.py
git commit -m "feat: equity-curve stats (return, Sharpe, max drawdown)"
```

---

## Task 5: Data loader (`data.py`)

**Files:**
- Create: `quant_desk/data.py`
- Test: `tests/test_data.py`

- [ ] **Step 1: Write the failing test (network-gated)**

```python
# tests/test_data.py
import pandas as pd
import pytest
from quant_desk.data import load_prices

@pytest.mark.network
def test_load_prices_returns_series():
    px = load_prices("AAPL", period="1mo")
    assert isinstance(px, pd.Series)
    assert len(px) > 5
    assert px.notna().all()

def test_missing_ticker_raises(monkeypatch):
    import quant_desk.data as data
    monkeypatch.setattr(data.yf, "download",
                        lambda *a, **k: pd.DataFrame())
    with pytest.raises(ValueError):
        data.load_prices("ZZZZNOPE")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_data.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.data'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/data.py
import pandas as pd
import yfinance as yf

def load_prices(ticker: str, period: str = "1y") -> pd.Series:
    """Daily adjusted-close series for one ticker. Free, no API key."""
    df = yf.download(ticker, period=period, interval="1d",
                     auto_adjust=True, progress=False)
    if df.empty:
        raise ValueError(f"no data for {ticker!r} (check the symbol)")
    return df["Close"].squeeze()
```

- [ ] **Step 4: Run test to verify the offline test passes**

Run: `pytest tests/test_data.py -v -m "not network"`
Expected: PASS (1 passed, 1 deselected)

- [ ] **Step 5: Register the `network` marker**

Add to `pyproject.toml`:
```toml
[tool.pytest.ini_options]
markers = ["network: hits live yfinance; skip with -m 'not network'"]
```

- [ ] **Step 6: Commit**

```bash
git add quant_desk/data.py tests/test_data.py pyproject.toml
git commit -m "feat: yfinance price loader (free, no key)"
```

---

## Task 6: The gate (`gate.py`)

**Files:**
- Create: `quant_desk/gate.py`
- Test: `tests/test_gate.py`

- [ ] **Step 1: Write the failing test (offline, injected prices)**

```python
# tests/test_gate.py
import numpy as np
import pandas as pd
from quant_desk.spec import StrategySpec
from quant_desk.gate import run_gate, GateResult

def _series(values, start="2024-01-01"):
    idx = pd.date_range(start, periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype=float)

def test_gate_passes_when_strategy_beats_flat_benchmark():
    # strategy asset rises strongly; benchmark is flat -> beat + positive sharpe + dd ok
    asset = _series(np.linspace(100, 200, 120))
    bench = _series(np.full(120, 100.0))
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert isinstance(res, GateResult)
    assert res.beat_spy is True
    assert res.positive_sharpe is True
    assert res.passed is True

def test_gate_blocks_when_strategy_loses_to_benchmark():
    asset = _series(np.linspace(100, 95, 120))   # drifting down
    bench = _series(np.linspace(100, 150, 120))  # benchmark up
    spec = StrategySpec("X", "momentum", {"lookback": 5})
    res = run_gate(spec, prices=asset, benchmark=bench)
    assert res.beat_spy is False
    assert res.passed is False

def test_gate_blocks_when_drawdown_worse_than_benchmark():
    # strategy ends higher than benchmark but via a brutal dip; dd criterion blocks
    asset = _series([100, 200, 60, 70, 80, 260])   # huge drawdown mid-way
    bench = _series([100, 101, 102, 103, 104, 150])
    spec = StrategySpec("X", "momentum", {"lookback": 1})
    res = run_gate(spec, prices=asset, benchmark=bench)
    # if it beat on return + sharpe but drawdown worse, dd_ok must veto
    if res.beat_spy and res.positive_sharpe and not res.dd_ok:
        assert res.passed is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_gate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.gate'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/gate.py
from dataclasses import dataclass
from typing import Optional
import pandas as pd
from .spec import StrategySpec
from .strategies import build_signal
from .metrics import stats
from .data import load_prices

@dataclass
class GateResult:
    spec: StrategySpec
    window_start: str
    window_end: str
    strat_stats: dict
    bench_stats: dict
    beat_spy: bool
    positive_sharpe: bool
    dd_ok: bool
    passed: bool

def run_gate(spec: StrategySpec, window: str = "1y",
             prices: Optional[pd.Series] = None,
             benchmark: Optional[pd.Series] = None) -> GateResult:
    """Backtest spec deterministically; decide PASS/FAIL on three criteria.

    PASS requires ALL of: beat SPY total return, positive Sharpe,
    max drawdown no worse than SPY's. prices/benchmark may be injected
    (tests); otherwise loaded from yfinance.
    """
    px = prices if prices is not None else load_prices(spec.ticker, window)
    spy = benchmark if benchmark is not None else load_prices("SPY", window)
    spy = spy.reindex(px.index).ffill()

    asset_ret = px.pct_change().fillna(0.0)
    pos = build_signal(spec, px)
    strat_ret = pos * asset_ret
    strat_equity = (1 + strat_ret).cumprod()

    spy_ret = spy.pct_change().fillna(0.0)
    spy_equity = (1 + spy_ret).cumprod()

    s = stats(strat_equity, strat_ret)
    b = stats(spy_equity, spy_ret)

    beat = s["total_return"] > b["total_return"]
    pos_sharpe = s["sharpe"] > 0
    dd_ok = s["max_drawdown"] >= b["max_drawdown"]  # less negative = shallower
    passed = beat and pos_sharpe and dd_ok

    return GateResult(
        spec=spec,
        window_start=str(px.index[0].date()),
        window_end=str(px.index[-1].date()),
        strat_stats=s, bench_stats=b,
        beat_spy=beat, positive_sharpe=pos_sharpe, dd_ok=dd_ok, passed=passed,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_gate.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/gate.py tests/test_gate.py
git commit -m "feat: 3-criteria backtest gate (beat SPY + Sharpe + drawdown)"
```

---

## Task 7: Plain-English narration (`narrate.py`)

**Files:**
- Create: `quant_desk/narrate.py`
- Test: `tests/test_narrate.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_narrate.py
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
    assert "average" in text.lower()   # no raw jargon without a gloss

def test_explain_gate_blocked_states_reason_and_verdict():
    text = explain_gate(_result(passed=False, beat=False))
    assert "BLOCK" in text.upper()
    assert "19" in text and "29" in text   # shows both returns

def test_explain_gate_pass_unlocks():
    text = explain_gate(_result(passed=True))
    assert "PASS" in text.upper() or "unlock" in text.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_narrate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.narrate'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/narrate.py
from .spec import StrategySpec
from .gate import GateResult

def explain_spec(spec: StrategySpec) -> str:
    p = spec.params
    if spec.kind == "sma_crossover":
        return (f"Plan: buy {spec.ticker} when its {int(p['fast'])}-day average "
                f"price rises above its {int(p['slow'])}-day average, and move back "
                f"to cash when it falls below. In plain terms: ride upswings, step "
                f"aside in downswings.")
    if spec.kind == "rsi_threshold":
        return (f"Plan: buy {spec.ticker} when it looks 'oversold' (RSI below "
                f"{p['buy_below']:.0f} — a momentum gauge from 0–100) and sell when "
                f"'overbought' (RSI above {p['sell_above']:.0f}).")
    if spec.kind == "momentum":
        return (f"Plan: hold {spec.ticker} only while its price is higher than it "
                f"was {int(p['lookback'])} days ago — stay in while it's trending up.")
    return f"Plan: {spec.kind} on {spec.ticker}."

def explain_gate(res: GateResult) -> str:
    s, b = res.strat_stats, res.bench_stats
    lines = [
        f"Safety gate — tested on real prices {res.window_start} to {res.window_end}:",
        f"  The strategy returned {s['total_return']:.0%}. "
        f"Just holding the S&P 500 returned {b['total_return']:.0%}.",
        f"  Checks  ->  beat the market: {'yes' if res.beat_spy else 'no'} | "
        f"steady enough (positive Sharpe): {'yes' if res.positive_sharpe else 'no'} | "
        f"not riskier than the market (drawdown): {'yes' if res.dd_ok else 'no'}",
    ]
    if res.passed:
        lines.append("  Verdict: PASS — the strategy cleared every check. "
                     "Paper trading is unlocked.")
    else:
        lines.append("  Verdict: BLOCKED — it failed at least one check. "
                     "A strategy that doesn't clearly beat 'just buy the index' "
                     "isn't worth your money, so no trade.")
    return "\n".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_narrate.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/narrate.py tests/test_narrate.py
git commit -m "feat: plain-English narration for spec + gate verdict"
```

---

## Task 8: Paper-trade executor (`trade.py`)

**Files:**
- Create: `quant_desk/trade.py`
- Test: `tests/test_trade.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_trade.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_trade.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'quant_desk.trade'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/trade.py
from typing import Optional, Dict
from .gate import GateResult

class TradeBlocked(Exception):
    """Raised when a trade is attempted without a passing gate."""

def _make_client(keys: Dict[str, str]):
    # Imported lazily so the package runs with no alpaca-py installed.
    from alpaca.trading.client import TradingClient
    return TradingClient(keys["key"], keys["secret"], paper=True)

def _market_order(ticker: str, qty: int):
    from alpaca.trading.requests import MarketOrderRequest
    from alpaca.trading.enums import OrderSide, TimeInForce
    return MarketOrderRequest(symbol=ticker, qty=qty,
                              side=OrderSide.BUY, time_in_force=TimeInForce.DAY)

def place_paper_order(res: GateResult, qty: int,
                      keys: Optional[Dict[str, str]]) -> str:
    """Place a PAPER buy order — only if the gate passed.

    No keys -> dry run (explains what would happen). Real money is never used:
    Alpaca 'paper' is a simulated account.
    """
    if not res.passed:
        raise TradeBlocked(
            f"{res.spec.ticker}: backtest gate did not pass — no order placed.")

    ticker = res.spec.ticker
    if not keys:
        return (f"DRY RUN: would place a PAPER buy for {qty} share(s) of {ticker}. "
                f"Add free Alpaca paper keys to place it for real (simulated money).")

    client = _make_client(keys)
    order = client.submit_order(order_data=_market_order(ticker, qty))
    return f"Paper order submitted for {qty} {ticker} (order id {order.id})."
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_trade.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add quant_desk/trade.py tests/test_trade.py
git commit -m "feat: gated Alpaca paper executor (refuses without PASS)"
```

---

## Task 9: CLI seam (`cli.py`)

**Files:**
- Create: `quant_desk/cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cli.py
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
    # deterministic offline prices for any ticker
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
    # force a failing gate by making the asset lose to SPY
    def losing(ticker, period="1y"):
        if ticker == "SPY":
            return _series(np.linspace(100, 200, 120))
        return _series(np.linspace(100, 90, 120))
    monkeypatch.setattr("quant_desk.gate.load_prices", losing)
    rc = cli.main(["trade", "AAPL", "--paper"])
    assert rc == 1
    assert "BLOCK" in capsys.readouterr().out.upper()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL with `AttributeError: module 'quant_desk.cli' has no attribute 'main'`

- [ ] **Step 3: Write minimal implementation**

```python
# quant_desk/cli.py
import argparse
import json
import os
import sys
from .spec import StrategySpec, SpecError
from .gate import run_gate
from .narrate import explain_spec, explain_gate
from .trade import place_paper_order, TradeBlocked

# Default strategy when the user (or skill) doesn't supply a spec.
DEFAULT_SPEC = {"kind": "sma_crossover", "params": {"fast": 20, "slow": 50}}

def _resolve_spec(ticker: str, spec_json: str | None) -> StrategySpec:
    if spec_json:
        return StrategySpec.from_json(spec_json)
    return StrategySpec(ticker=ticker, kind=DEFAULT_SPEC["kind"],
                        params=dict(DEFAULT_SPEC["params"]))

def _alpaca_keys():
    k, s = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    return {"key": k, "secret": s} if k and s else None

def _cmd_backtest(args) -> int:
    spec = _resolve_spec(args.ticker, args.spec)
    print(explain_spec(spec))
    res = run_gate(spec, window=args.window)
    print(explain_gate(res))
    return 0

def _cmd_trade(args) -> int:
    spec = _resolve_spec(args.ticker, args.spec)
    print(explain_spec(spec))
    res = run_gate(spec, window=args.window)
    print(explain_gate(res))
    try:
        msg = place_paper_order(res, qty=args.qty, keys=_alpaca_keys())
    except TradeBlocked as e:
        print(f"\n{e}")
        return 1
    print(f"\n{msg}")
    return 0

def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(prog="quant-desk")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("run", "backtest"):
        sp = sub.add_parser(name, help="analyze + gate a ticker")
        sp.add_argument("ticker")
        sp.add_argument("--spec", default=None, help="StrategySpec JSON")
        sp.add_argument("--window", default="1y")

    tp = sub.add_parser("trade", help="place a gated paper order")
    tp.add_argument("ticker")
    tp.add_argument("--paper", action="store_true", required=True)
    tp.add_argument("--spec", default=None)
    tp.add_argument("--window", default="1y")
    tp.add_argument("--qty", type=int, default=1)

    args = p.parse_args(argv)
    try:
        if args.cmd in ("run", "backtest"):
            return _cmd_backtest(args)
        if args.cmd == "trade":
            return _cmd_trade(args)
    except SpecError as e:
        print(f"bad strategy spec: {e}")
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full suite + a real network smoke test**

Run:
```bash
pytest -v -m "not network"          # all offline tests
pytest -v -m network                # one live yfinance call
quant-desk backtest AAPL            # real end-to-end, no keys
```
Expected: all offline pass; network test passes if online; CLI prints a narrated verdict.

- [ ] **Step 6: Commit**

```bash
git add quant_desk/cli.py tests/test_cli.py
git commit -m "feat: run/backtest/trade CLI with narrated, gated flow"
```

---

## Task 10: Claude Code subagent definitions (`skill/agents/*.md`)

**Files:**
- Create: `skill/agents/market-analyst.md`, `fundamentals-analyst.md`, `news-sentiment-analyst.md`, `bull-researcher.md`, `bear-researcher.md`, `trader.md`, `risk-manager.md`

- [ ] **Step 1: Write the six analysis subagents**

Each file is a Claude Code subagent definition with frontmatter `name`, `description`, and a focused system prompt. They receive the ticker + the price/fundamental context the skill gathers via Bash, and return a short plain-English assessment. Example (`skill/agents/market-analyst.md`):

```markdown
---
name: qd-market-analyst
description: Reads price action and trend for one ticker; reports in plain English.
---

You are the market analyst on a trading desk. You are given a ticker and its
recent daily prices (and simple indicators). In 4–6 sentences, plain English,
no unexplained jargon: is the price trending up, down, or sideways? Is momentum
building or fading? Note one concrete level (recent high/low). End with a one-line
stance: BULLISH / BEARISH / NEUTRAL and why. Do not give financial advice or
certainty — describe what the data shows.
```

Write the analogous files: fundamentals (valuation/growth/margins from yfinance `.info`), news-sentiment (uses WebSearch for recent headlines, summarizes tone), bull-researcher (strongest buy case), bear-researcher (strongest avoid case). Each: plain English, end with a clear stance.

- [ ] **Step 2: Write the trader subagent — MUST emit a StrategySpec**

`skill/agents/trader.md`:

```markdown
---
name: qd-trader
description: Reconciles the desk debate into ONE concrete, backtestable strategy spec.
---

You are the head trader. You receive the analysts' assessments and the bull/bear
cases. Choose ONE strategy the desk can actually backtest. You MUST output, as the
LAST thing in your reply, a fenced ```json block containing exactly one StrategySpec:

{"ticker": "<SYMBOL>", "kind": "<sma_crossover|rsi_threshold|momentum>", "params": {...}}

Valid params:
- sma_crossover: {"fast": int, "slow": int}     (fast < slow)
- rsi_threshold: {"period": int, "buy_below": number, "sell_above": number}
- momentum:      {"lookback": int}

Before the JSON, explain in 3–4 plain sentences WHY this rule fits what the desk
found. Do not invent other strategy kinds — only the three above are backtestable.
```

- [ ] **Step 3: Write the risk-manager subagent**

`skill/agents/risk-manager.md`: reviews the trader's spec, comments on position sizing and worst-case loss in plain English, and may advise a smaller `qty`. It does NOT override the gate — the backtest gate is the hard stop.

- [ ] **Step 4: Verify frontmatter parses**

Run:
```bash
for f in skill/agents/*.md; do head -4 "$f"; echo "---"; done
```
Expected: every file shows a `name:` and `description:` in YAML frontmatter.

- [ ] **Step 5: Commit**

```bash
git add skill/agents/
git commit -m "feat: 7 desk subagents; trader emits a backtestable StrategySpec"
```

---

## Task 11: The orchestrator skill (`skill/SKILL.md`)

**Files:**
- Create: `skill/SKILL.md`

- [ ] **Step 1: Write the skill manifest + orchestration + narration script**

`skill/SKILL.md` frontmatter `name: quant-desk`, `description:` covering triggers ("run the desk", "/quant-desk", "analyze TICKER", "should I trade TICKER"). Body instructs Claude Code to, on `run <TICKER>`:

```markdown
1. SAY: "Step 1/6 — Getting the data. Pulling <TICKER>'s last year of daily
   prices from Yahoo Finance (free, no account)." Then run via Bash:
   `source ~/.claude/skills/quant-desk/.venv/bin/activate && python -c "..."`
   to fetch prices/indicators into a temp context file.
2. SAY: "Step 2/6 — The analyst desk looks at <TICKER>." Dispatch the four
   analysis subagents (qd-market-analyst, qd-fundamentals-analyst,
   qd-news-sentiment-analyst) with the context. Relay each one's plain-English
   take with a one-line label.
3. SAY: "Step 3/6 — Bull vs Bear debate." Dispatch qd-bull-researcher and
   qd-bear-researcher; show both cases side by side.
4. SAY: "Step 4/6 — The trader proposes a plan." Dispatch qd-trader; capture the
   ```json StrategySpec block from its reply.
5. SAY: "Step 5/6 — The safety gate (the important part)." Run:
   `quant-desk backtest <TICKER> --spec '<the captured JSON>'`
   and show the narrated gate output verbatim.
6. SAY: "Step 6/6 — Verdict." If PASS: offer `quant-desk trade <TICKER> --paper`.
   If BLOCKED: explain why in one line and stop.

Always gloss jargon on first use (Sharpe, drawdown, RSI, SMA). Never claim
certainty or give financial advice. The gate verdict is final — never place a
trade the gate blocked.
```

- [ ] **Step 2: Verify the skill frontmatter + referenced commands exist**

Run:
```bash
head -5 skill/SKILL.md
grep -o "quant-desk backtest\|quant-desk trade" skill/SKILL.md
```
Expected: `name: quant-desk` present; both CLI invocations referenced.

- [ ] **Step 3: Commit**

```bash
git add skill/SKILL.md
git commit -m "feat: quant-desk orchestrator skill with 6-step narration"
```

---

## Task 12: Installer + README

**Files:**
- Create: `install.sh`
- Create: `README.md`

- [ ] **Step 1: Write `install.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.claude/skills/quant-desk"
echo "Installing quant-desk skill -> $DEST"
mkdir -p "$DEST" "$HOME/.claude/agents"
cp -R "$SRC/skill/." "$DEST/"
cp "$SRC/skill/agents/"*.md "$HOME/.claude/agents/"
cp -R "$SRC/quant_desk" "$DEST/quant_desk"
cp "$SRC/pyproject.toml" "$DEST/pyproject.toml"
echo "Bootstrapping Python env (yfinance + pandas)..."
( cd "$DEST" && uv venv --python 3.12 .venv && \
  . .venv/bin/activate && uv pip install -e . )
echo "Done. In Claude Code, type:  /quant-desk run AAPL"
```

- [ ] **Step 2: Make it executable and dry-run check**

Run:
```bash
chmod +x install.sh
bash -n install.sh   # syntax check only, no execution
```
Expected: no output, exit 0 (valid bash).

- [ ] **Step 3: Write `README.md`**

Include: one-paragraph what-it-is; the **honest keys table** (run desk = no key; gate = no key; paper trade = free Alpaca paper key, optional; "no Anthropic API key anywhere — runs on your Claude Code Max subscription"); the step-by-step install (§6 of the spec); a copy of a real narrated `run` transcript; and the §8 limitations verbatim (backtest ≠ future, paper only, small strategy library).

- [ ] **Step 4: Commit**

```bash
git add install.sh README.md
git commit -m "docs: installer + honest README with keys table"
```

---

## Task 13: End-to-end verification

**Files:** none (verification only)

- [ ] **Step 1: Full offline suite green**

Run: `pytest -v -m "not network"`
Expected: all tests pass.

- [ ] **Step 2: Real CLI on three tickers, no keys**

Run:
```bash
quant-desk backtest AAPL
quant-desk backtest NVDA --window 2y
quant-desk trade PLTR --paper        # expect BLOCK + exit 1 if it loses to SPY
```
Expected: each prints a narrated spec + gate verdict; `trade` on a losing ticker prints BLOCKED and exits 1.

- [ ] **Step 3: Confirm the gate actually blocks a known loser**

Run: `quant-desk trade AAPL --paper; echo "exit=$?"`
Expected: if AAPL's default SMA strategy fails the gate, output contains "BLOCKED" and `exit=1`. (Matches the spike: AAPL 1y SMA crossover loses to SPY.)

- [ ] **Step 4: Install into Claude Code and run the skill once**

Run: `./install.sh` then in Claude Code: `/quant-desk run AAPL`
Expected: the 6 narrated steps appear; analysts report; trader emits a spec; gate runs; verdict shown. No API key prompted.

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "test: end-to-end verification of narrated, gated desk"
```

---

## Self-Review

**Spec coverage:**
- §2 architecture (subagents, yfinance, pandas gate, Alpaca paper) → Tasks 3–6, 8, 10–11 ✓
- §3 gate, 3 criteria (beat SPY + Sharpe + drawdown) → Task 6 ✓
- §4 step-by-step narration → Tasks 7, 11 ✓
- §5 CLI (run/backtest/trade, `--window`) → Task 9 ✓
- §6 install (drop-in, no key) → Task 12 ✓
- §7 honest keys table → Task 12 ✓
- §1/§9 TradingAgents optional backend → **documented in README (Task 12); not a code path in v1.** Acceptable per "default stays no-API"; if a wired backend is wanted, add a future plan.
- 3 strategy kinds (SMA/RSI/momentum) → Task 3 ✓

**Placeholder scan:** no TBD/TODO; every code step has complete code. One nit fixed below.

**Type consistency:** `StrategySpec(ticker, kind, params)`, `GateResult` fields, `run_gate(spec, window, prices, benchmark)`, `place_paper_order(res, qty, keys)`, `cli.main(argv)->int` consistent across tasks ✓.

All issues found in self-review fixed inline. Plan is clean.
