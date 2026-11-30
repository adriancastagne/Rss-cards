"""Balance report over the last WINDOW cards, checked against the stratum rules."""

import math
from collections import Counter
from statistics import median

from . import config


def _century_label(c):
    if c is None:
        return "unknown"
    n = abs(c)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf} c." + (" BCE" if c < 0 else "")


def balance(cards, pool=None):
    w = cards[-config.WINDOW:]
    n = len(w)
    lines = [f"Balance report: last {n} card(s) (rules apply to every {config.WINDOW}-card window)", ""]
    problems = []
    if not n:
        return "No cards yet.", problems

    def table(name, counter, cap=None):
        lines.append(f"{name}:")
        for k, v in counter.most_common():
            flag = "  <-- over cap" if cap is not None and v > cap else ""
            lines.append(f"  {k:<22}{v:>3}  {100 * v / n:5.1f}%{flag}")
            if flag:
                problems.append(f"{name} '{k}' = {v} > {cap}")
        lines.append("")

    table("Domain", Counter(c["domain"] for c in w), config.DOMAIN_CAP)
    table("Century", Counter(_century_label(c["century"]) for c in w), config.CENTURY_CAP)
    table("Region", Counter(c["region"] for c in w))
    need = math.floor(config.NONWEST_SHARE * n + 1e-9)
    have = sum(c["region"] == "elsewhere" for c in w)
    lines.append(f"Outside Western Europe / North America: {have} (required ≥ {need})")
    if have < need:
        problems.append(f"non-West {have} < {need}")

    lines += ["", "Canonicity vs familiarity:",
              f"  median Wikipedia language editions: {median(c['sitelinks'] for c in w):.0f}",
              f"  median English pageviews, 12 months: {median(c['pageviews'] for c in w):,.0f}",
              f"  mean familiarity residual (negative = less known than its canonicity predicts): "
              f"{sum(c['residual'] for c in w) / n:+.2f}"]
    if pool:
        pc = pool["candidates"]
        lines.append(f"  pool for comparison: median editions {median(c['sitelinks'] for c in pc):.0f}, "
                     f"median pageviews {median(c['pageviews'] for c in pc):,.0f}, mean residual +0.00 by construction")
    lines += ["", "Recent cards:"]
    for c in w[::-1]:
        lines.append(f"  {c['published_at'][:10]}  {c['domain']:<12} {_century_label(c['century']):<12} "
                     f"{c['region']:<9} sl={c['sitelinks']:<4} pv={c['pageviews']:<8,} r={c['residual']:+.2f}  {c['title']}")
    lines += ["", "Status: " + ("OK" if not problems else "PROBLEMS: " + "; ".join(problems))]
    return "\n".join(lines), problems
