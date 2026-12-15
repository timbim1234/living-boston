/**
 * De interface in het Nederlands, voor elke stad in cities/_nl. Een stad laadt dit met cities/<id>/locale.ts
 * (`export { default } from '../_nl/locale.ts'`) en zet "locale": "nl-NL" in city.json voor datums en getallen.
 * `words` vervangt hele teksten, `rules` teksten met een getal of naam erin (zie web/src/ui/i18n.ts).
 * Een tekst die hier ontbreekt blijft Engels; voeg hem dan hier toe.
 */
import type { Locale } from '../../web/src/ui/i18n.ts';

const COMP: Record<string, string> = { north: 'noorden', northeast: 'noordoosten', east: 'oosten', southeast: 'zuidoosten', south: 'zuiden', southwest: 'zuidwesten', west: 'westen', northwest: 'noordwesten' };
const WX: Record<string, string> = { Clear: 'Helder', Cloudy: 'Bewolkt', Fog: 'Mist', Rain: 'Regen', Snow: 'Sneeuw', Sleet: 'Natte sneeuw', Thunderstorm: 'Onweer' };
const wx = (s: string) => s.split(' · ').map((p) => {
  const w = p.match(/^(\w+) wind (.+)$/); if (w && COMP[w[1]]) return `wind uit het ${COMP[w[1]]}, ${w[2]}`;
  const t = p.match(/^tide (\w+)$/); if (t) return t[1] === 'rising' ? 'opkomend tij' : t[1] === 'falling' ? 'afgaand tij' : 'tij ' + t[1];
  return WX[p] ?? p;
}).join(' · ');

const words: Record<string, string> = {
  ...WX,
  // de bovenbalk en de knoppen
  'Tools': 'Gereedschap', 'Search  /': 'Zoeken  /', 'Layers  L': 'Lagen  L', 'Places & saved views  P': 'Plekken en bewaarde standpunten  P',
  'Time of day & playback  T': 'Tijd van de dag en terugkijken  T', 'Ambient mode  M': 'Sfeermodus  M', 'Settings': 'Instellingen', 'About  ?': 'Over deze kaart  ?',
  'Details': 'Details', 'Data sources': 'Databronnen', 'City activity': 'Wat er gebeurt', 'Close': 'Sluiten', 'Reconnecting…': 'Opnieuw verbinden…',
  'Underground view': 'Ondergronds beeld', 'Surface view': 'Bovengronds beeld', 'Nothing notable right now.': 'Op dit moment niets bijzonders.', 'No longer reporting.': 'Meldt zich niet meer.',
  'new': 'nieuw',
  // zekerheid
  'Observed': 'Waargenomen', 'Estimated': 'Geschat', 'Scheduled, not confirmed': 'Gepland, niet bevestigd', 'Historical record': 'Historisch gegeven', 'Simulated': 'Gesimuleerd',
  'Coincidence in the data': 'Toeval in de data', 'Inferred': 'Afgeleid', 'Observed fact': 'Waargenomen feit',
  'Correlation: these happened together. One may not have caused the other': 'Samenhang: dit gebeurde tegelijk. Het een hoeft het ander niet te hebben veroorzaakt',
  'Inferred explanation: a plausible guess, not a reported fact': 'Afgeleide verklaring: een aannemelijke gok, geen gemeld feit', 'Based on': 'Gebaseerd op',
  'Scheduled': 'Gepland', 'Historical': 'Historisch', 'reported by a vehicle, sensor or agency': 'gemeld door een voertuig, sensor of instantie',
  'worked out from observations': 'berekend uit waarnemingen', 'published, not confirmed': 'gepubliceerd, niet bevestigd', 'a record of something over': 'een verslag van iets dat voorbij is',
  'street cars, lit windows, some street lamps': 'auto’s op straat, verlichte ramen, sommige lantaarns',
  // voertuigen
  'Next stop': 'Volgende halte', 'Stopped at': 'Staat stil bij', 'Arriving at': 'Komt aan bij', 'many seats': 'veel zitplaatsen', 'few seats': 'weinig zitplaatsen',
  'standing room': 'alleen staanplaatsen', 'not boarding': 'geen instap', 'Helicopter': 'Helikopter', 'Aircraft': 'Vliegtuig', 'Route': 'Route', 'Altitude': 'Hoogte',
  'On the ground': 'Aan de grond', 'Speed': 'Snelheid', 'Heading': 'Koers', 'Callsign': 'Roepnaam', 'Vessel': 'Schip', 'Status': 'Status', 'Destination': 'Bestemming',
  'Length': 'Lengte', 'Subway': 'Metro', 'Trolley': 'Tram', 'Commuter rail': 'Trein', 'Bus': 'Bus', 'Ferry': 'Veerpont', 'Shuttle': 'Pendelbus', 'Toward': 'Richting',
  'Stop': 'Halte', 'Crowding': 'Drukte', 'Car': 'Rijtuig', 'Train': 'Trein', 'Position': 'Positie', 'Underground': 'Ondergronds', 'Bike share': 'Deelfietsen', 'Bikes': 'Fietsen',
  'Open docks': 'Vrije plekken', 'Station': 'Station', 'Accessible': 'Toegankelijk', 'Yes': 'Ja', 'Venue': 'Locatie', 'Stop following': 'Niet meer volgen', 'Follow': 'Volgen',
  'Follow from just behind, turning as it turns': 'Volg van vlak erachter en draai mee', 'Riding': 'Je rijdt mee', 'Ride along': 'Rij mee', 'More': 'Meer', 'Go there': 'Ga erheen',
  'Altitude is compressed in the scene above 250 m.': 'Boven 250 m is de hoogte in het beeld samengedrukt.', 'Routes are community schedules and can be wrong.': 'Routes komen uit door gebruikers bijgehouden dienstregelingen en kunnen fout zijn.',
  'Departures': 'Vertrektijden', 'Timetable only': 'Alleen dienstregeling', 'Predicted': 'Verwacht', 'No departures predicted.': 'Geen vertrekken verwacht.', 'On here': 'Hier aan boord', 'Nearby': 'In de buurt',
  // meldingen en plekken
  'When': 'Wanneer', 'Where': 'Waar', 'Location': 'Locatie', 'Approximate by design': 'Bewust bij benadering', 'Source': 'Bron',
  'A published record of the past, delayed and generalized. It is not an active emergency.': 'Een gepubliceerd verslag van het verleden, vertraagd en vergroofd. Het is geen lopende noodsituatie.',
  'More about this place': 'Meer over deze plek',
  // gebouwen
  'Building': 'Gebouw', 'Height': 'Hoogte', 'Ground': 'Maaiveld', 'Address': 'Adres', 'Built': 'Bouwjaar', 'Use': 'Gebruik', 'Type': 'Soort', 'Floors': 'Verdiepingen',
  'Floor area': 'Vloeroppervlak', 'Rooms': 'Kamers', 'Walls': 'Gevels', 'Heating': 'Verwarming', 'Ownership': 'Eigendom', 'Owner': 'Eigenaar', 'History': 'Geschiedenis', 'Landmark': 'Monument',
  'Inventory': 'Inventaris', 'Inventory record': 'Inventarisgegeven', 'Listed': 'Beschermd', 'Energy and plans': 'Energie en plannen', 'Plans': 'Plannen', 'Energy': 'Energie',
  'Project': 'Project', 'Planned': 'Gepland', 'From Wikipedia': 'Van Wikipedia', 'On Wikimedia Commons': 'Op Wikimedia Commons', 'Picture': 'Foto',
  'Footprint: OpenStreetMap and Overture. Height: recorded where known, otherwise estimated from the kind of building': 'Omtrek en hoogte: 3DBAG, anders OpenStreetMap en Overture; waar niets bekend is geschat uit het soort gebouw',
  // lagen
  'Layers': 'Lagen', 'Clear': 'Alles uit', 'All': 'Alles aan', 'View': 'Weergave', 'Names': 'Namen', 'Trails': 'Sporen', 'Plain model': 'Kaal model',
  'Moving': 'In beweging', 'Harbor & sky': 'Water en lucht', 'Streets': 'Straten', 'City life': 'Stadsleven', 'Nature': 'Natuur', 'Under the city': 'Onder de stad', 'World': 'Wereld',
  'Subway & trolleys': 'Metro en tram', 'Commuter rail & Amtrak': 'Treinen', 'Buses & shuttles': 'Bussen', 'Ferries & vessels': 'Ponten en schepen', 'Ambient traffic': 'Verkeer op straat',
  'Stations': 'Stations', 'Transit alerts': 'Storingen ov', 'Groundwater wells': 'Grondwaterputten', 'Buoys, tides & currents': 'Boeien, getij en stroming', 'Notices to mariners': 'Berichten aan de scheepvaart',
  'Sky & satellites': 'Lucht en satellieten', 'Weather alerts': 'Weerwaarschuwingen', 'Clouds': 'Wolken', 'Precipitation radar': 'Neerslagradar', 'Public webcams': 'Openbare webcams',
  'Closures & incidents': 'Afsluitingen en incidenten', 'Observed road speeds': 'Gemeten snelheden', 'Street work & construction': 'Werk aan de weg', 'Bike share docks': 'Deelfietsen en -scooters',
  'EV charging & parking': 'Laden en parkeren', 'Past crashes': 'Ongevallen in het verleden', 'Bike & traffic counters': 'Fiets- en verkeerstellers', 'Games & matches': 'Wedstrijden',
  'Concerts, theater & film': 'Concerten, theater en film', 'Museums, talks & campus': 'Musea, lezingen en hogescholen', 'Neighborhood events & markets': 'Buurtactiviteiten en markten', 'Venues': 'Zalen',
  'Public art': 'Kunst in de openbare ruimte', '311 requests': 'Meldingen openbare ruimte', 'Development & permits': 'Bouwplannen en vergunningen', 'Public meetings': 'Openbare vergaderingen',
  'Outages & water mains': 'Storingen en waterleidingen', 'Published safety reports': 'Gepubliceerde veiligheidsmeldingen', 'Wildlife sightings': 'Waarnemingen van dieren',
  'Weather & environment sensors': 'Weer- en milieusensoren', 'Internet & radio': 'Internet en radio', 'simulated': 'gesimuleerd', 'historical': 'historisch',
  // zoeken
  'A place, route, flight, vessel or event': 'Een plek, route, vlucht, schip of gebeurtenis', 'Search': 'Zoeken', 'Try a street, a place, a flight or a route.': 'Probeer een straat, een plek, een vlucht of een route.',
  'Street': 'Straat', 'Neighborhood': 'Buurt', 'No match.': 'Niets gevonden.',
  // rondleidingen en plekken
  'Tours': 'Rondleidingen', 'Tour': 'Rondleiding', 'Back': 'Terug', 'No narration for this stop': 'Geen verhaal bij deze stop', 'Next': 'Volgende', 'Move on when the narration ends': 'Ga verder als het verhaal klaar is',
  'Auto': 'Automatisch', 'End': 'Stoppen', 'That was the last stop.': 'Dat was de laatste stop.', 'Views': 'Standpunten', 'Saved': 'Bewaard', 'Save this view': 'Bewaar dit standpunt',
  'None yet.': 'Nog geen.', 'Neighborhoods': 'Buurten',
  // tijd
  'Today': 'Vandaag', 'To come': 'Straks', 'Year': 'Jaar', 'The city in a year': 'De stad in een bepaald jaar',
  'The city to come': 'De stad van straks', 'Show buildings that are approved or rising': 'Toon gebouwen die gepland of in aanbouw zijn', 'Back to today': 'Terug naar vandaag',
  'A map of an earlier year': 'Een kaart van een eerder jaar', 'The ground in the past': 'De grond in het verleden', 'No earlier maps cover the place in view.': 'Er zijn geen oudere kaarten van deze plek.',
  'Light': 'Licht', 'Real time': 'Nu', 'Time of day for lighting': 'Tijd van de dag voor het licht', 'Preview: lighting only. Vehicles and events stay live.': 'Voorbeeld: alleen het licht. Voertuigen en gebeurtenissen blijven live.',
  'Season & weather preview': 'Seizoen en weer als voorbeeld', 'Actual': 'Echt', 'Spring': 'Lente', 'Summer': 'Zomer', 'Autumn': 'Herfst', 'Snow': 'Sneeuw', 'Rain': 'Regen', 'Fog': 'Mist',
  'Playback': 'Terugkijken', 'History is recording; check back in a few minutes.': 'De geschiedenis wordt nu opgenomen; kijk over een paar minuten nog eens.', 'Live': 'Live',
  '30 min ago': '30 min geleden', '2 h ago': '2 uur geleden', '12 h ago': '12 uur geleden', 'Start': 'Begin', 'Back to now': 'Terug naar nu', 'Playback position': 'Positie in de opname', 'Play or pause': 'Afspelen of pauzeren',
  // bronnen
  'The source registry could not be loaded.': 'Het bronnenregister kon niet worden geladen.', 'needs key': 'sleutel nodig', 'Provider': 'Leverancier', 'Class': 'Soort', 'Newest data': 'Nieuwste gegevens',
  'Response': 'Reactietijd', 'Reliability': 'Betrouwbaarheid', 'Updates': 'Verversing', 'Access': 'Toegang', 'Limits': 'Grenzen', 'License': 'Licentie', 'Tested': 'Getest', 'Caveats': 'Kanttekeningen',
  'To activate': 'Om aan te zetten', 'Documentation': 'Documentatie', 'Filter sources': 'Bronnen filteren', 'Sources': 'Bronnen', 'All sources and their status': 'Alle bronnen en hun stand',
  // instellingen
  'Rendering': 'Beeldkwaliteit', 'Lightest': 'Lichtste', 'High': 'Hoog', 'Medium': 'Middel', 'Low': 'Laag', 'Miniature focus': 'Miniatuurscherpte', 'Notifications': 'Meldingen', 'Notification': 'Melding', 'Graphics in use': 'Grafische kaart',
  'Notifications cover severe weather, emergency alerts and major disruptions while this tab is open.': 'Meldingen gaan over zwaar weer, noodwaarschuwingen en grote storingen, zolang dit tabblad open is.',
  'Controls': 'Bediening', 'Drag': 'Slepen', 'Pan': 'Verschuiven', 'Right-drag': 'Rechts slepen', 'Rotate and tilt': 'Draaien en kantelen', 'Scroll, pinch': 'Scrollen, knijpen', 'Zoom': 'Zoomen',
  'Move': 'Bewegen', 'Turn, tilt': 'Draaien, kantelen', 'Face north': 'Naar het noorden', 'Ambient mode': 'Sfeermodus', 'Hide interface': 'Interface verbergen', 'Display options': 'Weergaveopties',
  // over
  'About': 'Over deze kaart', 'How it knows': 'Hoe hij het weet', 'More to find': 'Meer te ontdekken', 'Getting around': 'Rondkijken',
  'Drag to move, pinch to zoom, twist to turn, drag two fingers up or down to tilt. Tap anything. Double-tap a vehicle to ride along.': 'Sleep om te bewegen, knijp om te zoomen, draai met twee vingers en sleep ze omhoog of omlaag om te kantelen. Tik op alles. Dubbeltik op een voertuig om mee te rijden.',
  'Map: ©': 'Kaart: ©', 'OpenStreetMap contributors': 'OpenStreetMap-bijdragers', 'Independent experiment': 'Onafhankelijk experiment',
  'An independent experiment. Not affiliated with or endorsed by any data provider. Not for navigation, safety or travel decisions.': 'Een onafhankelijk experiment, niet verbonden aan of goedgekeurd door een databron. Niet bedoeld voor navigatie, veiligheid of reisbeslissingen.',
  'by': 'door', 'By': 'Door', 'Part of': 'Onderdeel van', '. Found something wrong?': '. Iets fout gezien?', 'Built on': 'Gebouwd op', 'The code is open:': 'De code is open:', 'source on GitHub': 'broncode op GitHub', 'Report it': 'Meld het', 'Who made this': 'Wie dit maakte',
  'Subscribe': 'Aanmelden', 'Welcome': 'Welkom', 'Tap': 'Tik op', 'Click': 'Klik op', 'one to ride along.': 'een ervan om mee te rijden.', 'Explore': 'Verkennen',
  'Drag to move, pinch to zoom, two fingers to turn and tilt.': 'Sleep om te bewegen, knijp om te zoomen, twee vingers om te draaien en te kantelen.',
  'Drag to move, right-drag to turn and tilt, scroll to zoom.': 'Sleep om te bewegen, sleep met rechts om te draaien en te kantelen, scrol om te zoomen.',
  'Street cars are simulated.': 'De auto’s op straat zijn gesimuleerd.', 'Every train, bus, ferry and plane here is real and moving now.': 'Elke trein, bus, pont en elk vliegtuig hier is echt en rijdt of vliegt nu.',
  // laden
  'Laying out the streets': 'De straten worden gelegd', 'Raising the land': 'Het land wordt opgehoogd', 'Finding everyone': 'Iedereen wordt opgezocht', 'Building the city': 'De stad wordt gebouwd',
  'Try it anyway': 'Toch proberen', 'The city files could not be loaded. Retrying shortly.': 'De stadsbestanden konden niet worden geladen. Zo meteen opnieuw.',
  'This device ran out of graphics memory. Here is a short film of the city instead.': 'Dit apparaat heeft te weinig grafisch geheugen. Hier is een korte film van de stad.',
  'This browser is drawing without a graphics card, so the live city would crawl. Here is a short film of it.': 'Deze browser tekent zonder grafische kaart, dus de live stad zou haperen. Hier is een korte film ervan.',
  'The live city needs WebGL 2, which this browser does not offer. Here is a short film of it.': 'De live stad heeft WebGL 2 nodig, en dat biedt deze browser niet. Hier is een korte film ervan.',
  'Under construction': 'In aanbouw', 'Approved, not yet built': 'Vergund, nog niet gebouwd',
  // soorten plekken
  'Museum': 'Museum', 'Attraction': 'Bezienswaardigheid', 'Theater': 'Theater', 'Library': 'Bibliotheek', 'University': 'Universiteit', 'College': 'Hogeschool', 'Hospital': 'Ziekenhuis',
  'Stadium': 'Stadion', 'Park': 'Park', 'Lighthouse': 'Vuurtoren', 'Hill': 'Heuvel', 'Water': 'Water', 'Monument': 'Monument', 'Memorial': 'Gedenkteken', 'Fort': 'Fort', 'Airport': 'Luchthaven',
  'Airport terminal': 'Terminal', 'Place of worship': 'Gebedshuis', 'Hotel': 'Hotel', 'City or town hall': 'Stadhuis of gemeentehuis', 'Courthouse': 'Rechtbank',
  // lucht
  'New moon': 'Nieuwe maan', 'First quarter': 'Eerste kwartier', 'First quarter moon': 'Eerste kwartier', 'Full moon': 'Volle maan', 'Last quarter': 'Laatste kwartier', 'Last quarter moon': 'Laatste kwartier',
  'Waxing crescent': 'Wassende maansikkel', 'Waxing gibbous': 'Wassende maan', 'Waning gibbous': 'Afnemende maan', 'Waning crescent': 'Afnemende maansikkel',
};

const rules: Locale['rules'] = [
  // de statusregel en de bovenbalk
  [/^([\d.,]+) moving · (\d+) sources? live( · street cars simulated)?$/, (_m, n, s, c) => `${n} in beweging · ${s} ${s === '1' ? 'bron' : 'bronnen'} live${c ? ' · auto’s gesimuleerd' : ''}`],
  [/^-?\d+° · .+$|^(Clear|Cloudy|Fog|Rain|Snow|Sleet|Thunderstorm)( · .+)?$/, (m) => wx(m)],
  [/^by (.+)$/, 'door $1'],
  // satellieten die overkomen
  [/^(International Space Station|Tiangong space station|Hubble Space Telescope) (passes overhead unseen, |visible )(.+?)(, up to (\d+)° high)?$/,
    (_m, sat, how, t, _u, deg) => `${({ 'International Space Station': 'Het ISS', 'Tiangong space station': 'Ruimtestation Tiangong', 'Hubble Space Telescope': 'De Hubble-telescoop' } as Record<string, string>)[sat]} ${how.startsWith('passes') ? `komt onzichtbaar over, ${t}` : `is te zien ${t}${deg ? `, tot ${deg}° hoog` : ''}`}`],
  // de stad van straks (de gebouwen die gepland of in aanbouw zijn)
  [/^(\d+) buildings: (\d+) approved in blue, (\d+) under construction in amber\. They stand among today's buildings, including any they will replace\. ?(.*)$/,
    (_m, n, a, r, c) => `${n} gebouwen: ${a} gepland in blauw, ${r} in aanbouw in oranje. Ze staan tussen de gebouwen van nu, ook waar ze iets vervangen. ${c}`],
  [/^ ?Buildings approved or rising · (.*)$/, ' Gebouwen gepland of in aanbouw · $1'],
  [/^, (gepland|in aanbouw)(, ([\d.,]+) homes)?(, (.+))?$/, (_m, st, _h, n, _a, area) => `, ${st}${n ? `, ${n} woningen` : ''}${area ? `, ${area}` : ''}`],
  // tijd
  [/^(\d+) (min|h|d) ago$/, (_m, n, u) => `${n} ${u === 'h' ? 'uur' : u === 'd' ? (n === '1' ? 'dag' : 'dagen') : 'min'} geleden`],
  [/^· (.+) ago$/, '· $1 geleden'],
  [/^(\d+) h$/, '$1 uur'],
  [/^(.+) old$/, '$1 oud'],
  [/^Recorded since (.+)\.$/, 'Opgenomen sinds $1.'],
  [/^Play from (.+)$/, 'Afspelen vanaf $1'],
  [/^Previewing light at (.+)$/, 'Voorbeeld: het licht om $1'], [/^Previewing (.+), light at (.+)$/, 'Voorbeeld: $1, het licht om $2'],
  [/^Previewing (.+)$/, 'Voorbeeld: $1'], [/^light at (.+)$/, 'licht om $1'],
  [/^Auto \((\w+)\)$/, (_: string, t: string) => `Automatisch (${({ high: 'hoog', medium: 'middel', low: 'laag', mini: 'lichtste' } as Record<string, string>)[t] ?? t})`],
  [/^Following the real sun over (.+)\.$/, 'Volgt de echte zon boven $1.'],
  [/^Buildings appear in the year they were built.*$/, 'Gebouwen verschijnen in hun bouwjaar, op de kaart van die tijd. Gebouwen zonder bekend bouwjaar staan er altijd. Eén stap voorbij vandaag toont wat gepland is of in aanbouw.'],
  // bronnen
  [/^(\d+)% of polls$/, '$1% van de pogingen'],
  [/^(\d+) ms$/, '$1 ms'],
  [/^· source not responding$/, '· bron reageert niet'],
  // zoeken, rondleidingen, plekken
  [/^near (.+)$/, 'bij $1'], [/^Remove (.+)$/, '$1 verwijderen'], [/^Leave (.+)$/, '$1 verlaten'],
  [/^(.+) · stop (\d+) of (\d+)$/, '$1 · stop $2 van $3'], [/^(\d+) of (\d+) · (.+)$/, '$1 van $2 · $3'],
  [/^On to the next stop: (.+)$/, 'Door naar de volgende stop: $1'],
  // gebouwen
  [/^(.+) above sea level$/, '$1 boven NAP'], [/^built (.+)$/, 'gebouwd $1'], [/^(\d+) bedrooms?$/, (_m, n) => `${n} slaapkamer${n === '1' ? '' : 's'}`],
  [/^Read “(.+)” on Wikipedia$/, 'Lees “$1” op Wikipedia'], [/^· text under CC BY-SA 4\.0$/, '· tekst onder CC BY-SA 4.0'],
  [/^(\d+) min$/, '$1 min'],
  [/^(.+) vessel$/, (_m, k) => `Schip (${k.toLowerCase()})`],
  [/^Form: (.+)$/, 'Vorm: $1'],
  // over deze kaart
  [/The trains, buses, ferries and planes are real and moving where they were last reported, a few seconds behind\.( The sun, tide and weather follow the real ones\.)?/, (_m, z) => 'De treinen, bussen, ponten en vliegtuigen zijn echt en staan waar ze het laatst gemeld zijn, een paar seconden achter.' + (z ? ' De zon, het tij en het weer volgen de echte.' : '')],
  [/^Click anything to see its source and age\. ?(.*)$/, (_m, f) => 'Klik op iets om te zien waar het vandaan komt en hoe oud het is. ' + (f === 'City form is from open map data; colors, windows and trees are stylized.' ? 'De vorm van de stad komt uit open kaartgegevens; kleuren, ramen en bomen zijn gestileerd.' : f)],
  [/^Drag to move, right-drag to turn and tilt, scroll to zoom\. Click anything\. Double-click a vehicle to ride along\. Press \/ to search.*$/, 'Sleep om te bewegen, sleep met rechts om te draaien en te kantelen, scrol om te zoomen. Klik op alles. Dubbelklik op een voertuig om mee te rijden. Druk op / om te zoeken.'],
  [/^and Overture Maps Foundation\.$/, 'en Overture Maps Foundation.'],
  // de lucht
  [/^(.+) sky$/, 'Lucht boven $1'],
  [/^(.+) meteor shower peaks the night of (.+)$/, 'De $1 (meteorenzwerm) bereiken hun hoogtepunt in de nacht van $2'],
  [/^Up to (\d+) meteors an hour under a perfect sky; far fewer from the city\.(.*)$/, 'Tot $1 meteoren per uur onder een volmaakte hemel; vanuit de stad veel minder.$2'],
  [/^(New moon|First quarter moon|Full moon|Last quarter moon), (.+) at (.+)$/, (_m, p, d, t) => `${words[p]}, ${d} om ${t}`],
  [/^(Total|Partial) lunar eclipse seen from (.+), (.+)$/, (_m, k, c, d) => `${k === 'Total' ? 'Totale' : 'Gedeeltelijke'} maansverduistering boven ${c}, ${d}`],
  [/^Partial solar eclipse seen from (.+), (.+)$/, 'Gedeeltelijke zonsverduistering boven $1, $2'],
];

const locale: Locale = { lang: 'nl', words, rules };
export default locale;
