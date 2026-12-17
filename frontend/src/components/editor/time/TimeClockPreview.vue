<script setup lang="ts">
import { computed } from 'vue'
import { ArrowRight, Clock, Hourglass } from 'lucide-vue-next'
import { useTimeSettings } from '@/composables/editor/useTimeSettings'
import { clockPreview, isUnitsSystem, type ClockPreview } from '@/utils/timeSettings'

/** What the in-game clock shows at adventure start and after one narrated turn. */
const { form } = useTimeSettings()
const preview = computed(() => clockPreview(form))

const afterOneTurn = computed<ClockPreview>(() => {
  const cfg = form.time_config || {}
  if (isUnitsSystem(form)) {
    const initial = Number(cfg.initial_value ?? 0) || 0
    const step = Number(form.time_per_turn ?? 1) || 1
    const next = Math.round((initial + step) * 1000) / 1000
    return { date: String(cfg.unit_name || '').trim() || 'Blobs', time: String(next), isUnits: true }
  }
  const [hRaw, mRaw] = String(cfg.start_time || '08:00').split(':').map(Number)
  const startTotal = (Number.isNaN(hRaw) ? 8 : hRaw) * 60 + (Number.isNaN(mRaw) ? 0 : mRaw)
  const total = startTotal + Math.max(1, Math.round(Number(form.time_per_turn || 5) || 5))
  const dayOffset = Math.floor(total / 1440)
  const day = Math.max(1, Number(cfg.initial_day ?? 1) || 1) + dayOffset
  const mod = ((total % 1440) + 1440) % 1440
  const hh = Math.floor(mod / 60)
  const mm = mod % 60
  const date = `${String(cfg.day_label || '').trim() || 'Day'} ${day}`
  const time24 = `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
  if (cfg.time_format !== '12h') return { date, time: time24, isUnits: false }
  const time12 = `${String(hh % 12 || 12).padStart(2, '0')}:${String(mm).padStart(2, '0')} ${hh >= 12 ? 'PM' : 'AM'}`
  return { date, time: time12, isUnits: false }
})
</script>

<template>
  <div class="flex flex-wrap items-center justify-between gap-4">
    <div>
      <p class="wb-label">Clock preview</p>
      <p class="wb-hint">How the HUD clock starts and how far one narrated turn moves it.</p>
    </div>
    <div class="flex flex-wrap items-center gap-2" aria-live="polite">
      <div class="flex items-center gap-2.5 rounded-md border border-wb-line bg-wb-raised px-3 py-1.5">
        <component :is="preview.isUnits ? Hourglass : Clock" class="h-4 w-4 shrink-0 text-wb-muted" aria-hidden="true" />
        <div class="flex flex-col items-end">
          <span class="wb-hint">{{ preview.date }}</span>
          <span class="wb-mono tabular-nums text-wb-strong">{{ preview.time }}</span>
        </div>
      </div>
      <ArrowRight class="h-4 w-4 shrink-0 text-wb-muted" aria-hidden="true" />
      <div class="flex items-center gap-2.5 rounded-md border border-wb-line bg-wb-raised px-3 py-1.5">
        <div class="flex flex-col items-end">
          <span class="wb-hint">After 1 turn ({{ afterOneTurn.date }})</span>
          <span class="wb-mono tabular-nums text-wb-strong">{{ afterOneTurn.time }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
