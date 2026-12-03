/**
 * Reduced effects for slow displays (e.g. a dev instance used over Remote Desktop).
 *
 * Set `REDUCED_EFFECTS=true` in the repository `.env` (or `frontend/.env.local`, or the shell
 * environment) before starting Vite; vite.config.ts passes it in as VITE_REDUCED_EFFECTS.
 * When on, the login and register pages show a still background without drift, crossfades or
 * pulsing glows, and no background music plays anywhere (login theme, in-game tracks, previews).
 */
export const reducedEffects: boolean = ['1', 'true', 'yes', 'on'].includes(
  String(import.meta.env.VITE_REDUCED_EFFECTS ?? '').trim().toLowerCase(),
)
