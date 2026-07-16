# quant-desk

A multi-agent stock-analysis **desk** that runs inside Claude Code. It studies a
stock with a team of specialist agents, proposes ONE concrete trading strategy, then
**refuses to trade unless that strategy actually beat the market in a real backtest** —
and it explains every step in plain English along the way.

Built for people who have **never touched an API**. It runs on the Claude Code
subscription you already have.

---

## Keys — the honest truth

| What you want to do | Key needed? |
|---|---|
| Run the analysis desk | **None.** Runs on your Claude Code subscription. |
| Backtest a strategy (the gate) | **None.** Free Yahoo Finance data. |
| Place a **paper** (pretend-money) trade | Free **Alpaca paper** keys only. Optional. |

There is **no Anthropic API key anywhere.** This does not use the paid Anthropic API —
it runs on the Claude Code subscription you already pay for. "Paper" trading means a
simulated account: **no real money is ever at risk.**

---

## Install

**To run the desk + gate (no keys):**

1. Download this folder.
2. Run the installer:
   ```bash
   ./install.sh
   ```
   It copies the skill into `~/.claude/skills/quant-desk`, copies the analyst agents
   into `~/.claude/agents`, and sets up a small Python environment (yfinance + pandas)
   the first time.
3. In Claude Code, type:
   ```
   /quant-desk run AAPL
   ```

That's it.

**To place paper trades (optional):**

4. Make a free [Alpaca paper](https://alpaca.markets/) account and copy your two
   **paper** API keys. Set them before trading:
   ```bash
   export ALPACA_KEY="your-paper-key"
   export ALPACA_SECRET="your-paper-secret"
   ```
   Without these, `trade` runs in **DRY RUN** mode and just tells you what it *would* do.

---

## What a run looks like

Real output from `quant-desk backtest AAPL` (live data, no keys):

```
Plan: buy AAPL when its 20-day average price rises above its 50-day average, and move
back to cash when it falls below. In plain terms: ride upswings, step aside in downswings.
Safety gate - tested on real prices 2025-06-02 to 2026-06-01:
  The strategy returned 20%. Just holding the S&P 500 returned 29%.
  Checks  ->  beat the market: no | steady enough (positive Sharpe): yes | not riskier than the market (drawdown): no
  Verdict: BLOCKED - it failed at least one check. A strategy that doesn't clearly beat
  'just buy the index' isn't worth your money, so no trade.
```

The strategy lost to simply holding the S&P 500, so the desk **blocked the trade.**
That refusal is the whole point.

---

## Commands

| Command | Does | Keys |
|---|---|---|
| `/quant-desk run AAPL` | full narrated desk decision + gate | none |
| `quant-desk backtest AAPL` | just the gate on a strategy | none |
| `quant-desk backtest NVDA --window 2y` | gate over a 2-year window | none |
| `quant-desk trade AAPL --paper` | paper order — **only if the gate passed** | Alpaca paper (free) |

## How the gate decides (the safety layer)

The gate is **walk-forward and cost-aware**: the strategy's signal is built on the
full price history, but the PASS/FAIL decision is made only on the **held-out final
half of the window** — data the verdict was not chosen from — and **trading costs are
charged on every position change**. This blocks strategies that look great in-sample
but fall apart out-of-sample (the classic backtest trap).

On that held-out, after-cost slice, a strategy is allowed to trade **only if it clears
all three checks**:
1. **Beat the market** — higher total return than holding the S&P 500 (SPY).
2. **Positive Sharpe** — a reward-for-risk score above zero (steadier gains, not luck).
3. **Calmer than holding the stock** — its worst peak-to-bottom drop is no deeper
   than simply buying and holding that same stock. (A timing strategy's job is to
   sidestep the worst falls, so this is the fair comparison.)

> **What rigor can and can't do:** walk-forward + costs make the *gate* trustworthy —
> it won't pass a strategy that only worked on paper. But it cannot fix stock
> *selection* based on past performance: last year's best stock is often next year's
> laggard. That's why every run leads with the index-fund baseline and the
> past-winner warning. For most people, most of the time, a low-cost index fund wins.

If any check fails, the trade is **blocked**. The AI's opinion does not override this.

---

## Honest limitations

- **Backtest ≠ future.** Passing the gate is a *minimum bar*, not a promise. Past
  performance does not guarantee future results.
- **Paper only.** This places simulated orders. It is an educational tool, not
  financial advice.
- **Small strategy library.** v1 supports three rule types (SMA crossover, RSI
  threshold, momentum). The trader can only propose rules the gate can backtest.
- **The desk's reasoning is a structured opinion, not magic.** The gate is the
  integrity layer, not the language model.

## Optional: power-user API backend

By default quant-desk needs **no Anthropic API key**. If you are an advanced user who
*wants* to run the analyst desk on the paid Anthropic API (or a framework like
TradingAgents) instead of your Claude Code subscription, that path exists but is
out of scope for v1 and requires an `ANTHROPIC_API_KEY`. Most users should ignore this.

---

Built by Muhammad at [consultance.ai](https://consultance.ai) — AI systems for finance teams. Full operator guide: [AI in finance](https://consultance.ai/guides/ai-in-finance).
