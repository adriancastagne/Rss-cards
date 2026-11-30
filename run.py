#!/usr/bin/env python3
"""Publish the next card(s), rebuild the feed, link-check it, print the balance report.

  python run.py                # publish one card dated now
  python run.py --count 10     # bootstrap: ten cards, back-dated one publication slot apart
  python run.py --quick        # tiny pool, one card, about a minute: use for first tests
  python run.py --rebuild-pool # force a fresh candidate pool
  python run.py --feed-only    # regenerate feed/index/report without publishing
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cards import config, compose, feed, ledger, report, select, sources

ROOT = Path(__file__).resolve().parent
DATA, DOCS, EDITORIAL = ROOT / "data", ROOT / "docs", ROOT / "editorial"


def log(msg):
    print(msg, flush=True)


def publish_one(pool, led, when):
    window = led.recent(config.WINDOW - 1)
    recent60 = led.since(config.LINK_LOOKBACK_DAYS, now=when)
    ranked = select.rank(pool, led.published_qids(), window, recent60, when.date())
    log(f"{len(ranked)} admissible candidates; trying top {config.SHORTLIST}")
    for cand in ranked[: config.SHORTLIST]:
        log(f"trying {cand['qid']} {cand['enwiki']} (score {cand['score']}, {cand['domain']}, {cand['region']})")
        card = compose.build_card(cand, EDITORIAL, when.isoformat(timespec="seconds"), log)
        if card:
            led.add(card)
            log(f"published: {card['title']}")
            return card
    raise SystemExit("No candidate in the shortlist produced a valid card.")


def check_feed_links(cards):
    bad = []
    for c in cards[: config.FEED_MAX_ITEMS]:
        urls = [c["wikipedia"], c["media"]["url"], c["media"]["source"], c["media"]["license_url"]]
        urls += [u for _, u in c["sources"]]
        if c.get("video"):
            urls.append(c["video"]["page"])
        for u in dict.fromkeys(urls):
            if not sources.url_ok(u):
                bad.append((c["qid"], u))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--rebuild-pool", action="store_true")
    ap.add_argument("--quick", action="store_true", help="tiny candidate pool for a fast test run")
    ap.add_argument("--feed-only", action="store_true")
    ap.add_argument("--interval-days", type=float, default=2.33, help="spacing for back-dated bootstrap cards")
    args = ap.parse_args()

    DATA.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    led = ledger.Ledger(DATA / "ledger.sqlite")
    pool = None
    if not args.feed_only:
        pool = select.load_or_build_pool(DATA / "pool.json", log, force=args.rebuild_pool, quick=args.quick)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        for i in range(args.count):
            when = now - timedelta(days=args.interval_days * (args.count - 1 - i))
            publish_one(pool, led, when)

    cards = led.all_cards()
    (DOCS / "feed.xml").write_text(feed.build(cards))
    (DOCS / "index.html").write_text(feed.build_index(cards))
    (DOCS / ".nojekyll").write_text("")
    text, problems = report.balance(led.recent(config.WINDOW), pool)
    bad = check_feed_links(cards)
    if bad:
        text += "\n\nLink check FAILED:\n" + "\n".join(f"  {q}: {u}" for q, u in bad)
    else:
        text += "\n\nLink check: every URL in the feed returned HTTP 200."
    (DOCS / "balance.txt").write_text(text + "\n")
    log("\n" + text)
    if problems or bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
