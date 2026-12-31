import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url))
const manifest = JSON.parse(read('public/manifest.webmanifest').toString('utf8'))
const indexHtml = read('index.html').toString('utf8')

/** Width and height from a PNG's IHDR chunk. */
function pngSize(path) {
  const png = read(path)
  assert.equal(png.toString('latin1', 1, 4), 'PNG', `${path} is not a PNG`)
  return `${png.readUInt32BE(16)}x${png.readUInt32BE(20)}`
}

test('index.html links the manifest and uses its theme colour', () => {
  assert.match(indexHtml, /<link rel="manifest" href="\/manifest\.webmanifest"/)
  assert.ok(indexHtml.includes(`<meta name="theme-color" content="${manifest.theme_color}"`))
})

test('the manifest has what Chrome needs to offer the installation', () => {
  assert.ok(manifest.name && manifest.short_name)
  assert.equal(manifest.start_url, '/')
  assert.equal(manifest.display, 'standalone')
  const plainSizes = manifest.icons.filter((icon) => icon.purpose === 'any').map((icon) => icon.sizes)
  assert.deepEqual(plainSizes, ['192x192', '512x512'])
})

test('every icon exists in the size the manifest names', () => {
  for (const icon of manifest.icons) {
    assert.equal(pngSize(`public${icon.src}`), icon.sizes)
  }
  assert.equal(pngSize('public/icons/apple-touch-icon.png'), '180x180')
})
