import luchtmeetnet from '../../_nl/adapters/env/luchtmeetnet.ts'; import ladenParkeren from '../../_nl/adapters/roads/laden-parkeren.ts';
import deelmobiliteit from '../../_nl/adapters/transit/deelmobiliteit.ts'; import ovapi from '../../_nl/adapters/transit/ovapi.ts'; import ns from '../../_nl/adapters/transit/ns.ts';
import bekendmakingen from '../../_nl/adapters/civic/bekendmakingen.ts'; import signalen from '../../_nl/adapters/civic/signalen.ts';
import plekken from '../../_nl/adapters/culture/plekken.ts'; import ticketmaster from '../../_nl/adapters/culture/ticketmaster.ts';
import mapsAmsterdam from '../../_nl/adapters/civic/maps-amsterdam.ts';
import ndwSituaties from '../../_nl/adapters/roads/ndw-situaties.ts'; import meteoalarm from '../../_nl/adapters/env/meteoalarm.ts';
export default [luchtmeetnet, ladenParkeren, deelmobiliteit, ovapi, ns, bekendmakingen, signalen, plekken, ticketmaster, mapsAmsterdam, ndwSituaties, meteoalarm].flat();
