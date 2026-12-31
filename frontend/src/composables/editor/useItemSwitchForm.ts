import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'

const DEDICATED_SWITCH_TYPES = new Set(['SWITCH', 'CONTAINER_SWITCH'])

export interface SwitchTransitionDraft {
  from: string
  to: string
  gates: {
    item: string
    code: string
    rule: string
    expression: string
  }
  fail_message: string
  success_message: string
  on_success_script: string
  on_failure_script: string
}

export interface SwitchPayload {
  switch_states: string[]
  switch_state_labels: Record<string, string>
  switch_disabled_states: string[]
  switch_status_text: string
  switch_transitions: Array<Record<string, any>>
  on_success_script: string
  on_failure_script: string
}

/** Manages switch states, labels, disabled states, transitions, and validation for an item form. */
export function useItemSwitchForm(
  localForm: Ref<Record<string, any>>,
  currentItemType: ComputedRef<string>,
  getScriptDefaults: () => { onSuccess: string; onFailure: string },
) {
  const switchEnabled = ref(false)
  const switchStates = ref<string[]>([])
  const switchStateLabels = ref<Record<string, string>>({})
  const switchDisabledStates = ref<string[]>([])
  const switchTransitions = ref<SwitchTransitionDraft[]>([])
  const editingTransitionIndex = ref<number | null>(null)
  const showTransitionGuards = ref(false)
  const showTransitionScripts = ref(false)

  const isDedicatedSwitch = computed(() => DEDICATED_SWITCH_TYPES.has(currentItemType.value))
  const canHaveSwitch = computed(() => currentItemType.value !== 'CONSTRUCTABLE')
  const hasSwitchStates = computed(() => canHaveSwitch.value && (isDedicatedSwitch.value || switchEnabled.value))

  function hasActiveGuards(t: any): boolean {
    if (!t || !t.gates) return false
    return Boolean(
      (t.gates.item && String(t.gates.item).trim()) ||
      (t.gates.code && String(t.gates.code).trim()) ||
      (t.gates.rule && String(t.gates.rule).trim()) ||
      (t.gates.expression && String(t.gates.expression).trim()),
    )
  }

  function hasActiveScripts(t: any): boolean {
    if (!t) return false
    return Boolean(
      (t.on_success_script && String(t.on_success_script).trim()) ||
      (t.on_failure_script && String(t.on_failure_script).trim()),
    )
  }

  function ensureDefaultStates(): void {
    if (switchStates.value.length === 0) {
      switchStates.value = ['OFF', 'ON']
    }
    const initial = String(localForm.value.switch_initial_state || '').trim().toUpperCase()
    if (!initial || !switchStates.value.includes(initial)) {
      localForm.value.switch_initial_state = switchStates.value[0] || 'OFF'
    }
  }

  function syncSwitchFromForm(): void {
    let parsedStates: string[]
    try {
      const parsed = JSON.parse(localForm.value.switch_states_json || '[]')
      parsedStates = Array.isArray(parsed)
        ? parsed.map((s: any) => String(s || '').trim().toUpperCase()).filter(Boolean)
        : []
    } catch {
      parsedStates = []
    }

    switchEnabled.value = isDedicatedSwitch.value || (canHaveSwitch.value && parsedStates.length >= 2)
    switchStates.value = parsedStates
    if (switchEnabled.value && switchStates.value.length === 0) {
      switchStates.value = ['OFF', 'ON']
    }

    const states = switchStates.value
    const labels = localForm.value.switch_state_labels || {}
    switchStateLabels.value = Object.fromEntries(
      Object.entries(labels).filter(([state, label]) => states.includes(state.toUpperCase()) && String(label).trim()),
    ) as Record<string, string>

    const rawDisabled = Array.isArray(localForm.value.switch_disabled_states)
      ? localForm.value.switch_disabled_states
      : []
    switchDisabledStates.value = rawDisabled
      .map((s: any) => String(s || '').trim().toUpperCase())
      .filter((s: string) => s && states.includes(s))

    const initial = String(localForm.value.switch_initial_state || '').trim().toUpperCase()
    if (switchEnabled.value && (!initial || !states.includes(initial))) {
      localForm.value.switch_initial_state = states[0] || ''
    }

    let transitions: any[]
    try {
      const parsed = JSON.parse(localForm.value.switch_transitions_json || '[]')
      transitions = Array.isArray(parsed) ? parsed : []
    } catch {
      transitions = []
    }

    switchTransitions.value = transitions.map((t: any) => ({
      from: String(t.from || t.from_state || '').toUpperCase(),
      to: String(t.to || t.to_state || '').toUpperCase(),
      gates: {
        item: t.gates?.item || t.required_item || '',
        code: t.gates?.code || t.code || '',
        rule: t.gates?.rule || t.required_rule || '',
        expression: t.gates?.expression || t.gates?.condition || '',
      },
      fail_message: t.fail_message || '',
      success_message: t.success_message || '',
      on_success_script: t.on_success_script || '',
      on_failure_script: t.on_failure_script || '',
    }))

    editingTransitionIndex.value = null
    showTransitionGuards.value = false
    showTransitionScripts.value = false

    const scripts = getScriptDefaults()
    localForm.value.on_success_script = scripts.onSuccess
    localForm.value.on_failure_script = scripts.onFailure
  }

  function setSwitchEnabled(enabled: boolean): void {
    if (!canHaveSwitch.value) {
      switchEnabled.value = false
      return
    }
    if (isDedicatedSwitch.value) {
      switchEnabled.value = true
      ensureDefaultStates()
      return
    }
    switchEnabled.value = enabled
    if (enabled) {
      ensureDefaultStates()
    } else {
      editingTransitionIndex.value = null
    }
  }

  function addState(): void {
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    let newName = 'STATE_A'
    for (let i = 0; i < chars.length; i++) {
      const candidate = `STATE_${chars[i]}`
      if (!switchStates.value.includes(candidate)) {
        newName = candidate
        break
      }
    }
    switchStates.value.push(newName)
  }

  function removeState(index: number): void {
    const removed = switchStates.value[index]
    switchStates.value.splice(index, 1)
    switchStateLabels.value = Object.fromEntries(
      Object.entries(switchStateLabels.value).filter(([state]) => state !== removed),
    )
    switchDisabledStates.value = switchDisabledStates.value.filter(s => s !== removed)

    if (localForm.value.switch_initial_state === removed) {
      localForm.value.switch_initial_state = switchStates.value[0] || ''
    }

    switchTransitions.value = switchTransitions.value.filter(
      t => t.from !== removed && t.to !== removed,
    )

    if (editingTransitionIndex.value !== null && editingTransitionIndex.value >= switchTransitions.value.length) {
      editingTransitionIndex.value = null
    }
  }

  // State IDs are script keys: A-Z, 0-9, "_" and "-", at most 15 characters.
  function updateStateValue(index: number, val: string): void {
    const oldVal = switchStates.value[index]
    const cleanVal = val.toUpperCase().replace(/[^A-Z0-9_-]/g, '').slice(0, 15)
    switchStates.value[index] = cleanVal
    if (oldVal in switchStateLabels.value) {
      const { [oldVal]: label, ...rest } = switchStateLabels.value
      switchStateLabels.value = cleanVal ? { ...rest, [cleanVal]: label } : rest
    }
    if (switchDisabledStates.value.includes(oldVal)) {
      switchDisabledStates.value = switchDisabledStates.value
        .map(s => (s === oldVal ? cleanVal : s))
        .filter(Boolean)
    }

    if (localForm.value.switch_initial_state === oldVal) {
      localForm.value.switch_initial_state = cleanVal
    }

    switchTransitions.value.forEach(t => {
      if (t.from === oldVal) t.from = cleanVal
      if (t.to === oldVal) t.to = cleanVal
    })
  }

  function startAddTransition(): void {
    switchTransitions.value.push({
      from: '',
      to: switchStates.value[0] || '',
      gates: { item: '', code: '', rule: '', expression: '' },
      fail_message: '',
      success_message: '',
      on_success_script: '',
      on_failure_script: '',
    })
    editingTransitionIndex.value = switchTransitions.value.length - 1
    showTransitionGuards.value = false
    showTransitionScripts.value = false
  }

  function toggleEditTransition(index: number): void {
    if (editingTransitionIndex.value === index) {
      editingTransitionIndex.value = null
      return
    }
    editingTransitionIndex.value = index
    showTransitionGuards.value = false
    showTransitionScripts.value = false
  }

  function removeTransition(index: number): void {
    switchTransitions.value.splice(index, 1)
    if (editingTransitionIndex.value === index) {
      editingTransitionIndex.value = null
    } else if (editingTransitionIndex.value !== null && editingTransitionIndex.value > index) {
      editingTransitionIndex.value--
    }
  }

  watch(currentItemType, (type) => {
    if (type === 'CONSTRUCTABLE') {
      switchEnabled.value = false
      editingTransitionIndex.value = null
      return
    }
    if (DEDICATED_SWITCH_TYPES.has(type)) {
      switchEnabled.value = true
      ensureDefaultStates()
    }
  })

  const switchInvalid = computed(() => {
    if (!hasSwitchStates.value) return false
    const uniqueStates = new Set(switchStates.value.map(s => s.trim().toUpperCase()))
    return (
      switchStates.value.length < 2 ||
      uniqueStates.size !== switchStates.value.length ||
      switchStates.value.some(s => !s.trim()) ||
      !(localForm.value.switch_initial_state || '').trim() ||
      !uniqueStates.has(String(localForm.value.switch_initial_state).trim().toUpperCase()) ||
      switchTransitions.value.some(t => !t.to || !uniqueStates.has(t.to) || (t.from && !uniqueStates.has(t.from)))
    )
  })

  function buildSwitchPayload(): SwitchPayload {
    if (!hasSwitchStates.value) {
      return {
        switch_states: [],
        switch_state_labels: {},
        switch_disabled_states: [],
        switch_status_text: '',
        switch_transitions: [],
        on_success_script: '',
        on_failure_script: '',
      }
    }

    const parsedSwitchStates = switchStates.value.map(s => s.trim().toUpperCase()).filter(Boolean)
    const parsedSwitchTransitions = switchTransitions.value.map(t => {
      const gates: Record<string, string> = {}
      if (t.gates?.item) gates.item = t.gates.item.trim().toUpperCase()
      if (t.gates?.code) gates.code = t.gates.code.trim()
      if (t.gates?.rule) gates.rule = t.gates.rule.trim()
      if (t.gates?.expression) {
        gates.expression = t.gates.expression.trim()
        gates.condition = t.gates.expression.trim()
      }

      const transition: Record<string, any> = {
        to: t.to.trim().toUpperCase(),
        gates,
      }
      if (t.from && String(t.from).trim()) transition.from = String(t.from).trim().toUpperCase()
      if (t.fail_message?.trim()) transition.fail_message = t.fail_message.trim()
      if (t.success_message?.trim()) transition.success_message = t.success_message.trim()
      if (t.on_success_script?.trim()) transition.on_success_script = t.on_success_script.trim()
      if (t.on_failure_script?.trim()) transition.on_failure_script = t.on_failure_script.trim()
      return transition
    })

    let initial = String(localForm.value.switch_initial_state || '').trim().toUpperCase()
    if (!parsedSwitchStates.includes(initial)) {
      initial = parsedSwitchStates[0] || 'OFF'
    }
    localForm.value.switch_initial_state = initial

    return {
      switch_states: parsedSwitchStates,
      switch_state_labels: Object.fromEntries(
        Object.entries(switchStateLabels.value)
          .filter(([state, label]) => parsedSwitchStates.includes(state) && label.trim())
          .map(([state, label]) => [state, label.trim().slice(0, 20)]),
      ),
      switch_disabled_states: switchDisabledStates.value.filter(state => parsedSwitchStates.includes(state)),
      switch_status_text: String(localForm.value.switch_status_text || '').trim().slice(0, 300),
      switch_transitions: parsedSwitchTransitions,
      on_success_script: String(localForm.value.on_success_script || '').trim(),
      on_failure_script: String(localForm.value.on_failure_script || '').trim(),
    }
  }

  return {
    switchEnabled,
    isDedicatedSwitch,
    canHaveSwitch,
    hasSwitchStates,
    switchStates,
    switchStateLabels,
    switchDisabledStates,
    switchTransitions,
    editingTransitionIndex,
    showTransitionGuards,
    showTransitionScripts,
    hasActiveGuards,
    hasActiveScripts,
    switchInvalid,
    syncSwitchFromForm,
    setSwitchEnabled,
    addState,
    removeState,
    updateStateValue,
    startAddTransition,
    toggleEditTransition,
    removeTransition,
    buildSwitchPayload,
  }
}
