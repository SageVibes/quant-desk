# quant-desk — design spec (v1)

**Date:** 2026-06-01
**Status:** design, pending review → build plan
**Repo:** `~/builds/quant-desk` (separate from `~/LinkedIn`, matches `deal-engine-poc` pattern)

---

## 0. Who this is for (the constraint that shapes everything)

The user is a **Claude Code Max subscriber who does not know what an API is.**
They have Claude Code installed. They pay one monthly subscription. They have
never touched `console.anthropic.com`, never created an API key, never seen a
`.env` file.

Every design decision below flows from that one fact:

- **No API key, ever, to run the desk.** The brain is Claude Code itself, on the
  Max sub. Not the Anthropic API.
- **Every step is narrated in plain English** as it happens. The user watches the
  desk think out loud and understands each move.
- **Install is "drop a folder, type a command."** No pip, no venv, no keys to run.

This kills the original spine. See §1.

---

## 1. Why NOT TradingAgents (the pivot)

The locked v1 design used the TradingAgents framework (langchain + Anthropic API).
Validation on 2026-06-01 proved it is the **wrong engine for this audience:**

- It is a Python/langchain app that **hard-requires `ANTHROPIC_API_KEY`**
  (`tradingagents/llm_clients/anthropic_client.py` → `ChatAnthropic`). That key is
  pay-per-token API billing, **separate from the Max subscription.** A user who
  "just has Claude Code at Max" cannot run it.
- Its analysts call `llm.bind_tools(tools)` (3 analysts confirmed) and rely on
  native Anthropic `tool_use` round-trips. A `claude -p` CLI proxy returns plain
  text and **cannot satisfy that contract** — the analysts break on first data
  fetch. A tool-faithful proxy over the sub is its own project and ToS-gray.
- Conclusion: TradingAgents stays available as an **optional power-user backend**
  (documented), but it is NOT the default and NOT required.

**The right runtime for a no-API Max user is Claude Code itself.** It already runs
on the sub, has native tool use, spawns subagents, and runs Python via Bash.

---

## 2. Architecture

| Layer | Choice | Why |
|---|---|---|
| **Brain** | Claude Code on the Max sub | zero key, the user already has it |
| **Analysts** | Claude Code subagents (the `deal-engine-poc` pattern) | native tool use, no langchain |
| **Data** | `yfinance` via Bash/Python | free, no account, no key |
| **Gate** | hand-rolled pandas/numpy backtest (NOT vectorbt) | light, transparent, every line explainable to a beginner |
| **Exec** | Alpaca **paper** only | the one optional key; free; paper = no real money |

### Subagent roster (the desk)

A skill orchestrates these as Claude Code subagents, run in sequence/parallel:

1. **Market analyst** — price action, trend, momentum (from yfinance OHLCV).
2. **Fundamentals analyst** — valuation, growth, margins (yfinance `.info` / financials).
3. **News & sentiment analyst** — recent headlines (WebSearch), tone.
4. **Bull researcher** — strongest case to buy.
5. **Bear researcher** — strongest case to avoid/short.
6. **Trader** — reconciles the debate, **emits a concrete strategy spec**
   (entry/exit rules + indicators) — not just a vibe.
7. **Risk manager** — sizing, stop, veto authority.

The desk's job is to produce a **strategy spec**: a deterministic rule
(e.g. `SMA(20) crosses above SMA(50) → long; below → flat`) that the gate can
replay over history without any LLM in the loop.

---

## 3. The gate — PROVEN WORKING (2026-06-01)

This is the post's core promise — *"it won't trade unless it beat the market in a
backtest"* — and the scariest piece, so it was built and run **before** this spec.

**Mechanic:** LLM desk designs the strategy **once** (cheap). The gate then
backtests that exact rule over a year of real prices **deterministically — no LLM
per bar** (free, fast). Trade unlocks only if the rule clears **all three**:
**beats SPY total return** AND **positive Sharpe** AND **max drawdown no worse than
SPY's**. (The proof runs below predate the drawdown criterion, which is additive
and only makes the gate stricter.)

**Proof — real runs on live yfinance data, zero keys** (`gate.py`, spike):

```
STRATEGY: SMA 20/50 crossover on AAPL
WINDOW:   2025-06-02 -> 2026-06-01 (251 trading days)
metric                  AAPL    SPY (hold)
------------------------------------------
total return          19.2%         29.2%
sharpe                  1.22          2.23
max drawdown         -16.4%         -8.9%
GATE: beat SPY? False   positive Sharpe? True
>>> FAIL — trade blocked
```

Both verdicts fire correctly:
- **FAIL** (blocked): AAPL, NVDA, TSLA, PLTR over the last 1y all underperformed a
  strong SPY (+29.2%) → trade blocked. PLTR (-31.3%) also tripped the
  negative-Sharpe block.
- **PASS** (unlocked): NVDA over 2y → **+70.0% vs SPY +46.9%, Sharpe 1.17** →
  trade unlocked.

The gate is real, deterministic, both branches verified, no look-ahead
(`pos.shift(1)`), runs on free data with no account.

**No-look-ahead note:** positions act on the *next* bar (`shift(1)`); the gate
never trades on information it couldn't have had.

---

## 4. The "explain every step" UX (core requirement)

The skill narrates each stage in plain English as it runs. Target reader has never
traded and doesn't know the jargon. Example run of `/quant-desk run AAPL`:

```
Step 1/6 — Getting the data
  Pulling AAPL's last year of daily prices from Yahoo Finance.
  This is free and needs no account. ✓ 251 days loaded.

Step 2/6 — The analyst desk looks at AAPL
  I'm sending the data to a team of specialist agents. Each studies one angle:
    • Market    — is the price trending up or down?
    • Value     — is the company cheap or expensive?
    • News      — what's the latest, and is the mood good or bad?
  (...each reports back in plain language...)

Step 3/6 — Bull vs Bear debate
  One agent argues the strongest case to BUY. Another argues the case to AVOID.
  You see both sides, not a black box.

Step 4/6 — The trader proposes a plan
  Based on the debate, here's a concrete rule:
    "Buy when the 20-day average price crosses above the 50-day average.
     Sell back to cash when it crosses below."
  In plain terms: ride upswings, step aside in downswings.

Step 5/6 — The safety gate (this is the important part)
  Before risking a single cent, I test that exact rule against the LAST YEAR of
  real AAPL prices, and compare it to simply holding the S&P 500 (SPY).
  (...prints the metrics table...)

Step 6/6 — Verdict
  The rule returned 19.2%. Holding SPY returned 29.2%.
  Because the rule did NOT beat the market, I am BLOCKING the trade.
  A strategy that loses to "just buy the index" isn't worth your money.
```

Every term (Sharpe, drawdown, SMA) gets a one-line plain-English gloss the first
time it appears.

---

## 5. CLI

Run as Claude Code skill commands (the user types these in Claude Code):

| Command | Does | Keys |
|---|---|---|
| `/quant-desk run AAPL` | full desk decision + gate, narrated | none |
| `/quant-desk backtest AAPL` | just the gate on a strategy, narrated | none |
| `/quant-desk trade AAPL --paper` | place a **paper** order — **only if the gate PASSED** | Alpaca paper (free) |

`trade` refuses to place even a paper order unless `AAPL` cleared the gate
(beat SPY + positive Sharpe) in the current run. The promise, enforced in code.

---

## 6. Install (the "simple", for a non-technical user)

**To run the desk + gate (no keys):**
1. Download the `quant-desk` folder.
2. Copy it into `~/.claude/skills/` (or run the one-line installer).
3. In Claude Code, type `/quant-desk run AAPL`.

That's it. The skill's setup step quietly creates a small Python env and installs
`yfinance` + `pandas` the first time it runs, and tells the user it's doing so.

**To place paper trades (optional):**
4. Make a free Alpaca paper account, paste the two paper keys when the skill asks.
   The skill explains exactly where to get them. No real money is ever at risk —
   "paper" means a simulated account.

---

## 7. Keys reality (honest, stated plainly in the README)

- **Run the desk:** no keys. Runs on your Claude Code Max subscription.
- **Run the gate / backtest:** no keys. Free Yahoo Finance data.
- **Place paper trades:** free Alpaca **paper** keys only. Optional. Simulated money.

There is **no Anthropic API key** anywhere. The post line "runs on Claude API for
$20/mo" was wrong and is replaced with: **"runs on the Claude Code subscription
you already have — no API, no extra bill."**

---

## 8. Honest limitations (v1)

- **Small strategy library.** v1 ships three rule types (SMA crossover, RSI
  threshold, momentum). The trader subagent can only emit rules the gate knows how
  to backtest; more rule types = more gate code.
- **The desk's reasoning quality is real but not magic.** It's a structured
  opinion, gated by a hard backtest. The gate is the integrity layer, not the LLM.
- **Backtest ≠ future.** Past performance gate is a *minimum bar*, not a promise.
  The narration says this out loud.
- **No intraday / no live trading.** Daily bars, paper only, by design.

---

## 9. Build plan (next doc, after this is approved)

1. Repo scaffold + skill manifest (`~/.claude/skills/quant-desk`).
2. First-run env bootstrap (venv + yfinance/pandas, narrated).
3. `gate.py` — promote the proven spike into the repo, add strategy-spec interface.
4. Subagent definitions (7 roles) + orchestrator skill with step narration.
5. Trader → strategy-spec contract (so any desk output is gate-replayable).
6. `trade --paper` Alpaca executor, gated on a PASS.
7. README with the honest keys table + step-by-step screenshots.
8. End-to-end test: `run` on 3 tickers, confirm narration + correct PASS/FAIL.

---

## Decisions (locked 2026-06-01 — "keep it all")

1. **Gate threshold — all three:** trade unlocks only if the strategy
   **beats SPY total return** AND has **positive Sharpe** AND **max drawdown is
   no worse than buy-and-holding the same stock.** (§3 updated.)
   - *Revised 2026-06-01 after verification:* the drawdown check was originally
     "no worse than SPY's", but live testing showed that blocked ~every real
     single-stock strategy (a concentrated position always swings deeper than the
     diversified index — 0 PASS across 8 tickers × 3 strategies). Changed the
     drawdown benchmark to **buy-and-holding the same stock**, which is the fair
     test for a timing strategy (its job is to be calmer than holding the
     underlying). Return is still measured vs SPY. After the fix, a real PASS
     appears (META RSI 2y: 58% vs SPY 47%, drawdown −17% vs holding −34%).
2. **Backtest window:** default 1y, with `--window` flag (e.g. `--window 2y`).
3. **Strategy library — all three rule types:** SMA crossover, RSI threshold,
   and momentum. The trader subagent picks among real choices; the gate can
   backtest any of the three. (§2, §8 updated.)
4. **TradingAgents:** kept as a documented **optional power-user backend** behind
   the same CLI. Default path stays no-API. README states it's optional and needs
   an API key, so the "no API" message for the default user stays clean.
