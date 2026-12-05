"""Bouwt feed.xml (podcast-RSS) uit afleveringen.json.

Nieuwe aflevering toevoegen:
  1. zet de MP3 in afleveringen/
  2. voeg bovenaan afleveringen.json een item toe met:
     bestand, titel, omschrijving, datum (YYYY-MM-DDTHH:MM:SS+01:00)
     en optioneel links: [{"titel": ..., "url": ...}] (shownotes)
     Hoofdstukken: zet <stam>.chapters.json naast de MP3 (maakt tribunekat_tts.py).
  3. python3 build_feed.py   (vult grootte en duur automatisch in)
"""
import json, os, subprocess

try:
    from mutagen.id3 import ID3, CHAP, CTOC, TIT2, CTOCFlags, ID3NoHeaderError
except ImportError:  # pip install --break-system-packages mutagen
    ID3 = None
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


def seconden(pad):
    s = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", pad], capture_output=True, text=True).stdout.strip()
    return float(s or 0)


def id3_hoofdstukken(mp3, hoofdstukken):
    """Zet de hoofdstukken ook in de MP3 zelf (ID3 CHAP), voor apps die geen JSON lezen."""
    if ID3 is None:
        return
    try:
        tags = ID3(mp3)
    except ID3NoHeaderError:
        tags = ID3()
    tags.delall("CHAP"); tags.delall("CTOC")
    eind_totaal = int(seconden(mp3) * 1000)
    ids = []
    for i, h in enumerate(hoofdstukken):
        start = int(h["startTime"] * 1000)
        eind = int(hoofdstukken[i + 1]["startTime"] * 1000) if i + 1 < len(hoofdstukken) else eind_totaal
        cid = f"ch{i}"
        ids.append(cid)
        tags.add(CHAP(element_id=cid, start_time=start, end_time=eind,
                      sub_frames=[TIT2(encoding=3, text=[h["title"]])]))
    tags.add(CTOC(element_id="toc", flags=CTOCFlags.TOP_LEVEL | CTOCFlags.ORDERED,
                  child_element_ids=ids, sub_frames=[TIT2(encoding=3, text=["Hoofdstukken"])]))
    tags.save(mp3)


def main():
    eps = json.load(open(os.path.join(HERE, "afleveringen.json"), encoding="utf-8"))
    items = []
    for e in eps:
        pad = os.path.join(HERE, "afleveringen", e["bestand"])
        url = f"{BASE}/afleveringen/{e['bestand']}"
        datum = format_datetime(datetime.fromisoformat(e["datum"]))
        stam = os.path.splitext(e["bestand"])[0]
        hpad = os.path.join(HERE, "afleveringen", stam + ".chapters.json")
        hoofdstuk_tag = ""
        if os.path.exists(hpad):
            id3_hoofdstukken(pad, json.load(open(hpad, encoding="utf-8"))["chapters"])
            hoofdstuk_tag = (f'\n      <podcast:chapters url="{BASE}/afleveringen/{stam}.chapters.json" '
                             f'type="application/json+chapters"/>')
        notes = escape(e["omschrijving"])
        if e.get("links"):
            notes += "\n\nBronnen:\n" + "\n".join(escape(f"- {l['titel']}: {l['url']}") for l in e["links"])
        items.append(f"""    <item>
      <title>{escape(e['titel'])}</title>
      <description>{notes}</description>
      <pubDate>{datum}</pubDate>
      <guid isPermaLink="false">{escape(e['bestand'])}</guid>
      <enclosure url="{url}" length="{os.path.getsize(pad)}" type="audio/mpeg"/>
      <itunes:duration>{duur(pad)}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>{hoofdstuk_tag}
    </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>De Tribunekat</title>
    <link>{BASE}/</link>
    <atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>
    <language>nl</language>
    <description>Persoonlijk sportjournaal over de Buffalo Bills, wielrennen, schaatsen, FC Twente, Manchester United en atletiek: reviews, previews en nieuws.</description>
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
