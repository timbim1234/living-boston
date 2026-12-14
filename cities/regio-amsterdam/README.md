# Living Aalsmeer

Een eerste versie van Aalsmeer op de engine van [Living Boston](https://github.com/RealMithrandir/living-boston), in de
huisstijl van CityMaker. Een experiment van CityMaker Citylabs.

## Wat er in deze map staat

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader (23 × 23 km, van Aalsmeer en de Westeinderplassen tot Amstelveen en Amsterdam tot aan het IJ), Schiphol met zijn banen, plekken, teksten |
| `bake.json` | Waar de kaart van gebakken wordt: het OpenStreetMap-extract van Noord-Holland |
| `bake.sh` + `bake/` | De bake van de wereldwijde recipe, met de gebouwen uit de 3DBAG in plaats van die van Overture, en de kaartlagen |
| `static/stats/` | De kaartlagen die met de app meegaan (gemaakt door de bake): buurtcijfers en klimaatkaarten |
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
EP_ONLINE_KEY_FILE=pad/naar/.env.local CITY=aalsmeer sh tools/bake.sh   # 30 tot 60 minuten, ongeveer 1,5 GB downloads
CITY=aalsmeer npm run dev               # http://localhost:5173
```

## Gebouwen uit de 3DBAG

`bake/bag3d.py` haalt alle dakdelen (LoD1.3) in het kader op bij de WFS van de [3DBAG](https://3dbag.nl/) (TU Delft en 3DGI,
CC BY 4.0) en schrijft ze in de vorm van Overture, zodat de gewone bake ze leest:

- **Hoogte**: het 70e percentiel van het dak min het maaiveld, per dakdeel. Een huis met een lage aanbouw of een hal met
  een hoger kantoor houdt zo zijn trappen.
- **Dak**: een schuin dak krijgt zijn nok en een zadeldak; een plat dak blijft plat.
- **Kassen** (`b3_kas_warenhuis`, `b3_is_glas_dak`) krijgen een eigen uiterlijk: licht glas, nokken, en 's nachts bij de
  helft het oranje groeilicht.
- **Bouwjaar** (`oorspronkelijkbouwjaar`) gaat mee, zodat **Tijd → De stad in een jaar** Aalsmeer laat groeien.
- Overture-gebouwen die buiten elk 3DBAG-pand vallen, blijven staan.

De WFS-pagina's worden bewaard in `.geo/aalsmeer/3dbag/`; gooi die map weg om opnieuw op te halen. De omrekening van RD
naar WGS84 staat in `bake/rd.py` (de benaderingsformules, beter dan een meter), zodat er geen PROJ-installatie nodig is.

## Kaartlagen

De knop **Kleur de kaart op** (sneltoets `K`) kleurt de buurten of de gebouwen naar een cijfer, in de stijl van de
Kaartenbak-ontwerpen. De opzet (een textuur over grond en gebouwen, `uZoneTex` in `env.ts`) en de CBS- en RIVM-scripts
komen uit [Living Eindhoven](https://github.com/jdungen/living-eindhoven) (MIT).

| Script | Bron | Wat het maakt |
|---|---|---|
| `bake/cbs.py` | CBS Kerncijfers wijken en buurten, 2016 tot nu (CC BY 4.0), grenzen van PDOK | `static/stats/buurten.json` + `buurten.png` (een raster van 20 m met de buurt per cel) |
| `bake/gezondheid.py` | RIVM Gezondheidsmonitor (CC BY 4.0) | gezondheidscijfers in hetzelfde bestand |
| `bake/energielabels.py` | EP-Online (RVO), het totaalbestand; sleutel in `EP_ONLINE_API_KEY` of `EP_ONLINE_KEY_FILE` | het label per pand, in de tegels (**Energielabel per gebouw**) |
| `bake/labels_buurt.py` | idem | per buurt: woningen met label, aandeel A of beter, aandeel E/F/G |
| `bake/kea.py` | Klimaateffectatlas (WMS van de landelijke atlas) | `static/stats/kea/*.png`: hitte-eiland, gevoelstemperatuur, afstand tot koelte, overstromingskans, bodemdaling |

Een aandeel energielabels is een aandeel van de woningen **met** een label: niet elke woning heeft er een.

## Live feeds uit Living Eindhoven

Drie landelijke feeds komen uit Living Eindhoven en zijn hier op het kader en in het Nederlands gezet:

| Adapter | Bron | Op de kaart |
|---|---|---|
| `adapters/env/luchtmeetnet.ts` | Luchtmeetnet (RIVM, GGD) | de 14 meetstations in het kader, met de luchtkwaliteitsindex |
| `adapters/roads/laden-parkeren.ts` | NDW DOT-NL en het Nationaal Parkeerregister (RDW) | openbare laadpunten (één per 250 m plus alle snelladers) en parkeergarages met vrije plaatsen |
| `adapters/transit/deelmobiliteit.ts` | Dashboard Deelmobiliteit (CROW) | deelfietsen en deelscooters, geteld per vak van 250 m |

De bronrecords staan in `registry/sources.json`.

Living Eindhoven (github.com/jdungen/living-eindhoven) valt onder de MIT-licentie, Copyright (c) 2026 Living Boston
contributors. Dat geldt voor de overgenomen delen: `bake/cbs.py`, `bake/gezondheid.py`, de opzet van de kaartlaag
(`web/src/ui/stats.ts`, `zone()` in `web/src/engine/env.ts`) en de drie adapters hierboven.

Zet `USER_AGENT` in `.env` op een naam en contactadres voordat het online gaat: OVapi vraagt dat in zijn gebruiksbeleid.

## Nog te doen

- **De rand van het kader.** Het extract is Noord-Holland; de zuid- en westrand (Kaag en Braassem, Nieuwkoop) en het
  stukje Utrecht in het zuidoosten missen straten. Heel Nederland (1,3 GB) of een eigen uitsnede lost dat op.
- **RUDIFUN.** De dichtheden van het PBL (FSI, GSI, OSR, MXI) passen als volgende hoofdstuk in de kaartlaag.
- **Gebouwkaarten.** De BAG (gebruik, oppervlakte, adressen) en de energielabels passen op de laag met gebouwrecords.
- **Nederlandse feeds.** Waterstand en wind van Rijkswaterstaat, KNMI-waarschuwingen, de treinen van NS.
- **Nederlands in de interface.** De engine is nog Engelstalig; alleen de teksten in `city.json` zijn Nederlands.
- **OV-lijnen op de kaart.** De dienstregeling van heel Nederland is te groot om zomaar te bakken; een uitsnede rond
  Aalsmeer zou de bussen op hun routes laten rijden.
