# Living Zwolle

Zwolle en Hattem op de engine van [Living Boston](https://github.com/RealMithrandir/living-boston), in de huisstijl van
CityMaker. Een experiment van CityMaker Citylabs, de tweede Nederlandse stad na de regio Amsterdam (`cities/regio-amsterdam/`).
Alles wat de Nederlandse steden delen (de bake met 3DBAG, BGT, AHN en de kaartlagen, de live feeds, de stijl) staat in
[`cities/_nl/`](../_nl/README.md).

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader van 20 × 20 km rond de binnenstad, van Stadshagen tot Hattem en Hessenpoort; plekken en teksten |
| `bake.json` | Het OpenStreetMap-extract van heel Nederland: het kader gaat over de grens van Overijssel en Gelderland |
| `bake.sh` | Eén regel: het Nederlandse recept in `cities/_nl/bake.sh` |
| `theme.css` | Importeert de CityMaker-stijl uit `cities/_nl/` |
| `boot.svg` | De lijntekening op het laadscherm: trein, Sassenpoort, Grote Kerk, Peperbus, trapgevels en de boogbrug over de IJssel |
| `adapters/nl.ts` + `registry/sources.json` | De Nederlandse feeds en hun bronrecords |

## Bakken en draaien

Met een eigen tegelmap en een eigen geschiedenis, zodat de regio Amsterdam in `web/public/city` blijft staan:

```sh
EP_ONLINE_KEY_FILE=pad/naar/.env.local TILES_DIR=.geo/zwolle-tegels CITY=zwolle sh tools/bake.sh
TILES_DIR=.geo/zwolle-tegels DATA_DIR=data-zwolle CITY=zwolle npm run dev
```

## Nog te doen

- **Vliegtuigen.** Zwolle heeft geen vliegveld in de buurt; `air` toont wat er binnen 30 zeemijl overvliegt.
