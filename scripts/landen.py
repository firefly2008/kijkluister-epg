#!/usr/bin/env python3
"""Maak een channels.xml voor iptv-org/epg met de zenders van een heel land.

Alleen voor Europese landen waar geen kant-en-klare gids voor bestaat; de andere landen
haalt Kijkluister bij epgshare01.online. Elke zender krijgt een id die op het land eindigt
("ETV.ee"), zodat zenders met dezelfde naam uit verschillende landen niet door elkaar lopen.

Gebruik: landen.py <epg-repo> <land> <uitvoer.xml>
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# land -> [(bestand onder sites/, begin van de site_id, alleen zenders waarvan de id op dit land eindigt)]
SOURCES = {
    "ee": [("teliatv.ee/teliatv.ee_et", "", False)],
    "is": [("ruv.is/ruv.is", "", False), ("sjonvarp.is/sjonvarp.is", "", False)],
    "si": [("neo.io/neo.io", "", False)],
    "mk": [("maxtvgo.mk/maxtvgo.mk", "", False)],
    "me": [("tvprofil.com/tvprofil.com", "me/", False)],
    "xk": [("ipko.tv/ipko.tv", "", False)],
    "md": [("epg.iptvx.one/epg.iptvx.one", "", True)],
    "by": [("epg.iptvx.one/epg.iptvx.one", "", True)],
    "ru": [("epg.iptvx.one/epg.iptvx.one", "", True)],
}


def main() -> int:
    repo, country, output = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    root = ET.Element("channels")
    names, ids = set(), set()
    for name, prefix, only_own in SOURCES[country]:
        for ch in ET.parse(repo / "sites" / f"{name}.channels.xml").getroot().iter("channel"):
            label = (ch.text or "").strip()
            own = (ch.get("xmltv_id") or "").split("@", 1)[0]
            is_own = own.lower().endswith("." + country)
            if not label or not ch.get("site_id", "").startswith(prefix) or (only_own and not is_own):
                continue
            # Een id kan maar één keer voorkomen: SD en HD van een zender houden elk hun eigen naam
            xid = own if is_own and own not in ids else re.sub(r"\s+", ".", label) + "." + country
            if label.lower() in names or xid in ids:
                continue
            names.add(label.lower())
            ids.add(xid)
            el = ET.SubElement(root, "channel", {"site": ch.get("site"), "site_id": ch.get("site_id"),
                                                 "lang": ch.get("lang") or country, "xmltv_id": xid})
            el.text = label
    ET.indent(root)
    output.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    print(f"{country}: {len(root)} zenders")
    return 0 if len(root) else 1


if __name__ == "__main__":
    sys.exit(main())
