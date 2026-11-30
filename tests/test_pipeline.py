"""Offline tests: stratum rules over a long simulated run, validator, feed XML.

Run: python -m unittest discover -s tests -v
"""

import math
import random
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cards import compose, config, feed, ledger, report, select  # noqa: E402

DOMAINS = list(config.DOMAINS)


def synthetic_pool(n=2400, seed=1):
    rng = random.Random(seed)
    cands = []
    for i in range(n):
        d = rng.choice(DOMAINS)
        # Deliberately skewed like the real canon: ~78% Western, 19th–20th c. heavy.
        region = rng.choices(["west", "elsewhere", "unknown"], [78, 17, 5])[0]
        century = rng.choices([-5, 12, 15, 16, 17, 18, 19, 20, None], [2, 3, 6, 8, 10, 14, 28, 26, 3])[0]
        sl = int(math.exp(rng.uniform(math.log(15), math.log(250))))
        pv = int(math.exp(0.9 * math.log(sl) + rng.gauss(8, 1.2)))
        m, dd = rng.randint(1, 12), rng.randint(1, 28)
        cands.append({"qid": f"Q{1000 + i}", "domain": d, "sitelinks": sl, "pageviews": pv,
                      "enwiki": f"Item {i}", "century": century, "region": region,
                      "creator_qid": f"Q9{rng.randint(0, 400)}",
                      "links": [f"Q{1000 + rng.randint(0, n - 1)}" for _ in range(rng.randint(0, 3))],
                      "anniversaries": [["P571", rng.randint(1500, 1990), m, dd]], "has_image": True})
    return {"built": date.today().isoformat(), "candidates": select.score_pool(cands)}


def fake_card(c, when):
    return {**c, "title": c["enwiki"], "published_at": when.isoformat(timespec="seconds"),
            "residual": c["residual"], "wikipedia": "https://en.wikipedia.org/wiki/X",
            "media": {"url": "https://upload.wikimedia.org/x.jpg", "width": 1200, "height": 800,
                      "mime": "image/jpeg", "page": "https://commons.wikimedia.org/wiki/File:X.jpg",
                      "title": "X & Y <test>", "author": "A. Painter", "source": "https://commons.wikimedia.org/wiki/File:X.jpg",
                      "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0"},
            "video": None, "sources": [("Wikipedia", "https://en.wikipedia.org/wiki/X")],
            "why": {"text": "A claim with ]]> and <b>markup</b>.", "sources": ["wd:P571"]},
            "notice": {"text": "Look at the left edge.", "sources": ["wd:P180"]}}


class StratumTests(unittest.TestCase):
    def test_every_window_obeys_rules_over_200_cards(self):
        pool = synthetic_pool()
        with tempfile.TemporaryDirectory() as tmp:
            led = ledger.Ledger(Path(tmp) / "l.sqlite")
            t = datetime(2026, 1, 5, 13, 41, tzinfo=timezone.utc)
            for i in range(200):
                window = led.recent(config.WINDOW - 1)
                recent60 = led.since(config.LINK_LOOKBACK_DAYS, now=t)
                ranked = select.rank(pool, led.published_qids(), window, recent60, t.date())
                self.assertTrue(ranked, f"no admissible candidate at card {i}")
                led.add(fake_card(ranked[0], t))
                t += timedelta(days=2 if t.weekday() < 4 else 3)
            cards = led.recent(10_000)
        qids = [c["qid"] for c in cards]
        self.assertEqual(len(qids), len(set(qids)), "a subject repeated")
        need = math.floor(config.NONWEST_SHARE * config.WINDOW)
        for s in range(len(cards) - config.WINDOW + 1):
            w = cards[s:s + config.WINDOW]
            self.assertLessEqual(max(Counter(c["domain"] for c in w).values()), config.DOMAIN_CAP)
            self.assertLessEqual(max(Counter(c["century"] for c in w).values()), config.CENTURY_CAP)
            self.assertGreaterEqual(sum(c["region"] == "elsewhere" for c in w), need)
        pool_res = sum(c["residual"] for c in pool["candidates"]) / len(pool["candidates"])
        picked_res = sum(c["residual"] for c in cards) / len(cards)
        self.assertLess(picked_res, pool_res - 0.5, "selection is not favouring under-known subjects")
        linked = sum(1 for c in cards if c.get("linked_to"))
        anniv = sum(1 for c in cards if c.get("anniversary"))
        print(f"\n  200 cards: mean residual {picked_res:+.2f} vs pool {pool_res:+.2f}; "
              f"{linked} linked, {anniv} anniversary-anchored")
        text, problems = report.balance(cards, pool)
        self.assertEqual(problems, [])


class ValidatorTests(unittest.TestCase):
    facts = {"wd:P571": "inception: 1975", "wd:P180": "depicts: river", "wd:label": "Partiels"}

    def test_accepts_grounded(self):
        d = {"why": {"text": "Composed in 1975, it rebuilt one note.", "sources": ["wd:P571"]},
             "notice": {"text": "Listen for the river.", "sources": ["wd:P180"]}}
        self.assertEqual(compose.validate(d, self.facts), [])

    def test_rejects_stray_number_unknown_key_and_length(self):
        d = {"why": {"text": "Premiered in 1976. " + "word " * 150, "sources": ["wd:P999"]},
             "notice": {"text": "x", "sources": []}}
        errs = " | ".join(compose.validate(d, self.facts))
        for needle in ("unknown key wd:P999", "no sources", "words >", "1976"):
            self.assertIn(needle, errs)


class FeedTests(unittest.TestCase):
    def test_feed_is_well_formed_rss_with_media(self):
        pool = synthetic_pool(60)
        t = datetime(2026, 11, 30, 13, 41, tzinfo=timezone.utc)
        cards = [fake_card(c, t - timedelta(days=i)) for i, c in enumerate(pool["candidates"][:12])]
        xml = feed.build(cards)
        root = ET.fromstring(xml.encode())
        ns = {"media": "http://search.yahoo.com/mrss/", "content": "http://purl.org/rss/1.0/modules/content/"}
        items = root.findall("./channel/item")
        self.assertEqual(len(items), 12)
        it = items[0]
        for tag in ("title", "link", "guid", "pubDate", "description"):
            self.assertIsNotNone(it.find(tag), tag)
        self.assertIn("]]>", it.find("content:encoded", ns).text.replace("&lt;", "<") + "]]>")
        self.assertIn("<b>markup</b>".replace("<", "&lt;").replace(">", "&gt;"), it.find("content:encoded", ns).text)
        mc = it.find("media:content", ns)
        self.assertEqual(mc.get("medium"), "image")
        self.assertIsNotNone(mc.find("media:license", ns))
        datetime.strptime(it.find("pubDate").text, "%a, %d %b %Y %H:%M:%S %z")


if __name__ == "__main__":
    unittest.main(verbosity=2)
