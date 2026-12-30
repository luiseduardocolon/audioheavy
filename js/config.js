/**
 * How show pages reveal track names.
 *   "as-played" each name appears once the player reaches that track
 *   "full"      the whole track list, up front
 * Mixcloud doesn't allow a full list next to its player, so keep "as-played"
 * on any page that embeds it. Artist pages have no player and always show names.
 */
export const TRACK_NAMES = "as-played";

/** Shows whose covers take turns in the banner on the home page, in this order. */
export const BANNER = [
  "juega", "prism", "kick", "octavita", "hausboni", "stardust", "busqueda", "hausmiko",
];
