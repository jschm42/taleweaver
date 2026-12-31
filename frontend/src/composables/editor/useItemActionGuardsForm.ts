import { computed, ref, type ComputedRef, type Ref } from 'vue'

export interface ActionGuardEntry {
  expression: string
  fail_message: string
}

export interface ActionGuardOption {
  action: 'equip' | 'unequip' | 'use' | 'pickup' | 'drop' | 'transfer'
  label: string
  hint: string
  placeholder: string
}

export const ACTION_GUARD_OPTIONS: ActionGuardOption[] = [
  {
    action: 'equip',
    label: 'Equip',
    hint: 'Checked before the player or companion equips this item.',
    placeholder: "e.g. tw.player.get_stat('strength') >= 12",
  },
  {
    action: 'unequip',
    label: 'Unequip',
    hint: 'Checked before taking it off or replacing it in its slot.',
    placeholder: "e.g. tw.switches.get('HANDCUFFS') == 'UNLOCKED'",
  },
  {
    action: 'use',
    label: 'Use / consume',
    hint: 'Checked before consuming this item or reading it.',
    placeholder: "e.g. tw.player.has_tag('mage')",
  },
  {
    action: 'pickup',
    label: 'Pick up',
    hint: 'Checked before taking this item from a scene, container, or companion.',
    placeholder: "e.g. tw.vars.get('blessed', False)",
  },
  {
    action: 'drop',
    label: 'Drop',
    hint: 'Checked before dropping this item from the inventory.',
    placeholder: "e.g. not tw.player.has_equipped('CURSED_RING')",
  },
  {
    action: 'transfer',
    label: 'Transfer / give',
    hint: 'Checked before giving this item to an NPC/companion or putting it into a container.',
    placeholder: "e.g. tw.vars.get('sealed_letter_signed', False)",
  },
]

const VALID_ACTIONS = new Set<string>(ACTION_GUARD_OPTIONS.map((o) => o.action))

export function normalizeActionGuards(raw: unknown): Record<string, ActionGuardEntry> {
  if (!raw || typeof raw !== 'object') return {}
  const entries = Array.isArray(raw)
    ? raw
        .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === 'object'))
        .map((entry) => [String(entry.action || '').trim().toLowerCase(), entry] as const)
    : Object.entries(raw as Record<string, unknown>).map(
        ([action, entry]) => [action.trim().toLowerCase(), entry] as const,
      )
  const result: Record<string, ActionGuardEntry> = {}
  for (const [action, entry] of entries) {
    if (!VALID_ACTIONS.has(action) || !entry || typeof entry !== 'object') continue
    const rec = entry as Record<string, unknown>
    const expression = String(rec.expression || '').trim().slice(0, 500)
    if (!expression) continue
    result[action] = {
      expression,
      fail_message: String(rec.fail_message || '').trim().slice(0, 300),
    }
  }
  return result
}

/** Manages optional per-action guard expressions and fail messages for an item form. */
export function useItemActionGuardsForm(
  localForm: Ref<Record<string, any>>,
  currentItemType: ComputedRef<string>,
) {
  const actionGuards = ref<Record<string, ActionGuardEntry>>({})

  function syncActionGuardsFromForm(): void {
    const normalized = normalizeActionGuards(localForm.value.action_guards)
    actionGuards.value = normalized
  }

  const configuredActionGuardCount = computed(
    () =>
      Object.values(actionGuards.value).filter((entry) => entry && entry.expression.trim()).length,
  )

  function getActionGuard(action: string): ActionGuardEntry {
    return actionGuards.value[action] || { expression: '', fail_message: '' }
  }

  function setActionGuardField(
    action: string,
    field: 'expression' | 'fail_message',
    value: string,
  ): void {
    const current = getActionGuard(action)
    const next = { ...current, [field]: value }
    if (!next.expression.trim() && !next.fail_message.trim()) {
      const rest = { ...actionGuards.value }
      delete rest[action]
      actionGuards.value = rest
      return
    }
    actionGuards.value = { ...actionGuards.value, [action]: next }
  }

  function clearActionGuard(action: string): void {
    const rest = { ...actionGuards.value }
    delete rest[action]
    actionGuards.value = rest
  }

  function buildActionGuardsPayload(): Record<string, ActionGuardEntry> {
    if (currentItemType.value === 'CONSTRUCTABLE') return {}
    return normalizeActionGuards(actionGuards.value)
  }

  return {
    actionGuards,
    configuredActionGuardCount,
    syncActionGuardsFromForm,
    getActionGuard,
    setActionGuardField,
    clearActionGuard,
    buildActionGuardsPayload,
  }
}
