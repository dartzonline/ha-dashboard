/**
 * Raster basemap tiles behind the flight radar, the route maps and the weather radar.
 *
 * CARTO's basemaps now need an API key: every keyless tile URL (dark_all, dark_nolabels, any
 * subdomain or referer) answers 200 with a grey "API KEY REQUIRED" placeholder image rather than
 * an error, so `onError` never fires and the placeholder covers the map. Until a keyed or
 * self-hosted tile source is wired in, the maps draw on their plain background instead — the
 * rings, routes, aircraft and precipitation are all drawn on top and don't need the tiles.
 */
export const BASEMAP_TILES_ENABLED = false
