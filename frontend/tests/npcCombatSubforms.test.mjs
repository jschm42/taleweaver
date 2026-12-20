import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { compileScript, parse } from '@vue/compiler-sfc'
import ts from 'typescript'
import { createRenderer, defineComponent, h, nextTick } from 'vue'

const FRONTEND = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = resolve(FRONTEND, 'src')
const tempDir = mkdtempSync(resolve(tmpdir(), 'tw-npc-subforms-'))
after(() => rmSync(tempDir, { recursive: true, force: true }))

// Minimal globals needed by auth/http modules imported transitively by services.
globalThis.sessionStorage ??= { getItem: () => null, setItem: () => {}, removeItem: () => {} }
globalThis.localStorage ??= { getItem: () => null, setItem: () => {}, removeItem: () => {} }
globalThis.getComputedStyle ??= () => ({ lineHeight: '22px' })
globalThis.window ??= { location: { origin: 'http://localhost', pathname: '/' } }

const compiled = new Map()

function transpile(code) {
  return ts.transpileModule(code, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
      verbatimModuleSyntax: false,
    },
  }).outputText
}

function compileFile(file) {
  if (file.endsWith('.vue')) {
    const { descriptor } = parse(readFileSync(file, 'utf8'), { filename: file })
    const script = compileScript(descriptor, { id: `sfc-${compiled.size}`, inlineTemplate: true })
    return transpile(script.content)
  }
  return transpile(readFileSync(file, 'utf8'))
}

function resolveLocal(spec, fromFile) {
  const base = spec.startsWith('@/')
    ? resolve(SRC, spec.slice(2))
    : spec.startsWith('.')
      ? resolve(dirname(fromFile), spec)
      : null
  if (!base) return null
  return /\.(vue|ts|js|mjs)$/.test(base) ? base : `${base}.ts`
}

function buildModule(file) {
  if (compiled.has(file)) return compiled.get(file)
  const out = resolve(tempDir, `m${compiled.size}.mjs`)
  const url = pathToFileURL(out).href
  compiled.set(file, url)
  const source = compileFile(file).replace(
    /(from\s+|import\s*\(\s*|import\s+)(['"])([^'"]+)\2/g,
    (match, prefix, quote, spec) => {
      if (spec.endsWith('.css')) return `${prefix}${quote}data:text/javascript,${quote}`
      const local = resolveLocal(spec, file)
      const pkg = pathToFileURL(resolve(FRONTEND, 'package.json')).href
      const resolved = local ? buildModule(local) : import.meta.resolve(spec, pkg)
      return `${prefix}${quote}${resolved}${quote}`
    },
  )
  writeFileSync(out, source)
  return url
}

function mountWithRenderer(component, props = {}) {
  const makeEl = (tag) => ({
    tag,
    props: {},
    children: [],
    text: '',
    style: {},
    addEventListener() {},
    removeEventListener() {},
    setAttribute() {},
    removeAttribute() {},
    getAttribute() { return null },
    dispatchEvent() {},
  })
  const { createApp } = createRenderer({
    patchProp(el, key, _prev, next) { el.props[key] = next },
    insert(child, parent) { parent.children.push(child); child.parent = parent },
    remove(child) {
      if (child.parent) child.parent.children = child.parent.children.filter((c) => c !== child)
    },
    createElement: makeEl,
    createText: (text) => ({ ...makeEl('#text'), text }),
    createComment: (text) => ({ ...makeEl('#comment'), text }),
    setText(node, text) { node.text = text },
    setElementText(node, text) { node.text = text },
    parentNode: (node) => node.parent || null,
    nextSibling: () => null,
  })
  const root = makeEl('root')
  const app = createApp(component, props)
  app.mount(root)
  return { root, app }
}

const subformsMod = await import(buildModule(resolve(SRC, 'components/editor/entity/entitySubforms.ts')))
const profileMod = await import(buildModule(resolve(SRC, 'composables/editor/useNpcCombatProfile.ts')))
const SpecialAttacksEditor = (await import(buildModule(resolve(SRC, 'components/editor/SpecialAttacksEditor.vue')))).default

test('useNpcCombatProfile normalizes zero legacy stats to 10 and saves main attack', async () => {
  // Arrange
  const requests = []
  globalThis.fetch = async (url, init) => {
    requests.push({ url, method: init?.method, body: JSON.parse(init?.body ?? '{}') })
    return { ok: true, status: 200, json: async () => ({ status: 'success' }) }
  }
  const npc = {
    id: 'GUARD_1',
    name: 'Guard',
    stat_modifier_strength: 0,
    stat_modifier_dexterity: -3,
    stat_modifier_intelligence: 0,
    stat_modifier_wisdom: 99,
    stat_modifier_charisma: null,
    stat_modifier_armor_class: 0,
    metadata_json: { main_attack: null },
  }
  let profile
  let subforms
  const Child = defineComponent({
    setup() {
      profile = profileMod.useNpcCombatProfile(() => 'adv-1', () => npc)
      return () => h('div')
    },
  })
  mountWithRenderer(
    defineComponent({
      setup() {
        subforms = subformsMod.provideEntitySubforms()
        return () => h(Child)
      },
    }),
  )
  await nextTick()

  // Act
  profile.hasAttack.value = true
  profile.attackName.value = 'Longsword'
  profile.attack.value = {
    damage_dice: '1d8',
    cost_type: 'stamina',
    cost_value: 2.9,
    category: 'MELEE',
    hit_stat: 'strength',
    effects: [],
  }
  await nextTick()
  const result = await subforms.saveDirty()

  // Assert
  assert.deepEqual(profile.stats.value, {
    strength: 10,
    dexterity: 10,
    intelligence: 10,
    wisdom: 10,
    charisma: 10,
  })
  assert.equal(profile.armorClass.value, 10)
  assert.deepEqual(profile.problems.value, [])
  assert.deepEqual(result, { problem: null, savedAny: true })
  assert.equal(requests.length, 1)
  assert.equal(requests[0].body.main_attack.name, 'Longsword')
  assert.equal(requests[0].body.main_attack.cost, 2)
})

test('provideEntitySubforms reports savedAny accurately for validation, partial, and full saves', async () => {
  // Arrange
  let validationResult = null
  let secondFails = false
  let subforms
  const Child = defineComponent({
    setup() {
      subformsMod.useEntitySubform({
        label: 'First',
        isDirty: () => true,
        error: () => validationResult,
        save: async () => {},
      })
      subformsMod.useEntitySubform({
        label: 'Second',
        isDirty: () => true,
        error: () => null,
        save: async () => {
          if (secondFails) throw new Error('boom')
        },
      })
      return () => h('div')
    },
  })
  mountWithRenderer(
    defineComponent({
      setup() {
        subforms = subformsMod.provideEntitySubforms()
        return () => h(Child)
      },
    }),
  )
  await nextTick()

  // Act
  validationResult = 'invalid'
  const invalidRes = await subforms.saveDirty()
  validationResult = null
  secondFails = true
  const partialRes = await subforms.saveDirty()
  secondFails = false
  const okRes = await subforms.saveDirty()

  // Assert
  assert.deepEqual(invalidRes, { problem: 'First: invalid', savedAny: false })
  assert.deepEqual(partialRes, { problem: 'Second: boom', savedAny: true })
  assert.deepEqual(okRes, { problem: null, savedAny: true })
})

test('SpecialAttacksEditor allows unchanged legacy IDs over 20 chars and rejects changed ones', async () => {
  // Arrange
  const legacyId = 'PSYCHOLOGICAL_DECONSTRUCTION'
  const requests = []
  globalThis.fetch = async (url, init) => {
    requests.push({ url, body: JSON.parse(init?.body ?? '{}') })
    return { ok: true, status: 200, json: async () => ({ status: 'success', special_actions: [] }) }
  }
  const attacks = [
    {
      id: legacyId,
      name: 'Mind Break',
      description: 'Heavy taunt.',
      action_type: 'UTILITY',
      category: 'SOCIAL',
      cost_type: 'stamina',
      cost: 12.7,
      difficulty: 14.9,
      effects: [{ target: 'target', stat: 'charisma', amount: '-2' }],
    },
  ]

  let legacyInvalid = null
  const { root: legacyRoot } = mountWithRenderer(
    defineComponent({
      setup() {
        subformsMod.provideEntitySubforms()
        return () =>
          h(SpecialAttacksEditor, {
            adventureId: 'adv-1',
            targetType: 'npc',
            targetId: 'OBSERVER',
            ownerName: 'Observer',
            attacks,
            onInvalid: (v) => { legacyInvalid = v },
          })
      },
    }),
  )
  await nextTick()

  const collectText = (node) =>
    node.tag === '#text' ? node.text : (node.children || []).map(collectText).join(' ')
  assert.equal(legacyInvalid, false)
  assert.equal(collectText(legacyRoot).includes('max 20 chars'), false)

  // Save directly via the standalone Save button (no subform registry).
  let standaloneSaved = 0
  const { root: standaloneRoot } = mountWithRenderer(
    defineComponent({
      setup() {
        return () =>
          h(SpecialAttacksEditor, {
            adventureId: 'adv-1',
            targetType: 'npc',
            targetId: 'OBSERVER',
            ownerName: 'Observer',
            attacks,
            onSaved: () => { standaloneSaved += 1 },
          })
      },
    }),
  )
  await nextTick()
  const walk = (node, fn) => {
    fn(node)
    for (const c of node.children || []) walk(c, fn)
  }
  let saveBtn = null
  walk(standaloneRoot, (n) => {
    if (n.tag === 'button' && collectText(n).includes('Save special attacks')) saveBtn = n
  })
  assert.ok(saveBtn, 'standalone save button should be rendered')
  await saveBtn.props.onClick()
  await nextTick()
  assert.equal(standaloneSaved, 1)
  assert.equal(requests[0].body.special_actions[0].id, legacyId)
  assert.equal(requests[0].body.special_actions[0].cost, 12)
  assert.equal(requests[0].body.special_actions[0].difficulty, 14)

  // Changing the ID to a different >20-char value must trigger validation error.
  let changedInvalid = null
  let toggleBtn = null
  const { root: changedRoot } = mountWithRenderer(
    defineComponent({
      setup() {
        return () =>
          h(SpecialAttacksEditor, {
            targetType: 'npc',
            targetId: 'OBSERVER',
            ownerName: 'Observer',
            attacks,
            draftMode: true,
            onInvalid: (v) => { changedInvalid = v },
          })
      },
    }),
  )
  await nextTick()
  walk(changedRoot, (n) => {
    if (n.tag === 'button' && n.props['aria-expanded'] === false) toggleBtn = n
  })
  assert.ok(toggleBtn, 'attack expand button should be rendered')
  toggleBtn.props.onClick()
  await nextTick()
  let idInput = null
  walk(changedRoot, (n) => {
    if (n.tag === 'input' && n.props['aria-label'] === 'Special attack ID') idInput = n
  })
  assert.ok(idInput, 'special attack ID input should be rendered')
  assert.equal(idInput.props.value, legacyId)

  // Clearing the ID marks the list invalid; entering a new >20-char ID is clamped to 20 chars.
  idInput.props.onInput({ target: { value: '' } })
  await nextTick()
  assert.equal(changedInvalid, true)

  idInput.props.onInput({ target: { value: 'BRAND_NEW_OVERLY_LONG_ATTACK_ID' } })
  await nextTick()
  assert.equal(idInput.props.value.length, 20)
  assert.equal(changedInvalid, false)
})
