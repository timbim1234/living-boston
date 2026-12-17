# De Nederlandse basis

Wat elke Nederlandse stad deelt: de bake met de landelijke registers, de Nederlandse live feeds en de CityMaker-stijl. Een
stad (`cities/regio-amsterdam/`, `cities/zwolle/`) heeft zelf alleen haar `city.json`, `bake.json`, een
`bake.sh` van één regel, een `theme.css` die deze stijl importeert, een `locale.ts` die de Nederlandse woorden laadt,
`adapters/nl.ts` die de feeds hieronder aanzet en `registry/sources.json`. Deze map is geen stad: hij heeft geen `city.json`.

| Bestand | Wat het doet |
|---|---|
| `bake.sh` | Het recept: de wereldwijde bake (`tools/bake/world.sh`) met de landelijke registers waar die beter zijn |
| `bake/` | De scripts van dat recept; ze lezen het kader uit `cities/<stad>/city.json` |
| `adapters/` | De landelijke live feeds; ze filteren op het kader |
| `theme.css` + `theme/` | De CityMaker-stijl (zie hieronder): de tokens, de bovenbalk, panelen, knoppen en iconen |
| `locale.ts` | De interface in het Nederlands: alle teksten van de engine, met regels voor teksten met een getal erin |

## Een stad toevoegen

```sh
npm run new-city -- zwolle "Zwolle" 52.5125 6.0944 10      # middelpunt en halve breedte in km
```

Daarna: kopieer `bake.sh`, `theme.css`, `locale.ts`, `adapters/nl.ts` en `registry/sources.json` van een bestaande Nederlandse stad,
zet in `bake.json` het OSM-extract dat het kader dekt (heel Nederland als het over een provinciegrens gaat), en schrijf
`city.json` in het Nederlands: `"units": "metric"`, `"locale": "nl-NL"`, plekken, de namen van het water, teksten en bronvermelding. Bak met een
eigen tegelmap, zodat de tegels van een andere stad blijven staan:

```sh
EP_ONLINE_KEY_FILE=pad/naar/.env.local TILES_DIR=.geo/zwolle-tegels CITY=zwolle sh tools/bake.sh
TILES_DIR=.geo/zwolle-tegels DATA_DIR=data-zwolle CITY=zwolle npm run dev
```

Een stad met een kader van ongeveer 20 × 20 km kost een uur bakken en 2 tot 3 GB aan downloads in `.geo/<stad>/`; de
tegels zelf zijn 100 tot 200 MB. Verandert het kader, dan haalt de bake wat ervan afhangt (Overture, OSM-lagen, het
maaiveldraster, de BGT) vanzelf opnieuw op; de 3DBAG-pagina's en de bomen per vierkante kilometer worden hergebruikt.

## Draaien op Windows

De bake is voor Linux en macOS geschreven, maar draait in Git Bash met een gewone Python 3.12:

```sh
python -m venv .geo/venv-world
.geo/venv-world/Scripts/python.exe -m pip install -r tools/bake/requirements.txt
mkdir -p .geo/venv-world/bin
printf '#!/bin/sh\nexec "$(dirname "$0")/../Scripts/python.exe" "$@"\n' > .geo/venv-world/bin/python
```

Draai de tests vanuit `C:/...` met een hoofdletter: vanuit `c:/...` laadt vitest zichzelf twee keer en faalt elk testbestand.

## Gebouwen uit de 3DBAG

`bake/bag3d.py` haalt alle dakdelen (LoD1.3) in het kader op bij de WFS van de [3DBAG](https://3dbag.nl/) (TU Delft en 3DGI,
CC BY 4.0) en schrijft ze in de vorm van Overture, zodat de gewone bake ze leest:

- **Hoogte**: het 70e percentiel van het dak min het maaiveld, per dakdeel. Een huis met een lage aanbouw of een hal met
  een hoger kantoor houdt zo zijn trappen.
- **Dak**: een schuin dak krijgt zijn nok en een zadeldak; een plat dak blijft plat.
- **Kassen** (`b3_kas_warenhuis`, `b3_is_glas_dak`) krijgen een eigen uiterlijk: licht glas, nokken, en 's nachts bij de
  helft het oranje groeilicht.
- **Bouwjaar** (`oorspronkelijkbouwjaar`) gaat mee, zodat **Tijd → De stad in een jaar** de stad laat groeien.
- Overture-gebouwen die buiten elk 3DBAG-pand vallen, blijven staan.

De WFS-pagina's worden bewaard in `.geo/<stad>/3dbag/`. De omrekening van RD naar WGS84 staat in `bake/rd.py` (de
benaderingsformules, beter dan een meter), zodat er geen PROJ-installatie nodig is.

### Echte daken (LoD2.2)

Na de gewone bake vervangen twee scripts de blokken door de echte dakvormen uit de 3DBAG:

- `bake/fetch_lod22.py` vraagt bij de WFS welke 3DBAG-tegels in het kader vallen en haalt hun CityJSON op, gecontroleerd
  met de sha256 van de 3DBAG. Ze staan in `.geo/<stad>/3dbag-lod22/`.
- `bake/meshes.py` maakt van elk pand een mesh met zijn eigen dakvlakken en schrijft de gebouwtegels opnieuw, met
  bouwjaar en energielabel erbij. Het materiaal (baksteen, beton, glas, kas) volgt het OSM-gebouwtype en de hoogte;
  de kleuren blijven die van de stijl. Overture-gebouwen buiten elk 3DBAG-pand blijven als blok staan.

## De ondergrond uit de BGT

`bake/fetch_bgt.py` haalt de [BGT](https://www.kadaster.nl/zakelijk/registraties/basisregistraties/bgt) (CC BY 4.0) in
één extract voor het hele kader op bij de download-API van PDOK. Dat zijn wegdelen, bermen en verkeerseilanden,
begroeid en onbegroeid terrein, water en oevers. Zo'n extract bevat ook de oude versies van objecten; alleen de huidige,
bestaande vlakken op maaiveld blijven over. Bruggen en tunnels blijven bij de OSM-wegen. (De OGC-API van PDOK geeft
hetzelfde, maar met ongeveer 14 seconden per pagina van 1000 zou dat uren duren.)

`bake/bgt_layers.py` zet die vlakken in de OSM-lagen die de bake leest, met een materiaal per soort: asfalt, klinkers,
stoep, plein, fietspad, parkeervlak, erf, en de bestaande kleuren voor gras, park, bos, struiken, riet, akker, zand en
water. De bake (`tools/bake/bake.py`, naar Living Eindhoven) legt ze over de grond, de straat bovenop. Een straat die op
verharding ligt, krijgt geen geschatte breedte met stoep meer, alleen een smalle strook voor zijn markering, lantaarns en
verkeer. De kleuren zijn rustig en vlak (`web/src/engine/ground.ts`), zonder stenen of voegen: de plattegrond wordt
scherper, niet realistischer.

Sportvelden liggen boven op de BGT, die een kunstgrasveld vaak als verharding heeft (grijs). Hun kleur volgt `sport=` uit
OSM: voetbal en rugby groen gras, hockey blauwgroen, tennis en padel gravelrood, basketbal blauwgrijs, paardrijden en
beachvolleybal zand. De shader tekent de lijnen in het eigen assenstelsel van het veld (de kleinste omsluitende rechthoek):
een voetbalveld met middencirkel, strafschopgebied en doelgebied, een hockeyveld met 23-meterlijnen en cirkels, tennisbanen
naast elkaar met net, een basketbalveld met bucket en driepuntslijn. Een klein veld krijgt kleinere vakken.

Alleen de grond opnieuw bakken, zonder de gebouwen en bomen te raken: `python tools/bake/bake.py <G> <tegels> ground`
en daarna `codec.py`.

## Bomen uit de AHN

`bake/bomen.py` zet elke boom op de kaart zoals het [AHN](https://www.ahn.nl/) (CC0, via de WCS van PDOK) hem heeft
gemeten, in plaats van de paar OSM-bomen en de willekeurige vulling van parken en bossen. Per vierkante kilometer:

1. het oppervlak (`dsm_05m`) en het maaiveld (`dtm_05m`), allebei gelezen op 1 m; het verschil is de hoogte van wat er
   staat;
2. weg met wat geen boom is: elk gebouw (plus een meter), alles onder 2,5 m en alles wat glad is. Een kroon verstrooit
   de laser, een dak, brugdek of woonboot niet;
3. een boom is een top in dat bladerdak, gezocht in een venster dat met de hoogte meegroeit; zijn kroon is het
   bladerdak dat het dichtst bij die top ligt, met de straal van een cirkel met dezelfde oppervlakte, en minstens een
   kwart van de hoogte (het AHN wordt in de winter gevlogen, als een kale kroon smaller meet dan hij in blad is).

Hetzelfde idee als stap A3 van de [Utrecht-pijplijn](https://robau.github.io/utrecht-open-data/), maar op de rasters in
plaats van de puntenwolk. De bomen blijven abstracte bollen en kegels in de gewone boomkleuren; alleen hun plek, hoogte
en kroonbreedte zijn gemeten. Een smalle, hoge kroon wordt een conifeer. Alleen de gevonden bomen worden bewaard
(`.geo/<stad>/ahn-bomen/`), niet de rasters. De straatlantaarns in de boomtegels blijven staan.

## Lantaarnpalen en gevelborden

Elke lamp in de boomtegels (`t/`) krijgt dichtbij een ronde mast met een paaltop-armatuur (zo maakt de richting niet uit); het glas
gaat 's avonds aan. De masten komen uit de BGT (`bake/lampen.py`: elke `paal` met plus-type `lichtmast`), waar de gemeente ze
daar bijhoudt: Rotterdam, Zwolle, Almere en de Amsterdamse regio wel (zo'n 700 per km² in het centrum), de gemeente Amersfoort
niet. Daar komen de lichtmasten van Rijkswaterstaat langs de rijkswegen bij (KernGIS, CC0) en de `highway=street_lamp` uit
OSM; een mast die in twee bronnen staat (binnen 4 m) telt één keer. De gemeente Amersfoort publiceerde ooit een eigen
lijst (Openbare Verlichting, dataplatform.nl), maar die was bij het bouwen niet bereikbaar. In Amsterdam zelf gaan de masten
uit Openbare verlichting (`maps_amsterdam.py lamps`) voor. Waar geen bron masten heeft (een vak van 250 m met minder dan 4)
blijven de geschatte lampen langs verlichte straten staan. Een mast op een brug, oprit of dijk staat erop.

Een logo of naam op een gevel hang je op met de knop **Gevelborden** rechts in de kaart (op deze computer, met `npm run steden`;
online alleen met `?bewerk` in het adres). Klik op een gevel en het bord hangt daar, met de richting van de muur en op de hoogte
waar je klikte; klik nog eens om het te verplaatsen. In het paneel kies je het plaatje (of voeg je er een toe: svg, png, jpg of
webp, tot 5 MB, het komt in `static/gevels/`), de breedte, de hoogte, de richting en of het 's avonds oplicht. **Opslaan** schrijft
de lijst in `city.json` (alleen die lijst; de rest van het bestand blijft zoals het was) en de kaart laadt opnieuw. Online kopieert
de knop de lijst, om zelf in `city.json` te plakken. Opslaan en toevoegen kan alleen vanaf de computer waar Vite draait.

Wat het opslaat staat onder `signs`: `{ "image": "/gevels/logo.svg", "lat": …, "lon": …, "facing": 185, "width": 12, "up": 8.5,
"glow": true }`, met `facing` de kompasrichting waar de gevel naar kijkt en `up` de hoogte van het midden boven het maaiveld.
Regio Amsterdam heeft het CityMaker-logo op de hoek van KNSM-laan 75.

## Bruggen

De 3DBAG heeft alleen gebouwen, dus zonder meer is de Erasmusbrug een weg een paar meter boven de Maas. `bake/bruggen.py` haalt
de brugdelen uit de BGT (`overbruggingsdeel`: dekken met hun relatieve hoogteligging, en pijlers) en meet elk dek in het
hoogtemodel van de AHN (0,5 m), met de auto's, lantaarns en tuien eraf gefilterd. `tools/bake/bake.py` legt de wegen, sporen
en lantaarns die over een brug gaan op dat dek; de pijlers komen als constructie in de gebouwtegels. Op de grote, rechte
bruggen leest het ook wat er boven het dek uitsteekt: een smalle piek is een pyloon (op één of twee poten, scheef als de AHN
dat laat zien) en die krijgt tuien zo ver als de AHN ze zag, een lange lage verhoging is een boog of vakwerk met hangers.
Dat zijn balken, geen gemeten vormen: het hoogtemodel ziet de bovenkant van een pyloon, niet zijn zijkanten. Rotterdam:
de Erasmusbrug, de Willemsbrug en de Van Brienenoordbrug; ruim 1100 dekken en 2800 pijlers in een paar minuten. Hefbruggen
(De Hef, de Botlekbrug) krijgen alleen hun dek en pijlers: hun torens lijken in de AHN te veel op de rest. Een brug met een
station erop (binnen 40 m) krijgt geen bovenbouw, want de perronkap ziet eruit als een boog (Sloterdijk, Bijlmer ArenA), en een
boog blijft alleen boven water staan. Zwolle, Amersfoort, Almere en de Amsterdamse regio hebben zo alleen dekken en pijlers.

Wat op een dek of boven 45 m als "boom" uit de AHN komt (een pyloon, een kraan, een mast) haalt `bomen.py` weg.

## Maaiveld en opritten

Het wereldwijde grondmodel (Terrarium) zit in Nederland meters naast de werkelijkheid: in Rotterdam gemiddeld 2,7 m te hoog, met
blokken en bomen erin. Een brug op de gemeten hoogte van de AHN sloot daardoor niet aan op de weg ernaast. `bake/grond.py` haalt
het maaiveld van de AHN (`dtm_05m`, herschaald naar 2,5 m in het kader van de stad, een minuut of twee) naar
`.geo/<stad>/ras/grond.npy`, en `tools/bake/bake.py` legt de grond daarop in plaats van op Terrarium (de mediaan per vak van
10 m; een gat onder een groot gebouw neemt de dichtstbijzijnde grond). Alles daarna (gebouwen, bomen, lantaarns, water) staat
op die grond. Polders blijven op de ondergrens van de engine (1,15 m), zoals eerder.

Het grondraster van de engine is grof (vakken van 31 m), dus een dijk of talud van 20 m breed past er niet in. Een weg of spoor
die aan het eind van een brug verder gaat, ligt daarom op de gemeten grond zolang die hoger is dan het raster (en de weg daarna
ook, tot 600 m van de brug), getekend als constructie met de zijkanten tot op de grond. Lantaarns aan de rand van zo'n oprit
staan erop. Alleen vanaf een brugeinde: een kade naast een brug blijft op de grond, bij de bestrating eromheen.

Dijken en taluds gaan net zo. Een weg of spoor die over minstens 60% van zijn lengte 0,8 m of meer boven het grondraster ligt,
komt op de gemeten grond, met de zijstraten die ervan af lopen. Daarvoor telt het reliëf van de AHN ten opzichte van de
polder ernaast (`rel()` in de bake: de AHN plus wat de polder naar de ondergrens van 1,15 m tilt, uitgesmeerd over zo'n
80 m), zodat ook een dijk in een diepe polder (Almere, Amsterdam) boven zijn polder uitsteekt. Een dijkstraat met huizen
langs (twee of meer per 100 m binnen 15 m) blijft op de grond, bij zijn huizen.

Een korte tunnel (een fietstunnel of een straat onder een weg, spoor of dijk door: hooguit 250 m tunnel achter elkaar, niet
onder water) ligt in een uitgegraven sleuf. Die ligt diep genoeg onder elke weg die erover gaat (4,3 m vrije hoogte voor het
verkeer, 2,6 m voor fietsers en voetgangers, plus 0,7 m dek) en loopt met 1 op 16 naar de wegen buiten de tunnel op. De grond
erboven is open, op een dak na waar een weg kruist. Langere tunnels (de Maastunnel, de IJtunnel) blijven, zoals eerder, weg.

## Kaartlagen

De knop **Kleur de kaart op** (sneltoets `K`) kleurt de buurten of de gebouwen naar een cijfer, in de stijl van de
Kaartenbak-ontwerpen. De opzet (een textuur over grond en gebouwen, `uZoneTex` in `env.ts`) en de CBS- en RIVM-scripts
komen uit [Living Eindhoven](https://github.com/jdungen/living-eindhoven) (MIT). Ze schrijven in `cities/<stad>/static/stats/`.

| Script | Bron | Wat het maakt |
|---|---|---|
| `bake/cbs.py` | CBS Kerncijfers wijken en buurten, 2016 tot nu (CC BY 4.0), grenzen van PDOK | `static/stats/buurten.json` + `buurten.png` (een raster van 20 m met de buurt per cel) |
| `bake/gezondheid.py` | RIVM Gezondheidsmonitor (CC BY 4.0) | gezondheidscijfers in hetzelfde bestand |
| `bake/energielabels.py` | EP-Online (RVO), het totaalbestand (gedeeld in `.geo/ep-online/`); sleutel in `EP_ONLINE_API_KEY` of `EP_ONLINE_KEY_FILE` | het label per pand, in de tegels (**Energielabel per gebouw**) |
| `bake/labels_buurt.py` | idem | per buurt: woningen met label, aandeel A of beter, aandeel E/F/G |
| `bake/rudifun.py` | PBL: RUDIFUN 2026 en de Gebiedstegels, per buurt (het bestand in de Citylabs-repo, `data/gebiedstegels-pbl/`, of `RUDIFUN_CSV`) | Karakter: wijktype, stedelijkheid, mediaan bouwjaar. Ruimte: FSI, GSI, OSR, bouwlagen, MXI, woningen per hectare |
| `bake/kea.py` | Klimaateffectatlas (WMS van de landelijke atlas) | `static/stats/kea/*.png`: hitte-eiland, gevoelstemperatuur, afstand tot koelte, overstromingskans, bodemdaling |
| `bake/plekken.py` | OpenStreetMap (het regio-extract) | `static/stats/plekken.json`: zalen, kunst in de openbare ruimte en markten voor de lagen onder Stadsleven, en de trein-, metro- en sneltramstations |
| `bake/grond.py` | AHN (PDOK WCS, `dtm_05m`, CC0) | Het gemeten maaiveld op 2,5 m (`ras/grond.npy`): de grond van de bake en de hoogte van de opritten naar bruggen |
| `bake/lampen.py` | BGT (PDOK, CC BY 4.0): `paal`, plus-type `lichtmast`; Rijkswaterstaat KernGIS `openbare_verlichting_punten` (CC0); OSM `highway=street_lamp` | De echte lantaarnpalen in de boomtegels, in plaats van de geschatte, overal waar een bron ze heeft |
| `bake/maps_amsterdam.py` | Gemeente Amsterdam, Maps Data (alleen als Amsterdam in het kader ligt) | `lamps`: de echte lantaarnpalen in de boomtegels; `future`: de geplande en rijzende hoogbouw als gebouwen van straks; `layer`: functiemix, route naar aardgasvrij en woningbouwplannen per buurt, en `static/stats/amsterdam.json` voor de adapter |

Een aandeel energielabels is een aandeel van de woningen **met** een label: niet elke woning heeft er een.

## Live feeds

| Adapter | Bron | Op de kaart |
|---|---|---|
| `adapters/transit/ovapi.ts` | OVapi (GTFS-realtime voor heel Nederland) | bussen, trams en metro's in het kader (treinen staan niet bij OVapi); als `ovapi-storingen` ook de meldingen van de vervoerders, op de eerste halte in het kader |
| `adapters/transit/ns.ts` | NS Virtual Train API (apiportal.ns.nl, gratis sleutel voor het product Ns-App) | de treinen van NS en Arriva in het kader, elke 30 seconden, over het spoor van de stad (`bake.py` schrijft het spoor naar `spoor.json`, `shapes.py` maakt er de route `NS` van); zonder `NS_API_KEY` in `.env` staat de feed stil. Lees de voorwaarden van NS voordat het online gaat |
| `adapters/env/luchtmeetnet.ts` | Luchtmeetnet (RIVM, GGD, provincies) | de meetstations in het kader (die zoekt de feed zelf op), met de luchtkwaliteitsindex |
| `adapters/roads/laden-parkeren.ts` | NDW DOT-NL en het Nationaal Parkeerregister (RDW) | openbare laadpunten (één per 250 m plus alle snelladers) en parkeergarages met vrije plaatsen; een garage zonder punt wordt herkend aan de gemeenten uit `static/stats/buurten.json` |
| `adapters/transit/deelmobiliteit.ts` | Dashboard Deelmobiliteit (CROW) | deelfietsen en deelscooters, geteld per vak van 250 m |
| `adapters/roads/ndw-situaties.ts` | NDW open data (DATEX II) | `ndw-verkeer`: ongevallen, pech, files en afsluitingen van nu; `ndw-brugopeningen`: bruggen die de komende twee uur opengaan; `ndw-werkzaamheden`: wegwerkzaamheden en evenementen (markt, sport, festival) uit de landelijke planning, met de lijn van de weg |
| `adapters/env/meteoalarm.ts` | KNMI en Rijkswaterstaat via MeteoAlarm; de provincie via PDOK | weerwaarschuwingen code geel, oranje en rood voor de provincie (en het IJsselmeergebied) |

Landelijke bestanden (NDW, OVapi) worden gedeeld door de steden op één machine (`adapters/_gedeeld.ts`, een map in de
tijdelijke map van het systeem): met het stedenmenu haalt de eerste stad een bestand op en lezen de andere het van schijf.
Zonder dat stuurden NDW en OVapi een 429 terug op vier processen die hetzelfde vroegen. De stations (trein, metro, sneltram)
komen uit OpenStreetMap via `bake/plekken.py`.

Lagen die nog leeg blijven, en waarom: **Treinen** (NS geeft posities alleen met een sleutel van de NS API),
**Openbare webcams** (geen open bron), **Grondwaterputten** en **Boeien, getij en stroming** (BRO en Rijkswaterstaat
Waterinfo: nog te koppelen), **Gemeten snelheden** en **Fiets- en verkeerstellers** (NDW-reistijden en -intensiteiten: nog te
koppelen), **Ongevallen in het verleden** (BRON van Rijkswaterstaat, jaarlijks: nog te bakken), **Concerten** en **Musea**
(Ticketmaster vraagt een sleutel), **Openbare vergaderingen** (Open Raadsinformatie: nog te koppelen), **Storingen en
waterleidingen** en **Gepubliceerde veiligheidsmeldingen** (geen open live bron).

De laatste drie komen uit Living Eindhoven en zijn hier op het kader en in het Nederlands gezet.

Living Eindhoven (github.com/jdungen/living-eindhoven) valt onder de MIT-licentie, Copyright (c) 2026 Living Boston
contributors. Dat geldt voor de overgenomen delen: `bake/cbs.py`, `bake/gezondheid.py`, `bake/fetch_lod22.py`,
`bake/meshes.py`, `bake/bgt_layers.py`, het leggen van de BGT-vlakken in `tools/bake/bake.py`, de tegellezer in
`tools/bake/codec.py`, de opzet van de kaartlaag (`web/src/ui/stats.ts`, `zone()` in `web/src/engine/env.ts`) en de drie
adapters hierboven.

## Voor het online gaat

- **OVapi** vraagt een `USER_AGENT` met naam en contactadres in `.env`.
- **Rechten op de PBL-cijfers.** Het buurtbestand van de Gebiedstegels is aan CityMaker aangeleverd; ga na of het in een
  openbare app mag.
- **EP-Online**: ga na of de sleutel voor dit gebruik bedoeld is.

## Nog te doen

- **Gebouwkaarten.** De BAG (gebruik, oppervlakte, adressen) en de energielabels passen op de laag met gebouwrecords.
- **Nederlandse feeds.** Waterstand en wind van Rijkswaterstaat; de vertrektijden van NS per station (dezelfde sleutel als de treinen).
- **Lagen zonder bron.** De lagenlade toont nog lagen die alleen in Boston een bron hebben (metro, berichten aan de
  scheepvaart, 311-meldingen). Ze staan uit of zijn leeg; verbergen per stad vraagt een haakje in de engine.
- **OV-lijnen op de kaart.** De dienstregeling van heel Nederland is te groot om zomaar te bakken; een uitsnede per stad
  zou de bussen op hun routes laten rijden.
- **De verre grond** (tegels van 4 km) gebruikt de BGT nog niet.

## De stijl en de taal

De stijl volgt het Figma-bestand van CityMaker (00 Brand: Foundations, Iconen, Components, Modules) zoals de
Citylabs-app het uitvoert (`src/styles/tokens.css`, `buttons.css`, `panels.css` en de Kaartenbak-header):

- **Bovenbalk** als de Kaartenbak-header: wit, logo links met de credit eronder, in het midden de titel als
  lavender-20-pil met het label "beta" en daaronder klok, datum en weer in body-light, rechts de kaartknoppen.
- **Kaartvlak** onder de balk met een rand van clay-20 en radius-md (24), zoals het kaartvlak van de Kaartenbak.
  Op een telefoon vult de kaart het scherm en staan de knoppen onder het logo.
- **Kaartknoppen** als map.button: rond, 36 px, hover lavender-20, aan lavender-40. De iconen in `theme/icons` komen uit
  de iconensets van de app (`public/assets/icons`: utility, toolbar, GIS, categorieën); er is geen CityMaker-icoon voor
  de tijd van de dag, daar blijft de maan van de engine.
- **Panelen** wit, radius-md, padding 24, shadow-panel; koppen in heading (20/24), lijsten in body (12/18). Knoppen
  als cm-btn: donker (clay-100) voor de hoofdactie, licht klein met een clay-20-rand voor de rest. Keuzepillen
  lavender-20, gekozen lavender-40; schakelaars lavender-100; focus sky-100.

De taal komt uit `locale.ts`, via een haakje in de engine (`web/src/ui/i18n.ts`, `virtual:city-locale`): de engine
schrijft Engels, en wat op de pagina komt wordt vervangen. Een tekst die nog Engels is, voeg je daar toe; een tekst met
een getal of naam erin krijgt een regel. `"locale": "nl-NL"` in `city.json` zet datums en getallen in het Nederlands.

## Amsterdam: Maps Data

De gemeente Amsterdam zet ruim 160 kaartlagen open op [maps.amsterdam.nl/open_geodata](https://maps.amsterdam.nl/open_geodata/),
als GeoJSON in WGS84. De [gebruiksvoorwaarden](https://maps.amsterdam.nl/open_geodata/terms.php) staan elk wettig gebruik toe,
ook commercieel; bronvermelding is welkom maar niet verplicht, en je mag niet de indruk wekken dat de gemeente het resultaat
onderschrijft (de tekst "Niet verbonden aan of goedgekeurd door" in `city.json` dekt dat). `bake/maps_amsterdam.py` neemt eruit
wat in de engine past, en doet niets voor een kader zonder Amsterdam:

| Stap | Lagen | Wat het wordt |
|---|---|---|
| `lamps` | Openbare verlichting (131.000 lichtpunten) | De lantaarns in de boomtegels, in plaats van de geschatte langs verlichte straten, overal waar het register lichtpunten heeft (vakken van 250 m). Ten hoogste 1.200 per tegel, gelijkmatig uitgedund |
| `future` | Hoogbouw (vlakken) | De torens die gepland of in aanbouw zijn, op hun echte voetafdruk en hoogte, voor de engine's "stad van straks" (lagenlade). Een toren die al in de 3DBAG staat valt weg |
| `layer` | Functiemix buurten, Aardgasvrij, Woningbouwplannen | Per buurt: functiemix (Ruimte), route naar aardgasvrij (Duurzaamheid), woningen in de plannen en het aandeel sociale huur (Wonen) |
| `layer` | Woningbouwplannen, Uitvoeringsprogramma Stadsregie, Markten, Kunst en cultuur, Maatschappelijke voorzieningen, Wandkunst | `static/stats/amsterdam.json`, gelezen door `adapters/civic/maps-amsterdam.ts`: plannen onder Bouwplannen, lopende werken onder Werk aan de weg, de markten van vandaag met hun tijden, zalen en kunst |

De downloads staan in `.geo/<stad>/maps-amsterdam` en worden na een week opnieuw gehaald. Aardgasvrij gebruikt oudere
buurtcodes dan het CBS; daar krijgt elke CBS-buurt de route van het vlak waarin zijn midden ligt.

