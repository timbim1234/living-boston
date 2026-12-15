# Living Amersfoort

Amersfoort op de engine van [Living Boston](https://github.com/RealMithrandir/living-boston), in de huisstijl van CityMaker.
Een experiment van CityMaker Citylabs, naar het voorbeeld van Zwolle (`cities/zwolle/`). Alles wat de Nederlandse steden
delen (de bake met 3DBAG, BGT, AHN en de kaartlagen, de live feeds, de stijl) staat in [`cities/_nl/`](../_nl/README.md).

| Bestand | Wat het doet |
|---|---|
| `city.json` | De plek: kader van 20 × 20 km: Amersfoort met Leusden, van Hoogland en Vathorst tot Kamp Amersfoort, met de Eem; plekken en teksten |
| `bake.json` | Het OpenStreetMap-extract van heel Nederland |
| `bake.sh` | Eén regel: het Nederlandse recept in `cities/_nl/bake.sh` |
| `theme.css` | Importeert de CityMaker-stijl uit `cities/_nl/` |
| `boot.svg` | De lijntekening op het laadscherm: de Muurhuizen, de Koppelpoort, de Onze Lieve Vrouwetoren, trapgevels en de Eem |
| `adapters/nl.ts` + `registry/sources.json` | De Nederlandse feeds en hun bronrecords |

## Bakken en draaien

Met een eigen tegelmap en een eigen geschiedenis; daarna staat de stad in het stedenmenu (`npm run steden`):

```sh
EP_ONLINE_KEY_FILE=pad/naar/.env.local TILES_DIR=.geo/amersfoort-tegels CITY=amersfoort sh tools/bake.sh
```
