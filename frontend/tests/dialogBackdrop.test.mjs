import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const SRC = resolve(fileURLToPath(new URL('../src', import.meta.url)))

/** Layers without any input that may close on a click anywhere: menus, pictures, a card reveal, the rest animation. */
const CLICK_TO_CLOSE = new Set([
  'components/GlobalHeader.vue',
  'components/portal/PortalSidebar.vue',
  'components/workbench/WorkbenchShell.vue',
  'components/game/generator/GeneratorLightbox.vue',
  'components/game/immersive/SceneImageViewer.vue',
  'components/game/rest/RestOverlay.vue',
  'components/portal/cards/DuelTrickReveal.vue',
])

const OPENING_TAG = /<(?:div|section|aside)\b(?:[^">]|"[^"]*")*>/g
const CLICK = /(?:@|v-on:)(?:click|mousedown|mouseup|pointerdown|pointerup)((?:\.\w+)*)="/g

/** Full-size layers of a template that react to a click on themselves. */
function backdropClicks(source) {
  const template = source.slice(Math.max(source.indexOf('<template>'), 0))
  return [...template.matchAll(OPENING_TAG)]
    .map(([tag]) => tag)
    .filter((tag) => !tag.includes('role="button"'))
    .filter((tag) =>
      [...tag.matchAll(CLICK)].some(([event, modifiers]) => {
        const isClick = /click/.test(event)
        return modifiers.includes('.self') || (isClick && /\binset-0\b|backdrop"|overlay"/.test(tag))
      }),
    )
}

function vueFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return vueFiles(path)
    return entry.name.endsWith('.vue') ? [path] : []
  })
}

test('the check finds both ways to close on a backdrop click', () => {
  const close = `@click="emit('close')"`
  assert.equal(backdropClicks(`<template><div class="fixed inset-0" ${close}></div></template>`).length, 1)
  assert.equal(backdropClicks(`<template><div class="layer" @click.self="close"></div></template>`).length, 1)
  assert.equal(backdropClicks(`<template><div class="fixed inset-0"><button ${close} /></div></template>`).length, 0)
})

test('no dialog closes on a click beside it', () => {
  const offenders = vueFiles(SRC)
    .map((path) => [relative(SRC, path).replaceAll('\\', '/'), readFileSync(path, 'utf8')])
    .filter(([name, source]) => !CLICK_TO_CLOSE.has(name) && backdropClicks(source).length > 0)
    .map(([name]) => name)

  assert.deepEqual(offenders, [], 'Close dialogs with a button or Esc, not with a backdrop click')
})
