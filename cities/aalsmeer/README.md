# Living Aalsmeer

Een eerste versie van Aalsmeer op de engine van [Living Boston](https://github.com/RealMithrandir/living-boston), in de
huisstijl van CityMaker. Een experiment van CityMaker Citylabs.

## Wat er in deze map staat

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader (14 × 14 km, met de Westeinderplassen en de Aalsmeerbaan), Schiphol met zijn banen, plekken, teksten |
| `bake.json` | Waar de kaart van gebakken wordt: het OpenStreetMap-extract van Noord-Holland |
| `theme.css` + `theme/` | De CityMaker-stijl: Roboto, kleuren uit de Figma-tokens, witte panelen, het logo |
| `boot.svg` | De lijntekening op het laadscherm: kassen, watertoren, dorp, veiling, molen en een vliegtuig |
| `adapters/transit/ovapi.ts` | Bussen en tram 25 uit OVapi (GTFS-realtime voor heel Nederland) |
| `registry/sources.json` | Het bronrecord van die feed |

## Draaien op Windows

De bake is voor Linux en macOS geschreven, maar draait in Git Bash met een gewone Python 3.12:

```sh
python -m venv .geo/venv-world
.geo/venv-world/Scripts/python.exe -m pip install -r tools/bake/requirements.txt
mkdir -p .geo/venv-world/bin
printf '#!/bin/sh\nexec "$(dirname "$0")/../Scripts/python.exe" "$@"\n' > .geo/venv-world/bin/python
CITY=aalsmeer sh tools/bake.sh          # 10 tot 20 minuten, ongeveer 400 MB downloads
CITY=aalsmeer npm run dev               # http://localhost:5173
```

Zet `USER_AGENT` in `.env` op een naam en contactadres voordat het online gaat: OVapi vraagt dat in zijn gebruiksbeleid.

## Nog te doen

- **De rand van het kader.** Het extract is Noord-Holland; de zuid- en westrand (Kaag en Braassem, Nieuwkoop) missen straten.
  Heel Nederland (1,3 GB) of een eigen uitsnede lost dat op.
- **Echte gebouwhoogtes.** De hoogtes komen nu uit OpenStreetMap en Overture, of zijn geschat. De 3DBAG heeft voor elk
  pand in Nederland een gemeten hoogte en dakvorm; een eigen `bake.sh` kan die gebruiken, zoals Boston zijn 3D-model gebruikt.
- **Gebouwkaarten.** De BAG (bouwjaar, gebruik, oppervlakte) past op de laag met gebouwrecords.
- **Nederlandse feeds.** Waterstand en wind van Rijkswaterstaat, KNMI-waarschuwingen, de treinen van NS.
- **Nederlands in de interface.** De engine is nog Engelstalig; alleen de teksten in `city.json` zijn Nederlands.
- **OV-lijnen op de kaart.** De dienstregeling van heel Nederland is te groot om zomaar te bakken; een uitsnede rond
  Aalsmeer zou de bussen op hun routes laten rijden.
