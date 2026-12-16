#!/usr/bin/env python3
"""Vult de gids aan met extra XMLTV-gidsen (bijv. open-epg.com).

Gebruik: merge-extra.py guide.xml uit.xml dagen extra1.xml[.gz] [extra2 ...] -- lijst1.m3u [lijst2.m3u ...]

- Een zender uit een extra gids die (op naam) hoort bij een zender uit de m3u-lijsten of uit
  onze eigen gids krijgt onze tvg-id, zodat Kijkluister hem vanzelf koppelt.
  Heeft onze eigen gids voor die zender al programma's, dan blijven die staan (eigen bron eerst).
- Overige zenders uit de extra gids komen er met hun eigen id en naam bij; Kijkluister koppelt
  die op naam aan zenders uit een eigen IPTV-lijst.
- Alleen programma's van gisteren tot `dagen` dagen vooruit, zodat het bestand klein blijft.
"""
import gzip, re, sys, unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

def load(path):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    return ET.fromstring(data)

NOISE = re.compile(r'\b(u?hd|fhd|sd|4k|uhd|nl|be|vl|tv|\(?backup\)?)\b')
def norm(name):
    s = unicodedata.normalize('NFD', (name or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.replace('&', ' en ').replace('+', ' plus ')
    s = re.sub(r'[\(\)\[\]]', ' ', s)
    s = NOISE.sub(' ', s)
    return re.sub(r'[^a-z0-9]', '', s)

# Volwassenenzenders niet overnemen (de gids is voor het hele gezin)
ADULT = re.compile(r'brazzers|babes|desire|dorcel|hustler|playboy|private|redlight|xxx|climax|bang u|penthouse|vivid|blue hustler|passie', re.I)

def xmltv_time(v):
    m = re.match(r'(\d{14})\s*([+-]\d{4})?', v or '')
    if not m:
        return None
    t = datetime.strptime(m.group(1), '%Y%m%d%H%M%S')
    off = m.group(2) or '+0000'
    tz = timezone(timedelta(hours=int(off[1:3]), minutes=int(off[3:5])) * (1 if off[0] == '+' else -1))
    return t.replace(tzinfo=tz)

def m3u_names(paths):
    names = {}
    for p in paths:
        try:
            lines = open(p, encoding='utf-8', errors='replace').read().splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.startswith('#EXTINF'):
                continue
            tid = re.search(r'tvg-id="([^"]*)"', line)
            if not tid or not tid.group(1):
                continue
            name = line.rsplit(',', 1)[-1]
            names.setdefault(norm(name), tid.group(1))
            # tvg-id zelf ook als naam: "NPO1.nl@HD" -> "npo1"
            names.setdefault(norm(tid.group(1).split('@')[0].split('.')[0]), tid.group(1))
    return names

def main(argv):
    if '--' not in argv or len(argv) < 5:
        print(__doc__)
        return 2
    sep = argv.index('--')
    guide_path, out_path, days = argv[1], argv[2], int(argv[3])
    extras, m3us = argv[4:sep], argv[sep + 1:]

    guide = load(guide_path)
    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(days=1), now + timedelta(days=days)

    ours = {c.get('id'): c for c in guide.findall('channel')}
    counts = {}
    for p in guide.findall('programme'):
        counts[p.get('channel')] = counts.get(p.get('channel'), 0) + 1
    byname = m3u_names(m3us)
    for cid, c in ours.items():
        for d in c.findall('display-name'):
            byname.setdefault(norm(d.text), cid)
        byname.setdefault(norm(cid.split('@')[0].split('.')[0]), cid)

    insert_at = len(guide.findall('channel'))
    added_ch = matched = filled = progs = 0
    for path in extras:
        try:
            extra = load(path)
        except Exception as e:  # kapotte of lege download: de rest gaat gewoon door
            print(f'Overgeslagen: {path}: {e}')
            continue
        mapping = {}
        for c in extra.findall('channel'):
            eid = c.get('id')
            target = None
            for d in c.findall('display-name'):
                target = byname.get(norm(d.text))
                if target:
                    break
            if target is None:
                target = byname.get(norm(eid.split('@')[0].split('.')[0]))
            if target:
                matched += 1
                if counts.get(target, 0) > 0:
                    continue          # eigen bron heeft al programma's
                mapping[eid] = target
                filled += 1
                if target not in ours:
                    c.set('id', target)
                    guide.insert(insert_at, c); insert_at += 1
                    ours[target] = c; added_ch += 1
            else:
                if eid in ours or any(ADULT.search(d.text or '') for d in c.findall('display-name')):
                    continue
                # open-epg zet ".nl" achter de naam ("CNN.nl"); Kijkluister koppelt op naam,
                # dus ook de naam zonder landcode erbij
                for d in list(c.findall('display-name')):
                    bare = re.sub(r'\.(nl|be)$', '', (d.text or '').strip())
                    if bare and bare != d.text and not any(x.text == bare for x in c.findall('display-name')):
                        e = ET.SubElement(c, 'display-name'); e.text = bare
                mapping[eid] = eid
                guide.insert(insert_at, c); insert_at += 1
                ours[eid] = c; added_ch += 1
        for p in extra.findall('programme'):
            target = mapping.get(p.get('channel'))
            if not target:
                continue
            start = xmltv_time(p.get('start'))
            if start is None or start < lo or start > hi:
                continue
            p.set('channel', target)
            guide.append(p)
            progs += 1
        # Na deze extra gids tellen de gevulde zenders als 'heeft programma's'
        for t in set(mapping.values()):
            counts[t] = counts.get(t, 0) + 1

    print(f'Extra gidsen: {matched} zenders herkend, {filled} aangevuld, {added_ch} zenders erbij, {progs} programma\'s erbij')
    ET.ElementTree(guide).write(out_path, encoding='utf-8', xml_declaration=True)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv))
