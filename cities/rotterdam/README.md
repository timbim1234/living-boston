# Living Rotterdam

Rotterdam op de engine van [Living Boston](https://github.com/RealMithrandir/living-boston), in de huisstijl van CityMaker.
Een experiment van CityMaker Citylabs, naar het voorbeeld van Zwolle en Almere. Alles wat de Nederlandse steden delen (de bake
met 3DBAG, BGT, AHN en de kaartlagen, de live feeds, de stijl) staat in [`cities/_nl/`](../_nl/README.md).

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader van 20 × 20 km rond de Maas, van Schiedam tot Kralingen en van het vliegveld tot Feyenoord; plekken, water en teksten |
| `bake.json` | Het OpenStreetMap-extract van heel Nederland |
| `bake.sh` | Eén regel: het Nederlandse recept in `cities/_nl/bake.sh` |
| `theme.css` | Importeert de CityMaker-stijl uit `cities/_nl/` |
| `boot.svg` | De lijntekening op het laadscherm: de kubuswoningen, de Markthal, De Rotterdam, de Erasmusbrug, de Euromast en een schip |
| `adapters/nl.ts` + `registry/sources.json` | De Nederlandse feeds en hun bronrecords |

## Bakken en draaien

Met een eigen tegelmap en een eigen geschiedenis; daarna staat de stad in het stedenmenu (`npm run steden`):

```sh
EP_ONLINE_KEY_FILE=pad/naar/.env.local TILES_DIR=.geo/rotterdam-tegels CITY=rotterdam sh tools/bake.sh
```

Rotterdam The Hague Airport ligt in het kader: de vliegtuigen landen en stijgen op zijn baan 06/24.
