"""Energy labels per building from EP-Online (RVO), for the buildings in the frame.

EP-Online's full set (the "totaalbestand": a 350 MB zip holding 8.5 GB of XML, renewed monthly) names for every label the
BAG buildings (panden) it belongs to. This keeps the labels of the panden the 3DBAG step fetched and writes
$G/ep-online/labels.json: { pand id: [class code, labels, of which homes] } plus the single labels, for the neighbourhood
figures. Class codes run 1 (A++++) to 11 (G); a pand with several labels (an apartment block) gets the median.

The download needs a free key from https://epbdwebservices.rvo.nl/ in EP_ONLINE_API_KEY (or in the file named by
EP_ONLINE_KEY_FILE, as KEY=value). The zip is kept in $G/../ep-online/ and fetched again only when it is a month old.

  python energielabels.py $G
"""
import glob, json, os, re, sys, time, urllib.request, zipfile

G = sys.argv[1]; SHARED = os.path.join(os.path.dirname(os.path.abspath(G)), 'ep-online'); os.makedirs(SHARED, exist_ok=True)
ZIP = os.path.join(SHARED, 'totaal.zip'); OUT = os.path.join(G, 'ep-online'); os.makedirs(OUT, exist_ok=True)
CLASSES = ['A++++', 'A+++', 'A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G']

def key():
    k = os.environ.get('EP_ONLINE_API_KEY')
    if not k and os.environ.get('EP_ONLINE_KEY_FILE'):
        for line in open(os.environ['EP_ONLINE_KEY_FILE'], encoding='utf8'):
            if line.startswith('EP_ONLINE_API_KEY='): k = line.split('=', 1)[1].strip().strip('"\'')
    return k

if not os.path.exists(ZIP) or time.time() - os.path.getmtime(ZIP) > 30 * 86400:
    k = key()
    if not k:
        print('energielabels: no EP_ONLINE_API_KEY, so no labels', flush=True); sys.exit(0)
    info = json.loads(urllib.request.urlopen(urllib.request.Request('https://public.ep-online.nl/api/v5/Mutatiebestand/DownloadInfo',
                      headers={'Authorization': k, 'User-Agent': 'living-city-bake'}), timeout=60).read())
    print('energielabels: downloading', info['bestandsnaam'], flush=True)
    with urllib.request.urlopen(urllib.request.Request(info['downloadUrl'], headers={'User-Agent': 'living-city-bake'}), timeout=600) as r, open(ZIP + '.part', 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)
    os.replace(ZIP + '.part', ZIP)

# the panden in the frame, from the pages the 3DBAG step kept
want = set()
for fn in glob.glob(os.path.join(G, '3dbag', '*_*.json')):
    for f in json.load(open(fn)):
        i = (f['properties'].get('identificatie') or '').rsplit('.', 1)[-1]
        if i: want.add(i)
print(f'energielabels: {len(want)} panden in the frame', flush=True)

# The XML is written one element to a line, so a line scan is many times faster than an XML parser
TAG = re.compile(r'<(Gebouwklasse|Energieklasse|BAGPandID|BAGVerblijfsobjectID|Registratiedatum)>([^<]*)<')
certs, cur, n = [], {}, 0
z = zipfile.ZipFile(ZIP); name = z.infolist()[0].filename
with z.open(name) as raw:
    for line in raw:
        if b'</Pandcertificaat>' in line:
            n += 1
            ps = [p for p in cur.get('BAGPandID', []) if p in want]
            if ps and cur.get('Energieklasse') in CLASSES:
                certs.append([ps[0], CLASSES.index(cur['Energieklasse']) + 1, cur.get('Gebouwklasse', ''), cur.get('BAGVerblijfsobjectID', ''), cur.get('Registratiedatum', '')])
            cur = {}
            if n % 1000000 == 0: print(f'energielabels: {n} labels read, {len(certs)} in the frame', flush=True)
            continue
        if b'<' not in line: continue
        m = TAG.search(line.decode('utf8', 'replace'))
        if m:
            if m.group(1) == 'BAGPandID': cur.setdefault('BAGPandID', []).append(m.group(2))
            else: cur[m.group(1)] = m.group(2)

# one label per address: the newest
last = {}
for c in certs:
    k = c[3] or (c[0] + c[4])
    if k not in last or c[4] > last[k][4]: last[k] = c
certs = list(last.values())
per = {}
for p, cl, gk, _, _ in certs: per.setdefault(p, []).append((cl, gk == 'W'))
labels = {p: [sorted(c for c, _ in v)[len(v) // 2], len(v), sum(1 for _, w in v if w)] for p, v in per.items()}
json.dump({'built': time.strftime('%Y-%m-%d'), 'source': name, 'classes': CLASSES, 'labels': labels,
           'certs': [[p, cl, 1 if gk == 'W' else 0] for p, cl, gk, _, _ in certs]}, open(os.path.join(OUT, 'labels.json'), 'w'))
print(f'energielabels: {n} labels read, {len(certs)} addresses in {len(labels)} panden in the frame', flush=True)
