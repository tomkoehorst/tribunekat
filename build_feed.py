"""Bouwt feed.xml (podcast-RSS) uit afleveringen.json.

Nieuwe aflevering toevoegen:
  1. zet de MP3 in afleveringen/
  2. voeg bovenaan afleveringen.json een item toe met:
     bestand, titel, omschrijving, datum (YYYY-MM-DDTHH:MM:SS+01:00)
  3. python3 build_feed.py   (vult grootte en duur automatisch in)
"""
import json, os, subprocess
from datetime import datetime
from email.utils import format_datetime
from xml.sax.saxutils import escape

BASE = "https://tomkoehorst.github.io/tribunekat"
HERE = os.path.dirname(os.path.abspath(__file__))


def duur(pad):
    s = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", pad], capture_output=True, text=True).stdout.strip()
    s = int(float(s or 0))
    return f"{s // 60}:{s % 60:02d}"


def main():
    eps = json.load(open(os.path.join(HERE, "afleveringen.json"), encoding="utf-8"))
    items = []
    for e in eps:
        pad = os.path.join(HERE, "afleveringen", e["bestand"])
        url = f"{BASE}/afleveringen/{e['bestand']}"
        datum = format_datetime(datetime.fromisoformat(e["datum"]))
        items.append(f"""    <item>
      <title>{escape(e['titel'])}</title>
      <description>{escape(e['omschrijving'])}</description>
      <pubDate>{datum}</pubDate>
      <guid isPermaLink="false">{escape(e['bestand'])}</guid>
      <enclosure url="{url}" length="{os.path.getsize(pad)}" type="audio/mpeg"/>
      <itunes:duration>{duur(pad)}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>De Tribunekat</title>
    <link>{BASE}/</link>
    <atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>
    <language>nl</language>
    <description>Persoonlijk sportjournaal over FC Twente en de Buffalo Bills: reviews, previews, nieuws en blessures. Twee keer per week.</description>
    <itunes:author>De Tribunekat</itunes:author>
    <itunes:image href="{BASE}/cover.jpg"/>
    <image><url>{BASE}/cover.jpg</url><title>De Tribunekat</title><link>{BASE}/</link></image>
    <itunes:category text="Sports"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
{chr(10).join(items)}
  </channel>
</rss>
"""
    open(os.path.join(HERE, "feed.xml"), "w", encoding="utf-8").write(feed)
    print(f"feed.xml: {len(items)} afleveringen")


if __name__ == "__main__":
    main()
