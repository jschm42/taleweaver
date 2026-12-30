/** The trailer of an adventure: only YouTube videos (the same rule as backend/core/trailer_link.py). */
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/
const YOUTUBE_HOSTS = new Set(['youtube.com', 'www.youtube.com', 'm.youtube.com', 'www.youtube-nocookie.com'])
const VIDEO_PATHS = new Set(['shorts', 'live', 'embed'])

function parseUrl(value: string): URL | null {
  try {
    return new URL(value)
  } catch {
    return null
  }
}

function videoIdOf(url: URL): string {
  const segments = url.pathname.split('/').filter(Boolean)
  if (url.hostname === 'youtu.be') return segments[0] ?? ''
  if (!YOUTUBE_HOSTS.has(url.hostname)) return ''
  if (segments[0] === 'watch') return url.searchParams.get('v') ?? ''
  return VIDEO_PATHS.has(segments[0] ?? '') ? segments[1] ?? '' : ''
}

/** Empty, or the address of a YouTube video. */
export function isTrailerUrl(value: string): boolean {
  const text = value.trim()
  if (!text) return true
  const url = parseUrl(text)
  if (!url || !['http:', 'https:'].includes(url.protocol)) return false
  return VIDEO_ID.test(videoIdOf(url))
}
