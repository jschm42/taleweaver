<script setup lang="ts">
import { ref, watch } from 'vue'
import { Music, Volume2, VolumeX } from 'lucide-vue-next'
import { configState } from '@/store/config'
import {
  effectiveTtsSlotConfig,
  type AutoSpeakSettings,
  type TtsSlotConfig,
  type TtsSlotName,
  type TtsSlotOverrides,
} from '@/types/tts'
import AutoSpeakChannelTable from './AutoSpeakChannelTable.vue'
import SettingCard from './SettingCard.vue'
import SettingToggle from './SettingToggle.vue'
import SettingsSection from './SettingsSection.vue'
import TtsSlotSettings from './TtsSlotSettings.vue'
import AudioVolumeSetting from './AudioVolumeSetting.vue'
import PlayerMusicSetting from './PlayerMusicSetting.vue'

const autoSpeech = defineModel<boolean>('autoSpeech', { required: true })
const autoSpeakSettings = defineModel<AutoSpeakSettings>('autoSpeakSettings', { required: true })
/** The session's own speech setups; a missing slot uses the administrator's setup. */
const ttsSlots = defineModel<TtsSlotOverrides>('ttsSlots', { required: true })

const props = defineProps<{
  ttsAvailable: boolean
}>()

const TTS_SECTION_DESCRIPTION =
  'Let the Game Master and the characters speak: new story passages are converted to speech as they arrive. ' +
  'The Game Master reads the narration; spoken lines of the protagonist and NPCs use the dialogue setup.'
const MUSIC_SECTION_DESCRIPTION =
  'Background music, sound effects and your own player music. Both volumes are relative to the voices and remembered in this browser.'

// The forms edit their own copy; the admin defaults are the starting point of an untouched slot.
const narrationConfig = ref<TtsSlotConfig>(
  effectiveTtsSlotConfig(configState.ttsSlotDefaults.narration, ttsSlots.value.narration),
)
const dialogueConfig = ref<TtsSlotConfig>(
  effectiveTtsSlotConfig(configState.ttsSlotDefaults.dialogue, ttsSlots.value.dialogue),
)

// Every edit is the session's own setup for that slot.
let resetting = false
watch(
  narrationConfig,
  (value) => {
    if (resetting) return
    ttsSlots.value = { ...ttsSlots.value, narration: { ...value } }
  },
  { deep: true, flush: 'sync' },
)
watch(
  dialogueConfig,
  (value) => {
    if (resetting) return
    ttsSlots.value = { ...ttsSlots.value, dialogue: { ...value } }
  },
  { deep: true, flush: 'sync' },
)

function resetSlot(slot: TtsSlotName): void {
  const next = { ...ttsSlots.value }
  delete next[slot]
  ttsSlots.value = next
  resetting = true
  if (slot === 'narration') {
    narrationConfig.value = effectiveTtsSlotConfig(configState.ttsSlotDefaults.narration)
  } else {
    dialogueConfig.value = effectiveTtsSlotConfig(configState.ttsSlotDefaults.dialogue)
  }
  resetting = false
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <SettingsSection title="Text to Speech" :description="TTS_SECTION_DESCRIPTION" :icon="Volume2">
      <div
        v-if="!props.ttsAvailable"
        class="flex items-start gap-3 rounded-2xl border border-slate-700/60 bg-slate-900/60 p-4 text-xs leading-relaxed text-slate-400"
      >
        <VolumeX class="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
        <span>
          Speech output is not available. An administrator has to enable and configure a text-to-speech provider in
          the system settings first.
        </span>
      </div>

      <template v-else>
        <SettingCard
          title="Auto-Speak"
          badge="Audio"
          badge-tone="blue"
          description="Master switch: automatically read new story passages aloud."
          hint="Only passages that arrive after you enable this are spoken, so your existing log is not replayed. Some browsers block audio until you have interacted with the page once. Speech pauses automatically during combat."
        >
          <template #control>
            <SettingToggle v-model="autoSpeech" label="Auto-Speak" />
          </template>
        </SettingCard>

        <div v-if="autoSpeech" class="flex flex-col gap-2">
          <p class="px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Read aloud</p>
          <AutoSpeakChannelTable v-model="autoSpeakSettings" />
        </div>

        <div class="flex flex-col gap-2">
          <div class="px-1">
            <p class="text-[10px] font-black uppercase tracking-widest text-slate-500">Speech voices</p>
            <p class="mt-1 text-[11px] leading-relaxed text-slate-400">
              The administrator sets the defaults. A change here applies to this session; server API keys and the speech
              server URL stay server-wide.
            </p>
          </div>
          <TtsSlotSettings
            v-model="narrationConfig"
            slot-name="narration"
            :providers="configState.ttsProviders"
            :override="Boolean(ttsSlots.narration)"
            @reset="resetSlot('narration')"
          />
          <TtsSlotSettings
            v-model="dialogueConfig"
            slot-name="dialogue"
            :providers="configState.ttsProviders"
            :override="Boolean(ttsSlots.dialogue)"
            @reset="resetSlot('dialogue')"
          />
        </div>
      </template>
    </SettingsSection>

    <SettingsSection title="Music" :description="MUSIC_SECTION_DESCRIPTION" :icon="Music">
      <AudioVolumeSetting />
      <PlayerMusicSetting />
    </SettingsSection>
  </div>
</template>
