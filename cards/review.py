"""Human-readable review sheet for staged cards (renders on GitHub, phone included)."""

from html import escape

from .report import _century_label


def sheet(staged, published_count):
    out = ["# Cards awaiting your review", "",
           f"{len(staged)} staged · {published_count} already published. Nothing below is in the feed yet.", "",
           "**To decide:** tell Claude `approve all`, or `approve all except 3, 7`, or `reject 2`. "
           "A rejected subject is never picked again.", "", "---", ""]
    for i, c in enumerate(staged, 1):
        m = c["media"]
        out += [f"## {i}. {c['title']}", "",
                f"`{c['qid']}` · {c['domain']} · {_century_label(c['century'])} · region: {c['region']} · "
                f"{c['sitelinks']} Wikipedia editions · {c['pageviews']:,} views/yr · familiarity residual {c['residual']:+.2f}", ""]
        if c.get("anniversary"):
            out += [f"Anniversary: {c['anniversary']['years']} years this week.", ""]
        if c.get("linked_to"):
            out += [f"Connects to earlier card: {c['linked_to']['title']}.", ""]
        out += [f'<img src="{escape(m["url"])}" width="320" alt="{escape(m["title"])}">', "",
                f"*Image: {m['title']} by {m['author']} · {m['license']} · [source]({m['source']})*", ""]
        if c.get("aphorism"):
            out += [f"> **{c['aphorism']['text']}**", f"> — *{c['aphorism']['work']}*", ""]
        out += [c["why"]["text"], "", f"**Notice:** {c['notice']['text']}", "",
                "Sources: " + " · ".join(f"[{n}]({u})" for n, u in c["sources"]), "",
                "Cited facts: why → " + ", ".join(c["why"]["sources"]) + " · notice → " + ", ".join(c["notice"]["sources"]),
                "", "---", ""]
    return "\n".join(out)
