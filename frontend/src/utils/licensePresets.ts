/** Common licenses offered for created content, with the page that explains each. */
const LICENSE_URLS: Record<string, string> = {
  'CC BY 4.0': 'https://creativecommons.org/licenses/by/4.0/',
  'CC BY-SA 4.0': 'https://creativecommons.org/licenses/by-sa/4.0/',
  'CC BY-NC 4.0': 'https://creativecommons.org/licenses/by-nc/4.0/',
  'CC BY-NC-SA 4.0': 'https://creativecommons.org/licenses/by-nc-sa/4.0/',
  'CC BY-ND 4.0': 'https://creativecommons.org/licenses/by-nd/4.0/',
  'CC0 1.0': 'https://creativecommons.org/publicdomain/zero/1.0/',
  'All rights reserved': '',
}

export const LICENSE_NAMES = Object.keys(LICENSE_URLS)

/**
 * The URL that belongs to `license` after it changed. A preset brings its own URL; for a custom
 * license a preset's URL is dropped, while a URL the user typed is kept.
 */
export function licenseUrlFor(license: string, currentUrl: string): string {
  const preset = LICENSE_URLS[license.trim()]
  if (preset !== undefined) return preset
  return Object.values(LICENSE_URLS).includes(currentUrl.trim()) ? '' : currentUrl
}

/** Empty, or a web address (the same rule as on the server). */
export function isLicenseUrl(url: string): boolean {
  return /^(https?:\/\/\S+)?$/.test(url.trim())
}
