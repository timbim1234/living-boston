# Living Regio Amsterdam

Aalsmeer, Amstelveen en Amsterdam (met Amsterdam-Noord) op de engine van
[Living Boston](https://github.com/RealMithrandir/living-boston), in de huisstijl van CityMaker. Een experiment van
CityMaker Citylabs, en het sjabloon voor de regio Amsterdam. Alles wat de Nederlandse steden delen (de bake met 3DBAG,
BGT, AHN en de kaartlagen, de live feeds, de stijl) staat in [`cities/_nl/`](../_nl/README.md).

## Wat er in deze map staat

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader (23 × 26 km, van Aalsmeer en de Westeinderplassen tot Amstelveen, Amsterdam en Amsterdam-Noord), Schiphol met zijn banen, plekken, teksten |
| `bake.json` | Waar de kaart van gebakken wordt: het OpenStreetMap-extract van Noord-Holland |
| `bake.sh` | Eén regel: het Nederlandse recept in `cities/_nl/bake.sh` |
| `static/stats/` | De kaartlagen die met de app meegaan (gemaakt door de bake): buurtcijfers en klimaatkaarten |
| `theme.css` | Importeert de CityMaker-stijl uit `cities/_nl/` |
| `boot.svg` | De lijntekening op het laadscherm: kassen, watertoren, dorp, veiling, molen en een vliegtuig |
| `adapters/nl.ts` | Zet de Nederlandse feeds aan (OV, luchtkwaliteit, laden en parkeren, deelmobiliteit) |
| `registry/sources.json` | De bronrecords van die feeds |

## Bakken en draaien

```sh
EP_ONLINE_KEY_FILE=pad/naar/.env.local CITY=regio-amsterdam sh tools/bake.sh   # ongeveer een uur, 2 tot 3 GB downloads
CITY=regio-amsterdam npm run dev               # http://localhost:5173
```

## Nog te doen

- **De rand van het kader.** Het extract is Noord-Holland; de zuid- en westrand (Kaag en Braassem, Nieuwkoop) en het
  stukje Utrecht in het zuidoosten missen straten. Heel Nederland (1,3 GB) of een eigen uitsnede lost dat op.
- **OV-lijnen op de kaart**: een uitsnede van de dienstregeling rond het kader zou de bussen op hun routes laten rijden.
