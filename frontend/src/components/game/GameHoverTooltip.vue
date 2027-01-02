<script setup lang="ts">
import { computed } from 'vue'
import StatBar from '@/components/game/StatBar.vue'
import NpcHoverPoster from '@/components/game/NpcHoverPoster.vue'
import { getImageUrl, getItemIcon, hasRenderableImagePath } from '@/utils/game_icons'
import { hasNonZero } from '@/services/hoverEntityService'
import { formatStackFull } from '@/components/game/sheet/itemStack'
import { formatResourceFull, isResourceEmpty } from '@/components/game/sheet/itemResource'
import { formatEntityRefs } from '@/utils/entityRefs'
import { DoorClosed, DoorClosedLocked } from 'lucide-vue-next'

const props = defineProps<{
  hoveredEntity: any
  tooltipStyle: Record<string, string | number>
  tooltipImageFailed: boolean
  showsMechanics: boolean
  isConsumableHover: boolean
  ruleMode?: string | null
}>()

const emit = defineEmits<{
  (e: 'image-error'): void
}>()

const handleImageError = () => {
  emit('image-error')
}

const hasHeroImage = computed(() =>
  hasRenderableImagePath(props.hoveredEntity?.image_url) && !props.tooltipImageFailed,
)

const isWeapon = computed(() => {
  const entity = props.hoveredEntity
  if (!entity) return false
  if (String(entity.item_type || '').toUpperCase() === 'WEAPON') return true
  if (typeof entity.damage_dice === 'string' && entity.damage_dice.trim()) return true
  if (entity.slot && String(entity.slot).toLowerCase().includes('mainhand')) return true
  return false
})

const weaponCostLabel = computed(() => {
  const entity = props.hoveredEntity
  if (!entity) return ''
  const type = String(entity.weapon_cost_type || '').toLowerCase()
  const value = Number(entity.weapon_cost_value)
  if (!type || !Number.isFinite(value) || value <= 0) return ''
  const tag = type === 'mana' ? 'MP' : 'STA'
  return `${value} ${tag}`
})

const hasWeaponDetails = computed(() => {
  const entity = props.hoveredEntity
  if (!entity || !isWeapon.value) return false
  if (typeof entity.damage_dice === 'string' && entity.damage_dice.trim()) return true
  if (weaponCostLabel.value) return true
  return false
})

const resourceLabel = computed(() => formatResourceFull(props.hoveredEntity))
const stackLabel = computed(() => formatStackFull(props.hoveredEntity))
const resourceEmpty = computed(() => isResourceEmpty(props.hoveredEntity))

const hasObjectDetails = computed(() => {
  const entity = props.hoveredEntity
  if (!entity) return false
  if (entity.slot) return true
  if (resourceLabel.value || stackLabel.value) return true
  if (hasWeaponDetails.value) return true

  if (props.isConsumableHover) {
    if (hasNonZero(entity.hp_change)) return true
    if (hasNonZero(entity.mana_change)) return true
    if (hasNonZero(entity.stamina_change)) return true
  }

  if (props.showsMechanics) {
    if (hasNonZero(entity.stat_modifier_strength)) return true
    if (hasNonZero(entity.stat_modifier_dexterity)) return true
    if (hasNonZero(entity.stat_modifier_intelligence)) return true
    if (hasNonZero(entity.stat_modifier_wisdom)) return true
    if (hasNonZero(entity.stat_modifier_charisma)) return true
    if (hasNonZero(entity.stat_modifier_armor_class)) return true
  }

  return false
})

const entityTypeUpper = computed(() =>
  String(props.hoveredEntity?.entity_type || '').toUpperCase()
)
const isExit = computed(() => entityTypeUpper.value === 'EXIT')
const isNpc = computed(() => entityTypeUpper.value === 'NPC')
const isScene = computed(() => entityTypeUpper.value === 'SCENE')

const headerPaddingClass = computed(() => isExit.value ? 'px-3 pt-2' : 'p-3.5')
const bodyPaddingClass = computed(() => isExit.value ? 'px-3 pb-2' : 'px-3.5')
const detailsPaddingClass = computed(() => isExit.value ? 'px-3 pb-2' : 'mt-1 px-3.5 pb-3.5')
const headerLabelClass = computed(() => isExit.value ? 'text-[11px]' : 'text-sm')
const bodyTextClass = computed(() => isExit.value ? 'text-[13px] mb-2' : 'text-xs mb-2')

const badgeBorderClass = computed(() => {
  if (isScene.value) return 'border-indigo-500/50 text-indigo-400'
  if (isExit.value) return 'border-cyan-500/50 text-cyan-300'
  return 'border-amber-500/50 text-amber-400'
})

const entityTypeLabel = computed(() => props.hoveredEntity?.entity_type || 'OBJECT')
const entityName = computed(() => props.hoveredEntity?.name || '')
const entityDescription = computed(() => props.hoveredEntity?.description || '')
const isEntityLocked = computed(() => !!props.hoveredEntity?.is_locked)
</script>

<template>
  <Teleport to="body">
    <Transition name="tooltip">
      <div
        v-if="props.hoveredEntity"
        class="fixed z-[999] pointer-events-none"
        :style="props.tooltipStyle"
      >
        <!-- NPC with portrait: 2:3 poster card -->
        <div
          v-if="isNpc && hasHeroImage"
          class="w-full max-w-full max-h-[inherit] bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl overflow-hidden animate-tooltip-in"
        >
          <NpcHoverPoster :entity="props.hoveredEntity" :rule-mode="props.ruleMode" @image-error="handleImageError" />
        </div>

        <div
          v-else
          class="w-full max-w-full bg-slate-900/95 border border-slate-700 rounded-2xl shadow-2xl backdrop-blur-xl overflow-hidden flex flex-col animate-tooltip-in"
          :class="isNpc ? 'min-h-[22rem]' : 'min-h-0'"
        >

          <!-- Image -->
          <div v-if="hasHeroImage" :class="['w-full relative shrink-0 overflow-hidden', isNpc ? 'h-72' : 'h-36 border-b border-slate-800/80 bg-slate-950']">
            <div
              v-if="props.hoveredEntity.entity_type?.toUpperCase() === 'NPC' && (props.hoveredEntity.is_defeated || props.hoveredEntity.hp === 0)"
              class="absolute -right-8 top-3 bg-red-600 text-white text-[10px] font-black uppercase tracking-[0.12em] py-1 w-28 text-center rotate-45 shadow-lg z-20"
            >
              Defeated
            </div>
            <img :src="getImageUrl(props.hoveredEntity.image_url)" :class="['absolute inset-0 w-full h-full object-cover', isNpc ? 'object-top' : 'object-center']" @error="handleImageError" />
            <div v-if="isNpc" class="absolute inset-0 bg-gradient-to-t from-slate-900 via-slate-900/20 to-transparent"></div>
            <div v-if="isNpc" class="tooltip-image-fray absolute left-0 right-0 bottom-0 h-12"></div>
          </div>
          <div v-else :class="['w-full relative bg-slate-950 flex items-center justify-center shrink-0', isExit ? 'h-28' : 'h-20']">
            <div
              v-if="isNpc && (props.hoveredEntity.is_defeated || props.hoveredEntity.hp === 0)"
              class="absolute -right-8 top-2 bg-red-600 text-white text-[9px] font-black uppercase tracking-[0.12em] py-0.5 w-24 text-center rotate-45 shadow-lg z-20"
            >
              Defeated
            </div>
            
            <svg width="0" height="0" class="absolute">
              <defs>
                <linearGradient id="exit-tooltip-unlocked-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stop-color="#06b6d4" />
                  <stop offset="100%" stop-color="#3b82f6" />
                </linearGradient>
                <linearGradient id="exit-tooltip-locked-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stop-color="#f43f5e" />
                  <stop offset="100%" stop-color="#ec4899" />
                </linearGradient>
              </defs>
            </svg>

            <template v-if="isExit">
              <DoorClosedLocked v-if="isEntityLocked" class="w-10 h-10 overflow-visible drop-shadow-[0_2px_8px_rgba(244,63,94,0.35)]" style="stroke: url(#exit-tooltip-locked-gradient); stroke-width: 2.25;" />
              <DoorClosed v-else class="w-10 h-10 overflow-visible drop-shadow-[0_2px_8px_rgba(6,182,212,0.35)]" style="stroke: url(#exit-tooltip-unlocked-gradient); stroke-width: 2.25;" />
            </template>
            <i
              v-else
              :class="[
                'ra text-4xl',
                props.hoveredEntity.icon || (isNpc ? 'ra-player text-cyan-400/80' : getItemIcon(props.hoveredEntity.item_type || 'PICKABLE') + ' text-amber-400/80')
              ]"
            ></i>
            <div class="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(148,163,184,0.12),transparent_65%)]"></div>
          </div>

          <!-- NPC: two-column layout below image -->
          <template v-if="props.hoveredEntity.entity_type?.toUpperCase() === 'NPC'">
            <div :class="['min-h-0 overflow-y-auto', hasHeroImage ? 'tooltip-content-overlap' : '']">
              <div class="flex gap-0 min-h-0">
                <!-- Left: Name + Type + Stats -->
                <div class="flex flex-col p-3 gap-2 w-[52%] shrink-0">
                  <div class="text-xs font-black text-white uppercase tracking-wider leading-tight tooltip-readable-text">{{ props.hoveredEntity.name }}</div>
                  <div class="flex flex-col gap-1">
                    <StatBar v-if="props.hoveredEntity.hp != null" label="HP" :value="Number(props.hoveredEntity.hp)" :max="Number(props.hoveredEntity.max_hp || 100)" color="crimson" size="sm" />
                    <StatBar v-if="props.hoveredEntity.stamina != null" label="STA" :value="Number(props.hoveredEntity.stamina)" :max="Number(props.hoveredEntity.max_stamina || 100)" color="emerald" size="sm" />
                    <StatBar v-if="props.hoveredEntity.mana != null && props.ruleMode === 'rpg'" label="MP" :value="Number(props.hoveredEntity.mana)" :max="Number(props.hoveredEntity.max_mana || 100)" color="sapphire" size="sm" />
                  </div>
                  <!-- Possessions -->
                  <div v-if="Array.isArray(props.hoveredEntity.inventory) && props.hoveredEntity.inventory.length > 0" class="pt-1 border-t border-slate-800">
                    <div class="text-xxs font-black uppercase tracking-widest text-slate-500 mb-1">Items</div>
                    <div class="flex flex-wrap gap-1">
                      <div
                        v-for="(item, iidx) in props.hoveredEntity.inventory.slice(0, 4)"
                        :key="item?.id || iidx"
                        class="px-1.5 py-0.5 rounded bg-slate-950/60 border border-slate-800 text-xxs text-slate-300 flex items-center gap-1"
                      >
                        <i :class="['ra text-[10px]', getItemIcon(typeof item === 'object' ? item?.item_type || 'PICKABLE' : 'PICKABLE'), 'text-amber-500/60']"></i>
                        {{ typeof item === 'object' ? item?.name : item }}
                      </div>
                      <div v-if="props.hoveredEntity.inventory.length > 4" class="text-xxs text-slate-600 self-center">+{{ props.hoveredEntity.inventory.length - 4 }}</div>
                    </div>
                  </div>
                </div>
                <!-- Right: Description -->
                <div class="p-3 flex-1 min-w-0">
                  <p class="text-[13px] text-slate-400 leading-relaxed italic whitespace-pre-wrap break-words tooltip-readable-text line-clamp-6" v-html="formatEntityRefs(props.hoveredEntity.teaser || props.hoveredEntity.description)"></p>
                </div>
              </div>
            </div>
          </template>

          <!-- Non-NPC: original single-column layout -->
          <template v-else>
          <div :class="['min-h-0 overflow-y-auto', (hasHeroImage && isNpc) ? 'tooltip-content-overlap' : '']">
            <div :class="['flex items-center justify-between mb-1', headerPaddingClass, hasHeroImage && !isNpc ? 'pt-3' : '']">
              <span :class="['font-bold text-white uppercase tracking-wider', headerLabelClass]">{{ entityName }}</span>
              <span
                class="text-xxs px-1.5 py-0.5 rounded border font-mono uppercase"
                :class="badgeBorderClass"
              >
                {{ entityTypeLabel }}
              </span>
            </div>

            <div v-if="entityDescription" :class="bodyPaddingClass">
              <p :class="['text-slate-300 leading-relaxed italic whitespace-pre-wrap break-words tooltip-readable-text line-clamp-6', bodyTextClass]"
                 v-html="formatEntityRefs(entityDescription)"></p>

              <p v-if="isExit && props.hoveredEntity.closed" class="border-t border-slate-800 pt-2 mt-2 text-[11px] uppercase tracking-widest text-amber-300 font-bold">
                {{ props.hoveredEntity.closed }}
              </p>
              <div v-if="isExit && isEntityLocked" class="border-t border-slate-800 pt-2 mt-2">
                <p class="text-[11px] uppercase tracking-widest text-rose-300 font-bold flex items-center gap-1.5">
                  <i class="ra ra-lock text-rose-400"></i>
                  This exit is locked
                </p>
                <p v-if="props.hoveredEntity.lock_description" class="text-xs text-rose-200/90 italic leading-relaxed whitespace-pre-wrap mt-1" v-html="formatEntityRefs(props.hoveredEntity.lock_description)">
                </p>
              </div>
            </div>

            <div v-if="(props.hoveredEntity.entity_type === 'OBJECT' || props.hoveredEntity.entity_type === 'ITEM') && hasObjectDetails" :class="detailsPaddingClass">
              <div class="grid grid-cols-2 gap-2 text-xxs uppercase font-bold tracking-wider">
                <div v-if="props.hoveredEntity.slot" class="col-span-2 text-slate-400 text-xxs font-bold uppercase tracking-wider flex items-center gap-1.5 pb-1 border-b border-slate-800/60 mb-0.5">
                  <i class="ra ra-vest text-amber-400/80"></i>
                  Equipped: <span class="text-amber-200">{{ props.hoveredEntity.slot.replace('_', ' ') }}</span>
                </div>

                <div
                  v-if="stackLabel"
                  class="col-span-2 flex items-center justify-between px-2 py-1 rounded border bg-slate-800/60 border-white/15 text-slate-200"
                >
                  <span class="flex items-center gap-1.5">
                    <i class="ra ra-gem-pendant text-[11px]"></i>
                    Quantity
                  </span>
                  <span class="font-mono text-xs">{{ stackLabel }}</span>
                </div>

                <div
                  v-if="resourceLabel"
                  class="col-span-2 flex items-center justify-between px-2 py-1 rounded border"
                  :class="resourceEmpty ? 'bg-rose-950/50 border-rose-500/40 text-rose-300' : 'bg-amber-950/30 border-amber-500/30 text-amber-200'"
                >
                  <span class="flex items-center gap-1.5">
                    <i class="ra ra-battery-pack text-[11px]"></i>
                    Resource
                  </span>
                  <span class="font-mono text-xs">{{ resourceLabel }}</span>
                </div>

                <template v-if="hasWeaponDetails">
                  <div v-if="props.hoveredEntity.damage_dice" class="col-span-2 flex items-center justify-between px-2 py-1 rounded bg-rose-950/40 border border-rose-500/30 text-rose-300 shadow-[inset_0_0_6px_rgba(244,63,94,0.15)]">
                    <span class="flex items-center gap-1.5">
                      <i class="ra ra-crossed-swords text-[11px]"></i>
                      Damage Dice
                    </span>
                    <span class="font-mono text-rose-200 text-sm">{{ props.hoveredEntity.damage_dice }}</span>
                  </div>
                  <div v-if="weaponCostLabel" class="col-span-2 flex items-center justify-between px-2 py-1 rounded bg-slate-900/60 border border-slate-700/50 text-slate-300">
                    <span class="flex items-center gap-1.5">
                      <i class="ra ra-lightning-bolt text-[11px]"></i>
                      Attack Cost
                    </span>
                    <span class="font-mono text-slate-100 text-sm">{{ weaponCostLabel }}</span>
                  </div>
                </template>

                <template v-if="props.isConsumableHover">
                  <div v-if="hasNonZero(props.hoveredEntity.hp_change)" class="text-red-400 flex justify-between">
                    <span>HP</span>
                    <span>{{ Number(props.hoveredEntity.hp_change) >= 0 ? '+' : '' }}{{ props.hoveredEntity.hp_change }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.mana_change)" class="text-blue-400 flex justify-between">
                    <span>Mana</span>
                    <span>{{ Number(props.hoveredEntity.mana_change) >= 0 ? '+' : '' }}{{ props.hoveredEntity.mana_change }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stamina_change)" class="text-emerald-400 flex justify-between">
                    <span>Stamina</span>
                    <span>{{ Number(props.hoveredEntity.stamina_change) >= 0 ? '+' : '' }}{{ props.hoveredEntity.stamina_change }}</span>
                  </div>
                </template>

                <template v-if="props.showsMechanics">
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_strength)" class="text-red-400 flex justify-between">
                    <span>STR</span> <span>+{{ props.hoveredEntity.stat_modifier_strength }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_dexterity)" class="text-emerald-400 flex justify-between">
                    <span>DEX</span> <span>+{{ props.hoveredEntity.stat_modifier_dexterity }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_intelligence)" class="text-blue-400 flex justify-between">
                    <span>INT</span> <span>+{{ props.hoveredEntity.stat_modifier_intelligence }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_wisdom)" class="text-purple-400 flex justify-between">
                    <span>WIS</span> <span>+{{ props.hoveredEntity.stat_modifier_wisdom }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_charisma)" class="text-pink-400 flex justify-between">
                    <span>CHA</span> <span>+{{ props.hoveredEntity.stat_modifier_charisma }}</span>
                  </div>
                  <div v-if="hasNonZero(props.hoveredEntity.stat_modifier_armor_class)" class="text-amber-400 flex justify-between">
                    <span>AC</span> <span>+{{ props.hoveredEntity.stat_modifier_armor_class }}</span>
                  </div>
                </template>
              </div>
            </div>
          </div>
          </template>

        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.tooltip-enter-active,
.tooltip-leave-active {
  transition: opacity 260ms ease, transform 360ms cubic-bezier(0.22, 1, 0.36, 1);
  will-change: opacity, transform;
}

.tooltip-enter-from,
.tooltip-leave-to {
  opacity: 0;
  transform: translateY(8px) scale(0.975);
}

.tooltip-enter-to,
.tooltip-leave-from {
  opacity: 1;
  transform: translateY(0) scale(1);
}

.animate-tooltip-in {
  animation: toolTipIn 360ms cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes toolTipIn {
  from { opacity: 0; transform: translateY(12px) scale(0.965); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.tooltip-content-overlap {
  margin-top: -4.5rem;
  position: relative;
  z-index: 10;
  background: linear-gradient(
    to bottom,
    rgba(2, 6, 23, 0.04) 0%,
    rgba(2, 6, 23, 0.18) 18%,
    rgba(2, 6, 23, 0.5) 42%,
    rgba(15, 23, 42, 0.86) 70%,
    rgba(15, 23, 42, 0.98) 100%
  );
}

.tooltip-image-fray {
  pointer-events: none;
  background:
    radial-gradient(140% 90% at 50% 0%, rgba(15, 23, 42, 0.18) 0%, rgba(15, 23, 42, 0.65) 52%, rgba(15, 23, 42, 0.96) 100%),
    linear-gradient(to bottom, rgba(148, 163, 184, 0.2) 0%, rgba(148, 163, 184, 0) 45%);
  filter: blur(1.35px);
}
.tooltip-readable-text {
  text-shadow: 0 2px 4px rgba(2, 6, 23, 0.98), 0 0 12px rgba(15, 23, 42, 0.65);
}
</style>
