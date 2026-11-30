"""RSS 2.0 with content:encoded, Media RSS, and atom:link self-reference."""

from datetime import datetime
from email.utils import format_datetime
from html import escape
from xml.sax.saxutils import escape as xesc, quoteattr

from . import config

DOMAIN_LABEL = {"art": "Art", "music": "Music", "literature": "Literature",
                "philosophy": "Philosophy", "aphorism": "Aphorism", "science": "Science", "architecture": "Architecture"}


def card_html(c):
    m = c["media"]
    credit = (f'“{escape(m["title"])}” by {escape(m["author"])}, '
              f'<a href="{escape(m["source"])}">source</a>, '
              f'<a href="{escape(m["license_url"])}">{escape(m["license"])}</a>')
    parts = [
        f'<figure><a href="{escape(m["page"])}"><img src="{escape(m["url"])}" alt="{escape(m["title"])}"'
        + (f' width="{m["width"]}"' if m.get("width") else "") + ' /></a>'
        f'<figcaption>{credit}</figcaption></figure>',
        (f'<blockquote><p>{escape(c["aphorism"]["text"])}</p><footer>— {escape(c["title"].split(" (")[0])}, '
         f'<cite>{escape(c["aphorism"]["work"])}</cite></footer></blockquote>') if c.get("aphorism") else "",
        f'<p>{escape(c["why"]["text"])}</p>',
        f'<p><strong>Notice:</strong> {escape(c["notice"]["text"])}</p>',
    ]
    v = c.get("video")
    if v:
        parts.append(f'<p><a href="{escape(v["page"])}"><img src="{escape(v["url"])}" alt="Video: {escape(v["title"])}"'
                     f' width="400" /></a><br />▶ <a href="{escape(v["page"])}">Watch: {escape(v["title"])}</a> '
                     f'({escape(v["author"])}, {escape(v["license"])})</p>')
    parts.append("<ul>" + "".join(f'<li><a href="{escape(u)}">{escape(n)}</a></li>' for n, u in c["sources"]) + "</ul>")
    tags = [DOMAIN_LABEL[c["domain"]]]
    if c.get("anniversary"):
        tags.append(f'{c["anniversary"]["years"]}-year anniversary this week')
    if c.get("linked_to"):
        tags.append(f'connects to: {escape(c["linked_to"]["title"])}')
    parts.append(f'<p><small>{" · ".join(tags)}</small></p>')
    return "\n".join(parts)


def build(cards, now=None):
    base = config.FEED_BASE_URL
    now = now or datetime.now().astimezone()
    items = []
    for c in cards[: config.FEED_MAX_ITEMS]:
        m = c["media"]
        pub = format_datetime(datetime.fromisoformat(c["published_at"]))
        dims = "".join(f' {k}="{m[k]}"' for k in ("width", "height") if m.get(k))
        lead = f'“{c["aphorism"]["text"]}” ' if c.get("aphorism") else ""
        summary = f'{lead}{c["why"]["text"]} Notice: {c["notice"]["text"]}'
        html = card_html(c).replace("]]>", "]]]]><![CDATA[>")
        items.append(f"""  <item>
    <title>{xesc(c["title"])}</title>
    <link>{xesc(c["wikipedia"])}</link>
    <guid isPermaLink="false">https://www.wikidata.org/entity/{c["qid"]}</guid>
    <pubDate>{pub}</pubDate>
    <category>{DOMAIN_LABEL[c["domain"]]}</category>
    <description>{xesc(summary)}</description>
    <content:encoded><![CDATA[{html}]]></content:encoded>
    <media:content url={quoteattr(m["url"])} medium="image"{f' type="{m["mime"]}"' if m.get("mime") else ""}{dims}>
      <media:title>{xesc(m["title"])}</media:title>
      <media:credit role="author">{xesc(m["author"])}</media:credit>
      <media:license type="text/html" href={quoteattr(m["license_url"])}>{xesc(m["license"])}</media:license>
    </media:content>
    <media:thumbnail url={quoteattr(m["url"])} />
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:media="http://search.yahoo.com/mrss/">
<channel>
  <title>{xesc(config.FEED_TITLE)}</title>
  <link>{xesc(base)}/</link>
  <description>{xesc(config.FEED_DESCRIPTION)}</description>
  <language>en</language>
  <atom:link href="{xesc(base)}/feed.xml" rel="self" type="application/rss+xml" />
  <lastBuildDate>{format_datetime(now)}</lastBuildDate>
  <generator>culture-cards</generator>
{chr(10).join(items)}
</channel>
</rss>
"""


def build_index(cards):
    body = "\n".join(
        f'<article><h2><a href="{escape(c["wikipedia"])}">{escape(c["title"])}</a></h2>'
        f'<p class="meta">{DOMAIN_LABEL[c["domain"]]} · {c["published_at"][:10]}</p>{card_html(c)}</article>'
        for c in cards[: config.FEED_MAX_ITEMS])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(config.FEED_TITLE)}</title>
<link rel="alternate" type="application/rss+xml" title="{escape(config.FEED_TITLE)}" href="feed.xml">
<style>
body{{max-width:42rem;margin:2rem auto;padding:0 1rem;font:17px/1.6 Georgia,serif;color:#222;background:#fdfcf9}}
h1{{font-weight:normal}} h2{{font-size:1.25rem;margin-bottom:.2rem}} h2 a{{color:#222}}
.meta{{color:#777;font-size:.85rem;margin-top:0}} img{{max-width:100%;height:auto}}
figcaption,small{{color:#666;font-size:.8rem}} article{{border-top:1px solid #ddd;padding:1.5rem 0}}
</style></head><body>
<h1>{escape(config.FEED_TITLE)}</h1><p>{escape(config.FEED_DESCRIPTION)} <a href="feed.xml">RSS feed</a></p>
{body}
</body></html>
"""
