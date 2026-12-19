# Lekki flood morning, 30 June 2026: one-page brief for planners

**Question.** On the morning of the reported Lagos flood, where did satellite radar register an unusual change in central Lekki, and what sat on those places?

**Event time and source.** Sentinel-1D radar, 06:29 WAT on 30 June 2026, after about 48 mm of rain in the previous 48 hours (NASA IMERG satellite estimate). The heaviest burst came around 09:00, after the picture.

**Area and scale.** A 5 km × 5 km square of Lekki (3.517–3.563 E, 6.422–6.468 N), 10 m cells. Map: the twin viewer (`web/twin/index.html`), printable report `web/twin/report.html`.

**Key observation.** About **1 in 10** observed land cells on the east test half brightened on radar that morning (9.8%). On two September comparison mornings processed the same way (one with a similar 48-hour rain total, one relatively dry), it was under 1% (0.8% both days). 1,490 OpenStreetMap buildings (2,774 in Google's AI-detected building map) and 34 km of road sit on that signal, against 167–178 buildings on the comparison days. About 9,800 modelled residents live in 100 m cells that touch it.

**Uncertainty.**
- Radar brightening is consistent with water against walls, but also with construction, vehicles and wet surfaces. It is not a flood map, and no accuracy is claimed.
- Under nine reasonable rule settings, the flood-morning share ranges 5–17% of east-half land and stays 6–15 times the comparison days there (at least 5 times on the whole square). The smoothing window was chosen by looking at the whole area (DECISIONS S29), which is why all nine settings are reported.
- Building and road maps are from December 2026, after the event, and OpenStreetMap misses about half the buildings here.

**Source dates.** Radar 30 Jun, 12 Jul, 10 Sep, 22 Sep 2026, plus six later passes 4 Oct – 3 Dec 2026; August 2026 reference; buildings/roads 12 Dec 2026; population WorldPop 2026 projection; terrain Copernicus DEM (2011–2015 acquisition).

**Model status.** No real flood depths. A 2D flood model passes its tests on made-up basins and has been run on "what if" storms only (for example 100 mm in 6 hours). Real depths need ground survey, drain maps and lagoon levels that are not public (MODEL-GATE.md).

**Proposed verification locations.** Ground visits or residents' dated photos with a known height (a kerb, a wall mark) would test the signal. Candidates, computed from the flood-morning labels (largest connected patches of brightening):
1. 17.8 ha patch centred near 6.4516 N, 3.5331 E (west half): the largest single patch.
2. 5.3 ha near 6.4565 N, 3.5551 E and 4.2 ha near 6.4498 N, 3.5582 E (east test half).
3. The commercial building at 6.44100 N, 3.52682 E (OSM way 316981819, west half): fully on the signal on 30 June, 96% on 12 July, 0% on both comparison days.
4. A sample of streets with roads under the signal, to tell water from traffic or construction.
Requests for terrain, drain, lagoon-level and incident data were drafted (ACQUISITION-REQUESTS.md); the owner decided not to send them (DECISIONS.md T13), so these remain gaps.

*Contains modified Copernicus Sentinel data (2026). © OpenStreetMap contributors (ODbL). Google Open Buildings (CC BY 4.0). WorldPop (CC BY 4.0). NASA GPM IMERG.*
