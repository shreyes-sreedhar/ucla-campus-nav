# Accessibility: known data limitations

Accessible routing is only as good as the map data under it. These are measured
gaps in OpenStreetMap around UCLA (survey run 2026-12-11), and how the app
handles each one. Treat accessible routes as a **planning aid, not a guarantee**.

| Issue | Measured | Effect on routing | Plan |
|---|---|---|---|
| Removing stairs disconnects parts of the graph | 206 / 2,857 nodes (7%) in 100 small pieces | Some places have no step-free route *in the data* | **Done:** accessible routes only start/end on the connected step-free network (2,651 nodes), so a route always exists |
| Buildings whose nearest path node is stairs-only | 29 / 255 (incl. Boelter Hall, Powell Library, Math Sciences, Young Hall) | Naive snapping would report "unreachable" even though a step-free node is ~10–40 m farther | **Done:** accessible routes go to the closest step-free point and tell the user how far it ends from the building |
| Elevators barely mapped | 5 `highway=elevator` nodes on campus | Real elevator links between levels are missing, so some stranding is a data gap, not reality | Report stranded areas; contribute fixes to OSM |
| No slope data | `incline` only gives direction (up/down) on 132 ways, never a % grade | A long steep ramp/hill (e.g. Bruin Walk) looks "accessible" | Future: add elevation (USGS 3DEP) and penalize grades over 5% (ADA ramp max is 8.33%) |
| Curb cuts | 474 `kerb` tags: 417 lowered, 33 raised | Raised curbs block wheelchairs but are currently ignored | Future: keep node tags and treat `kerb=raised` crossings like steps |
| Accessible entrances | 216 entrances mapped, 44 with a `wheelchair` tag | Routes end at the nearest path to a building, which may not be its accessible entrance | Future: snap to `wheelchair=yes` entrances when mapped |
| Stairs with a ramp alongside | 63 / 299 step ways carry a `ramp` tag (mostly `ramp=no`) | Ramps must exist as separate paths to be used | No action needed: separately mapped ramps are already footways |
