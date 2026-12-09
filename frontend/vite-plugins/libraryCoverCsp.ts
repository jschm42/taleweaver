import type { Plugin } from 'vite'

/**
 * Dev-server counterpart of backend/services/adventure_library/index_csp.py.
 *
 * Library covers load straight from their source, so the image CSP in index.html must allow
 * the origin of every configured library source. In production the backend serves
 * index.html with those origins; with `vite` (dev) this plugin asks the backend for them
 * (`GET /api/adventures/library/image-origins`). It never runs for `vite build`, so no
 * origin is baked into the bundle. An unreachable backend leaves index.html unchanged.
 */

const ORIGINS_PATH = '/api/adventures/library/image-origins'
const FETCH_TIMEOUT_MS = 2000
// https, a plain host name, an optional port: safe to put into a CSP unquoted.
const CSP_ORIGIN = /^https:\/\/[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$/
const IMG_SRC = /(http-equiv="Content-Security-Policy"[^>]*?img-src)([^;"]*)/s

export function isCspOrigin(value: unknown): value is string {
  return typeof value === 'string' && CSP_ORIGIN.test(value)
}

/** `html` with `origins` added to the img-src of its CSP meta tag (no duplicates). */
export function withImageOrigins(html: string, origins: string[]): string {
  return html.replace(IMG_SRC, (_match: string, head: string, list: string) => {
    const listed = list.split(/\s+/)
    const extra = origins.filter((origin) => isCspOrigin(origin) && !listed.includes(origin))
    return head + list.trimEnd() + extra.map((origin) => ` ${origin}`).join('')
  })
}

async function fetchOrigins(backendPort: string): Promise<string[]> {
  const res = await fetch(`http://127.0.0.1:${backendPort}${ORIGINS_PATH}`, {
    signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
  })
  if (!res.ok) {
    return []
  }
  const body = (await res.json()) as { origins?: unknown }
  return Array.isArray(body.origins) ? body.origins.filter(isCspOrigin) : []
}

export function libraryCoverCsp(backendPort: string): Plugin {
  return {
    name: 'taleweaver-library-cover-csp',
    apply: 'serve',
    async transformIndexHtml(html: string): Promise<string> {
      try {
        return withImageOrigins(html, await fetchOrigins(backendPort))
      } catch {
        // Backend not up yet: covers of extra sources stay blocked until the next reload.
        return html
      }
    },
  }
}
