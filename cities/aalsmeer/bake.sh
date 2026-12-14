#!/bin/sh
# Aalsmeer: the worldwide recipe (tools/bake/world.sh), with the 3DBAG's measured buildings in place of Overture's.
# Run through `npm run bake` (tools/bake.sh), which sets CITY, ROOT, G and OUT.
set -e
: "${ROOT:?run this with: npm run bake}"; cd "$ROOT"; B=tools/bake; C=cities/$CITY
mkdir -p "$G/overture"
V=$ROOT/.geo/venv-world
[ -x "$V/bin/python" ] || { uv venv -q --python 3.12 "$V"; uv pip install -q --python "$V/bin/python" -r $B/requirements.txt; }
PY=$V/bin/python
# A fresh Overture clip replaces the kept copy of its buildings
[ -s "$G/overture/water.parquet" ] || { rm -f "$G/overture/building_overture.parquet"; "$PY" $B/fetch_overture.py "$G/overture"; }
# the 3DBAG's roof parts (fetched once into $G/3dbag), the energy labels of their panden (EP-Online; needs
# EP_ONLINE_API_KEY, else skipped), then the buildings again from the cache, now carrying their labels
"$PY" $C/bake/bag3d.py "$G"
"$PY" $C/bake/energielabels.py "$G"
[ -s "$G/ep-online/labels.json" ] && "$PY" $C/bake/bag3d.py "$G"
sh $B/world.sh
# the data layer beside the tiles: CBS and RIVM per neighbourhood, energy labels per neighbourhood, KEA climate maps
"$PY" $C/bake/cbs.py
"$PY" $C/bake/labels_buurt.py "$G"
"$PY" $C/bake/kea.py
