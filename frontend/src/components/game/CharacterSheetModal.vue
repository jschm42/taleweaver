<script setup lang="ts">
/**
 * CharacterSheetModal — The hero dialog: identity, vitals and tabs for the hero profile,
 * inventory, equipment, status effects and special attacks. Styled by the session's
 * dialog skin (it is teleported out of the immersive root, so it carries its own .tw-skin).
 * With an active companion, a switch in the header shows the companion's page instead:
 * its profile (SheetCompanionPanel) and the items it carries.
 */
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import StatBar from './StatBar.vue'
import SheetSpecialsPanel from './SheetSpecialsPanel.vue'
import SheetHeroPanel from './sheet/SheetHeroPanel.vue'
import SheetInventoryPanel from './sheet/SheetInventoryPanel.vue'
import SheetEquipmentPanel from './sheet/SheetEquipmentPanel.vue'
import SheetStatusPanel from './sheet/SheetStatusPanel.vue'
import SheetCompanionPanel from './sheet/SheetCompanionPanel.vue'
import SheetCompanionAbilities from './sheet/SheetCompanionAbilities.vue'
import { groupInventoryItems } from './sheet/itemGrouping'
import type { EquipmentSheet } from './sheet/types'
import { isEquippable, isReadableItem } from './sheet/sheetItems'
import { hasSwitchConfig } from '@/components/game/immersive/switchState'
import { EQUIPMENT_SLOT_KEYS } from '@/utils/equipmentSlots'
import { resolveSheetItemSlot } from './sheet/optimisticEquipment'
import type { SheetTabId } from './sheet/types'
import type { CharacterSheet } from '@/types'
import { useSheetSkin } from '@/skins/useSheetSkin'
import { timeSkipOf } from '@/utils/timeSkip'

const props = defineProps<{
  open: boolean
  sheet: CharacterSheet | null
  isDebug?: boolean
  /** Tab shown when the dialog opens; without it the last viewed tab stays active. */
  initialTab?: SheetTabId | null
  /** Whose page the dialog opens on; the companion page needs an active companion. */
  initialSubject?: 'hero' | 'companion' | null
  /** Shown as a page of the game hub: no backdrop, no close button, Esc left to the hub. */
  embedded?: boolean
}>()

const emit = defineEmits<{
  close: []
  itemHover: [item: any, event: MouseEvent]
  itemLeave: []
  equip: [name: string, slot?: string]
  unequip: [slot: string]
  consume: [name: string]
  openContainer: [item: any]
  readItem: [item: any]
  changed: []
  itemContextmenu: [item: any, event: MouseEvent]
  inspectItem: [item: any]
  flipSwitch: [item: any]
  timeSkip: [item: any]
  /** A game command from the companion page (orders, handovers). */
  command: [cmd: string]
}>()

type TabType = SheetTabId

type TabDefinition = {
  id: TabType
  icon: string
  label: string
  shortLabel: string
  count: string
  alert?: boolean
}

const activeTab = ref<TabType>('hero')
const subject = ref<'hero' | 'companion'>('hero')

const companion = computed(() => props.sheet?.companion ?? null)
const showCompanion = computed(() => subject.value === 'companion' && !!companion.value)

watch(
  () => [props.open, props.initialTab] as const,
  ([open]) => {
    if (!open) return
    subject.value = props.initialSubject === 'companion' && companion.value ? 'companion' : 'hero'
    if (props.initialTab) activeTab.value = props.initialTab
  },
  { immediate: true },
)

function selectSubject(next: 'hero' | 'companion'): void {
  subject.value = next
  // The companion page has no status tab, and animals / monsters have no equipment tab.
  const missingOnCompanion = activeTab.value === 'ailments'
    || (activeTab.value === 'equipment' && !companionCanEquip.value)
  if (next === 'companion' && missingOnCompanion) {
    activeTab.value = 'hero'
  }
}

/** Only HUMANOID and BEING companions wear gear; the backend sends `can_equip`. */
const companionCanEquip = computed(() => companion.value?.can_equip !== false)
// The dialog may already show the companion's Equipped tab when the companion changes.
watch([showCompanion, companionCanEquip], () => {
  if (showCompanion.value && !companionCanEquip.value && activeTab.value === 'equipment') {
    activeTab.value = 'hero'
  }
})

/** The companion's items, marked so their context menu offers to take them back. */
const companionItems = computed(() =>
  (companion.value?.inventory ?? []).map((item) => ({ ...item, held_by_companion: true }))
)
const stateChanged = ref(false)

const { activeSkin, skinStyle } = useSheetSkin(() => props.sheet)

const inventoryList = computed(() => props.sheet?.inventory ?? [])
const statusEffects = computed(() => props.sheet?.status_effects ?? [])
const showVitals = computed(() => props.sheet?.rule_enforcement_mode !== 'chat')
const showMana = computed(() => props.sheet?.rule_enforcement_mode === 'rpg')

const equippedCount = computed(() => Object.values(props.sheet?.equipment ?? {}).filter((item) => !!item).length)

const unlockedSpecialCount = computed(() => {
  const unlocked = new Set(props.sheet?.unlocked_actions ?? [])
  return (props.sheet?.special_actions ?? []).filter((a) => unlocked.has(a.id)).length
})

const companionTabs = computed<TabDefinition[]>(() => [
  { id: 'hero', icon: 'ra-double-team', label: 'Companion', shortLabel: 'Profile', count: '' },
  { id: 'inventory', icon: 'ra-ammo-bag', label: 'Inventory', shortLabel: 'Bag', count: `${groupInventoryItems(companionItems.value).length}/24` },
  ...(companionCanEquip.value
    ? [{ id: 'equipment', icon: 'ra-vest', label: 'Equipped', shortLabel: 'Gear', count: `${companionEquippedCount.value}/${EQUIPMENT_SLOT_KEYS.length}` } as TabDefinition]
    : []),
  { id: 'specials', icon: 'ra-crystal-wand', label: 'Abilities', shortLabel: 'Skills', count: String(companion.value?.abilities?.length ?? 0) },
])

const companionEquippedCount = computed(() =>
  Object.values(companion.value?.equipment ?? {}).filter((item) => !!item).length
)

/** The equipment panel's view of the companion: its gear, carried items and attributes. */
const companionEquipmentSheet = computed<EquipmentSheet | null>(() => {
  const c = companion.value
  if (!c) return null
  const stat = (key: string): number => Number(c.stats?.[key] ?? 0)
  return {
    equipment: c.equipment ?? {},
    inventory: c.inventory ?? [],
    strength: stat('strength'),
    dexterity: stat('dexterity'),
    intelligence: stat('intelligence'),
    wisdom: stat('wisdom'),
    charisma: stat('charisma'),
    armor_class: stat('armor_class'),
    rule_enforcement_mode: props.sheet?.rule_enforcement_mode,
  }
})

function companionCommand(cmd: string): void {
  stateChanged.value = true
  emit('command', cmd)
}

const heroTabs = computed<TabDefinition[]>(() => [
  { id: 'hero', icon: 'ra-player', label: 'Hero', shortLabel: 'Hero', count: '' },
  { id: 'inventory', icon: 'ra-ammo-bag', label: 'Inventory', shortLabel: 'Bag', count: `${groupInventoryItems(inventoryList.value).length}/24` },
  { id: 'equipment', icon: 'ra-vest', label: 'Equipped', shortLabel: 'Gear', count: `${equippedCount.value}/${EQUIPMENT_SLOT_KEYS.length}` },
  {
    id: 'ailments',
    icon: 'ra-aura',
    label: 'Ailments & Buffs',
    shortLabel: 'Status',
    count: String(statusEffects.value.length),
    alert: statusEffects.value.length > 0,
  },
  { id: 'specials', icon: 'ra-crystal-wand', label: 'Specials', shortLabel: 'Skills', count: String(unlockedSpecialCount.value) },
])

const tabs = computed(() => (showCompanion.value ? companionTabs.value : heroTabs.value))

/** Header identity and vitals of the page shown (protagonist or companion). */
const header = computed(() => {
  const c = companion.value
  if (showCompanion.value && c) {
    return { name: c.name, role: 'Companion', hp: c.hp ?? 0, maxHp: c.max_hp ?? 0, sta: c.stamina, maxSta: c.max_stamina, mp: c.mana, maxMp: c.max_mana }
  }
  const s = props.sheet
  return { name: s?.name || 'Unnamed', role: s?.role || 'Adventurer', hp: s?.hp ?? 0, maxHp: s?.max_hp ?? 0, sta: s?.stamina, maxSta: s?.max_stamina, mp: s?.mana, maxMp: s?.max_mana }
})
const showStamina = computed(() => !showCompanion.value || !!header.value.maxSta)
const showHeaderMana = computed(() => showMana.value && (!showCompanion.value || !!header.value.maxMp))

const resolveItemSlot = (item: any): string => resolveSheetItemSlot(props.sheet, item)

// The owner of the sheet applies equip/unequip optimistically when it handles the event.
const handleEquip = (name: string, slot?: string) => {
  stateChanged.value = true
  emit('equip', name, slot)
}

const handleInventoryClick = (item: any) => {
  if (timeSkipOf(item)) {
    emit('timeSkip', item)
    return
  }
  if (isReadableItem(item)) {
    emit('readItem', item)
    return
  }
  const itemType = String(item.item_type || '').toUpperCase()
  if (itemType === 'CONTAINER') {
    emit('openContainer', item)
    return
  }
  // A carried switch (e.g. a remote) opens the same state picker as in the scene.
  if (itemType === 'SWITCH') {
    emit('flipSwitch', item)
    return
  }
  if (itemType === 'CONSUMABLE') {
    stateChanged.value = true
    emit('consume', item.name)
    return
  }
  if (isEquippable(item)) {
    const targetSlot = resolveItemSlot(item)
    stateChanged.value = true
    emit('equip', item.name, targetSlot)
    return
  }
  if (hasSwitchConfig(item)) {
    emit('flipSwitch', item)
    return
  }
  // Everything else is looked at, which also fires the item's on_interact triggers.
  emit('inspectItem', item)
}

const handleUnequip = (slot: string) => {
  stateChanged.value = true
  emit('unequip', slot)
}

const onClose = () => {
  if (stateChanged.value) {
    emit('changed')
    stateChanged.value = false
  }
  emit('close')
}

function onKeydown(e: KeyboardEvent): void {
  if (e.key === 'Escape' && props.open && !props.embedded) {
    onClose()
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  // In the hub the page unmounts when the player switches pages: report changes then.
  if (stateChanged.value) emit('changed')
})
</script>

<template>
  <Teleport to="body" :disabled="embedded">
    <Transition name="fade">
      <div
        v-if="open"
        class="fixed inset-0 z-[150] bg-slate-950/90 backdrop-blur-md flex"
        :class="{ 'tw-embedded': embedded }"
        @click.self="!embedded && onClose()"
      >
        <div
          v-if="sheet"
          class="tw-skin tw-dialog sheet-fullscreen w-full h-full flex flex-col relative animate-sheet-in overflow-hidden"
          :data-skin="activeSkin"
          :style="skinStyle"
          role="dialog"
          aria-modal="true"
          :aria-label="`Character sheet: ${sheet.name || 'Unnamed'}`"
        >
          <!-- TOP HEADER: Identity & Vitals -->
          <div class="tw-dialog-header shrink-0 p-3 sm:p-4 md:p-5">
            <div class="sheet-inner flex flex-col gap-2.5 sm:gap-3">
            <div class="flex items-center justify-between gap-2.5 sm:gap-3">
              <button
                type="button"
                class="min-w-0 text-left"
                title="View hero profile"
                @click="activeTab = 'hero'"
              >
                <span class="min-w-0 flex flex-col">
                  <span class="flex items-center gap-1.5 sm:gap-2 flex-wrap">
                    <span class="tw-dialog-title text-base sm:text-xl md:text-2xl truncate">
                      {{ header.name }}
                    </span>
                    <span v-if="sheet.adventure_version && !showCompanion" class="tw-dialog-chip">v{{ sheet.adventure_version }}</span>
                  </span>
                  <span class="tw-dialog-eyebrow text-[11px] sm:text-xs mt-0.5 truncate">
                    {{ header.role }}
                  </span>
                </span>
              </button>

              <!-- Protagonist / companion switch -->
              <div v-if="companion" class="flex items-center gap-1 shrink-0" role="tablist" aria-label="Party member">
                <button
                  type="button"
                  role="tab"
                  :aria-selected="!showCompanion"
                  class="tw-tab !flex-none !px-2 sm:!px-3"
                  :class="{ 'tw-tab--active': !showCompanion }"
                  @click="selectSubject('hero')"
                >
                  <i class="ra ra-player text-xs sm:text-sm"></i>
                  <span class="truncate max-w-[12rem]">{{ sheet.name || 'Hero' }}</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  :aria-selected="showCompanion"
                  class="tw-tab !flex-none !px-2 sm:!px-3"
                  :class="{ 'tw-tab--active': showCompanion }"
                  @click="selectSubject('companion')"
                >
                  <i class="ra ra-double-team text-xs sm:text-sm"></i>
                  <span class="truncate max-w-[12rem]">{{ companion.name }}</span>
                </button>
              </div>

              <div class="flex items-center gap-3 sm:gap-4 shrink-0">
                <div v-if="showVitals" class="hidden md:block min-w-[240px]">
                  <StatBar label="HP" :value="header.hp" :max="header.maxHp" color="crimson" size="xs" />
                  <StatBar v-if="showStamina" label="STA" :value="header.sta ?? 0" :max="header.maxSta ?? 0" color="emerald" size="xs" />
                  <StatBar v-if="showHeaderMana" label="MP" :value="header.mp ?? 0" :max="header.maxMp ?? 0" color="sapphire" size="xs" />
                </div>

                <button
                  v-if="!embedded"
                  type="button"
                  class="tw-dialog-icon-button p-2 sm:p-2.5"
                  title="Close Character Sheet (Esc)"
                  aria-label="Close"
                  @click="onClose"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4 sm:h-5 sm:w-5" viewBox="0 0 20 20" fill="currentColor">
                    <path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd" />
                  </svg>
                </button>
              </div>
            </div>

            <!-- Mobile Vitals -->
            <div v-if="showVitals" class="md:hidden grid grid-cols-2 sm:grid-cols-3 gap-2">
              <StatBar label="HP" :value="header.hp" :max="header.maxHp" color="crimson" size="xs" />
              <StatBar v-if="showStamina" label="STA" :value="header.sta ?? 0" :max="header.maxSta ?? 0" color="emerald" size="xs" />
              <StatBar v-if="showHeaderMana" label="MP" :value="header.mp ?? 0" :max="header.maxMp ?? 0" color="sapphire" size="xs" />
            </div>
            </div>
          </div>

          <!-- TAB SWITCHER -->
          <div class="tw-dialog-divider shrink-0 px-2.5 sm:px-6 pb-2.5 border-b">
            <div class="sheet-inner flex items-center gap-1 sm:gap-2" role="tablist">
              <button
                v-for="tab in tabs"
                :key="tab.id"
                type="button"
                role="tab"
                :aria-selected="activeTab === tab.id"
                class="tw-tab max-sm:flex-col max-sm:!gap-0.5 max-sm:!text-[0.65rem] max-sm:!tracking-normal !px-1 sm:!px-3"
                :class="{ 'tw-tab--active': activeTab === tab.id }"
                @click="activeTab = tab.id"
              >
                <i :class="['ra text-base', tab.icon]"></i>
                <span class="hidden md:inline truncate">{{ tab.label }}</span>
                <span class="md:hidden truncate">{{ tab.shortLabel }}</span>
                <span v-if="tab.count" class="tw-tab-count hidden sm:inline-block">{{ tab.count }}</span>
                <span v-if="tab.alert" class="tw-tab-dot"></span>
              </button>
            </div>
          </div>

          <!-- TAB CONTENT BODY -->
          <div class="flex-grow overflow-y-auto custom-scrollbar p-3.5 sm:p-6 min-h-0">
            <div class="sheet-inner sheet-body">
            <template v-if="showCompanion && companion">
              <SheetCompanionPanel
                v-if="activeTab === 'hero'"
                :companion="companion"
                @command="(cmd) => { stateChanged = true; emit('command', cmd) }"
              />
              <SheetEquipmentPanel
                v-else-if="activeTab === 'equipment' && companionEquipmentSheet"
                :sheet="companionEquipmentSheet"
                @equip="(name, slot) => companionCommand(slot ? `/companion_equip ${name} | ${slot}` : `/companion_equip ${name}`)"
                @unequip="(slot) => companionCommand(`/companion_unequip ${slot}`)"
                @item-hover="(item, event) => emit('itemHover', item, event)"
                @item-leave="emit('itemLeave')"
              />
              <SheetCompanionAbilities
                v-else-if="activeTab === 'specials'"
                :abilities="companion.abilities ?? []"
                :companion-name="companion.name"
                @command="companionCommand"
              />
              <SheetInventoryPanel
                v-else
                :items="companionItems"
                :is-debug="isDebug"
                :hint="`Right-click or hold an item to take it from ${companion.name}. To hand something over, do the same in your own inventory.`"
                @item-hover="(item, event) => emit('itemHover', item, event)"
                @item-leave="emit('itemLeave')"
                @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
              />
            </template>

            <SheetHeroPanel v-else-if="activeTab === 'hero'" :sheet="sheet" />

            <SheetInventoryPanel
              v-else-if="activeTab === 'inventory'"
              :items="inventoryList"
              :is-debug="isDebug"
              @activate="handleInventoryClick"
              @item-hover="(item, event) => emit('itemHover', item, event)"
              @item-leave="emit('itemLeave')"
              @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
            />

            <SheetEquipmentPanel
              v-else-if="activeTab === 'equipment'"
              :sheet="sheet"
              @equip="handleEquip"
              @unequip="handleUnequip"
              @item-hover="(item, event) => emit('itemHover', item, event)"
              @item-leave="emit('itemLeave')"
              @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
            />

            <SheetStatusPanel v-else-if="activeTab === 'ailments'" :effects="statusEffects" />

            <SheetSpecialsPanel v-else-if="activeTab === 'specials'" :sheet="sheet" :is-debug="isDebug" />
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.3s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
@keyframes sheetIn {
  from { opacity: 0; transform: scale(0.95) translateY(20px); }
  to { opacity: 1; transform: scale(1) translateY(0); }
}
.animate-sheet-in { animation: sheetIn 0.35s cubic-bezier(0.16, 1, 0.3, 1); }
/* Full-screen sheet: no frame; header, tabs and content keep a readable width. */
.sheet-fullscreen { border-width: 0; border-radius: 0; }
.sheet-inner { width: 100%; max-width: 80rem; margin-inline: auto; }
/* The active panel fills the body's height, so short panels (hero) use the whole screen. */
.sheet-body { min-height: 100%; display: flex; flex-direction: column; }
.sheet-body > * { flex: 1 1 auto; }
.custom-scrollbar::-webkit-scrollbar { width: 4px; }
.custom-scrollbar::-webkit-scrollbar-track { background: rgba(0, 0, 0, 0.1); }
.custom-scrollbar::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--tw-panel-ink) 25%, transparent); border-radius: 4px; }
.ra { font-family: 'rpgawesome' !important; display: inline-block; line-height: 1; text-align: center; }
</style>
