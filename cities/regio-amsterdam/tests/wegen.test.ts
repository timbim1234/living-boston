import { describe, expect, it } from 'vitest';
import { bridgeEvents, plannedEvents, records, trafficEvents } from '../../_nl/adapters/roads/ndw-situaties.ts';
import { warnings } from '../../_nl/adapters/env/meteoalarm.ts';

// de wegen en het weer uit cities/_nl: NDW (DATEX II) en MeteoAlarm
const iso = (t: number) => new Date(t).toISOString();
const sit = (id: string, recs: string) => `<sit:situation id="${id}"><sit:overallSeverity>unknown</sit:overallSeverity>${recs}`;
const rec = (type: string, id: string, start: number, end: number | null, body: string) =>
  `<sit:situationRecord xsi:type="sit:${type}" id="${id}" version="1"><sit:source><com:sourceName><com:values><com:value lang="nl">Gemeente Amsterdam</com:value></com:values></com:sourceName></sit:source>`
  + `<sit:validity><com:validityTimeSpecification><com:overallStartTime>${iso(start)}</com:overallStartTime>${end ? `<com:overallEndTime>${iso(end)}</com:overallEndTime>` : ''}</com:validityTimeSpecification></sit:validity>${body}</sit:situationRecord>`;
const point = (lat: number, lon: number) => `<loc:pointByCoordinates><loc:pointCoordinates><loc:latitude>${lat}</loc:latitude><loc:longitude>${lon}</loc:longitude></loc:pointCoordinates></loc:pointByCoordinates>`;

describe('wegen', () => {
  const now = Date.now(), H = 3600e3;
  it('keeps the records in the frame, with their line and comments', () => {
    const rs = records(sit('S1', rec('MaintenanceWorks', 'R1', now - H, now + H, `<sit:generalPublicComment><sit:comment><com:values><com:value lang="nl">Nieuwe kademuur &amp; riool</com:value></com:values></sit:comment></sit:generalPublicComment><loc:gmlLineString><loc:posList>52.37 4.89 52.371 4.891</loc:posList></loc:gmlLineString><sit:roadMaintenanceType>resurfacingWork</sit:roadMaintenanceType>`)
      + rec('Accident', 'R2', now, null, point(51.0, 3.5))));
    expect(rs).toHaveLength(1);
    expect(rs[0]).toMatchObject({ situation: 'S1', type: 'MaintenanceWorks', sub: 'resurfacingWork', comments: ['Nieuwe kademuur & riool'], bron: 'Gemeente Amsterdam' });
    expect(rs[0].path).toEqual([[52.37, 4.89], [52.371, 4.891]]);
  });
  it('makes one event per situation, the record that says most', () => {
    const rs = records(sit('S2', rec('ReroutingManagement', 'A', now - H, now + H, point(52.37, 4.9)) + rec('Accident', 'B', now - 60e3, null, point(52.37, 4.9))));
    const ev = trafficEvents(rs, now);
    expect(ev).toHaveLength(1);
    expect(ev[0]).toMatchObject({ kind: 'traffic', title: 'Ongeval', severity: 1 });
    // werk dat pas morgen begint, staat nog niet bij het verkeer van nu
    expect(trafficEvents(records(sit('S3', rec('RoadOrCarriagewayOrLaneManagement', 'C', now + 24 * H, now + 30 * H, point(52.37, 4.9) + '<sit:roadOrCarriagewayOrLaneManagementType>roadClosed</sit:roadOrCarriagewayOrLaneManagementType>'))), now)).toHaveLength(0);
  });
  it('turns the planning into roadworks and named kinds of events', () => {
    const rs = [...records(sit('S4', rec('PublicEvent', 'E', now + H, now + 3 * H, point(52.31, 4.94) + '<sit:publicEventType>footballMatch</sit:publicEventType>'))), ...records(sit('S5', rec('MaintenanceWorks', 'W', now - H, now + H, point(52.36, 4.88))))];
    const ev = plannedEvents(rs, now);
    expect(ev.map((e) => [e.kind, e.title])).toEqual([['sports', 'Voetbalwedstrijd in Amsterdam'], ['construction', 'Wegwerkzaamheden']]);
  });
  it('shows a bridge opening only in the next two hours', () => {
    const b = (id: string, at: number) => rec('GeneralNetworkManagement', id, at, at + 6 * 60e3, point(52.34, 4.85) + '<sit:generalNetworkManagementType>bridgeSwingInOperation</sit:generalNetworkManagementType>');
    const ev = bridgeEvents(records(sit('S6', b('soon', now + 30 * 60e3) + b('later', now + 5 * H))), now);
    expect(ev.map((e) => e.id)).toEqual(['ndw-brug:soon']);
  });
  it('reads yellow and orange warnings for the province, not green', () => {
    const entry = (area: string, sev: string, ev: string) => `<entry><cap:areaDesc>${area}</cap:areaDesc><cap:event>${ev}</cap:event><cap:onset>${iso(now)}</cap:onset><cap:expires>${iso(now + H)}</cap:expires><cap:severity>${sev}</cap:severity><cap:identifier>${area}${sev}</cap:identifier></entry>`;
    const xml = `<feed>${entry('Noord-Holland', 'Moderate', 'Moderate Wind')}${entry('Noord-Holland', 'Minor', 'Rain')}${entry('Utrecht', 'Severe', 'Thunderstorm')}${entry('IJsselmeergebied', 'Severe', 'Coastal event')}</feed>`;
    expect(warnings(xml, ['Noord-Holland', 'IJsselmeergebied'], now).map((e) => [e.title, e.severity])).toEqual([['Code geel voor wind', 1], ['Code oranje voor hoogwater aan de kust', 2]]);
  });
});
