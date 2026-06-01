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
                f"{p['buy_below']:.0f} — a momentum gauge from 0-100) and sell when "
                f"'overbought' (RSI above {p['sell_above']:.0f}).")
    if spec.kind == "momentum":
        return (f"Plan: hold {spec.ticker} only while its price is higher than it "
                f"was {int(p['lookback'])} days ago - stay in while it's trending up.")
    return f"Plan: {spec.kind} on {spec.ticker}."

def explain_gate(res: GateResult) -> str:
    s, b = res.strat_stats, res.bench_stats
    lines = [
        f"Safety gate - judged OUT-OF-SAMPLE on held-out prices {res.oos_start} to "
        f"{res.oos_end} (the strategy never 'saw' this slice), after ~{res.cost_bps:.0f} "
        f"bps cost on each of its {res.n_trades} trades:",
        f"  The strategy returned {s['total_return']:.0%}. "
        f"Just holding the S&P 500 returned {b['total_return']:.0%}.",
        f"  Checks  ->  beat the market: {'yes' if res.beat_spy else 'no'} | "
        f"steady enough (positive Sharpe): {'yes' if res.positive_sharpe else 'no'} | "
        f"calmer than just holding the stock (drawdown): {'yes' if res.dd_ok else 'no'}",
    ]
    if res.passed:
        lines.append("  Verdict: PASS - the strategy cleared every check. "
                     "Paper trading is unlocked.")
    else:
        lines.append("  Verdict: BLOCKED - it failed at least one check. "
                     "A strategy that doesn't clearly beat 'just buy the index' "
                     "isn't worth your money, so no trade.")
    return "\n".join(lines)

def honest_warnings() -> str:
    """Plain-English caveats shown on every run, whether the gate passed or not.

    These encode the hard lessons of out-of-sample testing: most stock-picking +
    timing loses to a low-cost index fund, and a backtest is not a prediction.
    """
    return "\n".join([
        "Before you act — a few honest truths:",
        "  - The simplest alternative is a low-cost S&P 500 index fund (e.g. SPY or "
        "VOO): buy it and do nothing. The numbers above show how this pick compares "
        "to exactly that. For most people, most of the time, the index is the "
        "smarter, calmer choice.",
        "  - Past-winner trap: this was tested on the PAST only. The stock/strategy "
        "that won the last year or two often does NOT win the next — past performance "
        "does not predict future returns.",
        "  - Timing usually loses: jumping in and out often earns LESS than simply "
        "holding, and real-world costs and taxes (not modeled here) make it worse.",
        "  - Concentration risk: one stock can fall hard and not recover. Never put "
        "in money you can't afford to lose.",
        "  - This is an educational tool on a paper (pretend-money) account. It is "
        "NOT financial advice. If in doubt, talk to a licensed advisor.",
    ])
