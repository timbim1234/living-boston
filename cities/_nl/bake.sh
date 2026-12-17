#!/bin/sh
# A Dutch city: the worldwide recipe (tools/bake/world.sh) with the national registers put in where they are better.
# A city's own bake.sh runs this: `exec sh cities/_nl/bake.sh`. Run through `npm run bake` (tools/bake.sh), which sets
# CITY, ROOT, G and OUT. Every script is in cities/_nl/bake/ and reads the frame from cities/<CITY>/city.json; see
# cities/_nl/README.md.
#   buildings   3DBAG: measured heights (LoD1.3) for the bake, then the LoD2.2 models with their real roofs
#   labels      EP-Online energy labels per pand (needs EP_ONLINE_API_KEY or EP_ONLINE_KEY_FILE, else skipped)
#   ground      BGT: the surveyed surfaces (roads, cycle paths, pavements, yards, green, water)
#   bridges     BGT decks and piers at the AHN's heights, with the pylons, stays and arches of the big ones, and their
#               approaches on the AHN's ground
#   trees       AHN: every tree with its measured height and crown
#   lights      BGT: every lichtmast where the municipality keeps them there, on the bridge decks too
#   data layer  CBS, RIVM, EP-Online, PBL (RUDIFUN) per neighbourhood and the Klimaateffectatlas, in cities/<CITY>/static/stats
set -e
: "${ROOT:?run this with: npm run bake}"; cd "$ROOT"; B=tools/bake; C=cities/$CITY; NL=cities/_nl/bake
mkdir -p "$G/overture" "$G/osm"
V=$ROOT/.geo/venv-world
[ -x "$V/bin/python" ] || { uv venv -q --python 3.12 "$V"; uv pip install -q --python "$V/bin/python" -r $B/requirements.txt; }
PY=$V/bin/python
# what was fetched for another frame is fetched again: Overture's clip, OpenStreetMap's layers, the ground grid, the BGT
FRAME=$("$PY" -c "import json; b=json.load(open('$C/city.json'))['bounds']; print(b['south'], b['west'], b['north'], b['east'])")
if [ "$(cat "$G/frame.txt" 2>/dev/null)" != "$FRAME" ]; then
  [ -f "$G/frame.txt" ] && echo "the frame changed: fetching what depends on it again"
  rm -f "$G"/overture/*.parquet "$G"/osm/layers*.pkl "$G"/ras/*.npy "$G"/bgt/extract.zip "$G"/bgt/surfaces.pkl.gz
  echo "$FRAME" > "$G/frame.txt"
fi
# A fresh Overture clip replaces the kept copy of its buildings
[ -s "$G/overture/water.parquet" ] || { rm -f "$G/overture/building_overture.parquet"; "$PY" $B/fetch_overture.py "$G/overture"; }
# the 3DBAG's roof parts (fetched once into $G/3dbag), the energy labels of their panden (EP-Online; needs
# EP_ONLINE_API_KEY, else skipped), then the buildings again from the cache, now carrying their labels
"$PY" $NL/bag3d.py "$G"
"$PY" $NL/energielabels.py "$G"
[ -s "$G/ep-online/labels.json" ] && "$PY" $NL/bag3d.py "$G"
# the ground as it is laid out: the BGT's surveyed surfaces (PDOK, CC BY 4.0; one extract for the frame, a few minutes)
# put into OpenStreetMap's layers, which the bake then lays over the ground (OpenStreetMap is read here first for that)
[ -s "$G/osm/region.osm.pbf" ] || { OSM=$("$PY" -c "import json; print(json.load(open('$C/bake.json'))['osm'])"); curl -fSL --retry 3 -o "$G/osm/region.osm.pbf.part" "$OSM" && mv "$G/osm/region.osm.pbf.part" "$G/osm/region.osm.pbf"; }
[ -s "$G/osm/layers.pkl" ] || { rm -f "$G/osm/layers.osm.pkl"; "$PY" $B/osm_extract.py "$G/osm/region.osm.pbf" "$G/osm/layers.pkl"; }
"$PY" $NL/fetch_bgt.py "$G/bgt"
"$PY" $NL/bgt_layers.py "$G"
# the bridges as they stand: the BGT's decks and piers at the heights the AHN measured, and the pylons, stays and arches
# of the big ones (a few minutes; bake.py puts the roads on the decks, meshes.py draws the rest)
"$PY" $NL/bruggen.py "$G"
# the ground as the AHN measured it at 2.5 m, for the embankments that carry a road or a railway up to a bridge: bake.py
# lays the approaches on it (a few minutes the first time; kept in $G/ras/grond.npy)
"$PY" $NL/grond.py "$G"
sh $B/world.sh
# the buildings as they are: the 3DBAG's LoD2.2 models (real roofs, dormers, towers) in place of the extruded parts
# (about 450 MB download once for the Amsterdam region, 2 minutes), then the tiles encoded again for the new city version
"$PY" $NL/fetch_lod22.py "$G"
"$PY" $NL/meshes.py "$G" "$OUT"
# every tree as the AHN measured it: its height and crown, from the 1 m surface and ground models (PDOK, CC0), in place of
# OpenStreetMap's trees and the scatter in parks (about 600 squares of 1 km for the Amsterdam region, 2 minutes)
"$PY" $NL/bomen.py "$G" "$OUT"
# the street lights where they stand: every lichtmast in the BGT, in place of the guessed ones wherever the municipality
# keeps them there (most do; cells of 250 m with fewer than 4 keep the guessed lamps), on a bridge deck where there is one
"$PY" $NL/lampen.py "$G" "$OUT"
# Amsterdam only: the street lights of the municipal register in place of the BGT's or guessed ones, and its towers to come
"$PY" $NL/maps_amsterdam.py lamps "$G" "$OUT"
"$PY" $NL/maps_amsterdam.py future "$G" "$OUT"
"$PY" $B/codec.py "$OUT"
# the data layer beside the tiles: CBS and RIVM per neighbourhood, energy labels per neighbourhood, KEA climate maps
"$PY" $NL/cbs.py
"$PY" $NL/labels_buurt.py "$G"
# RUDIFUN densities and the Gebiedstegels type per neighbourhood (PBL), from the Citylabs repository beside this one, or RUDIFUN_CSV
"$PY" $NL/rudifun.py
"$PY" $NL/kea.py
# venues, public art and markets for the City life layers (OpenStreetMap)
"$PY" $NL/plekken.py "$G/osm/region.osm.pbf"
# Amsterdam only: figures per neighbourhood and the live layers' file from the municipality's Maps Data
"$PY" $NL/maps_amsterdam.py layer "$G"
echo "$CITY baked into $OUT"
