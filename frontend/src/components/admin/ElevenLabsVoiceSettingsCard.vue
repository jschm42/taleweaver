<script setup lang="ts">
/** The server-wide ElevenLabs voice parameters; shows only what the chosen models support. */
import { computed } from 'vue'
import { RotateCcw } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiRange from '@/components/ui/UiRange.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import {
  ELEVENLABS_VOICE_DEFAULTS,
  voiceSettingSupport,
  type ElevenLabsVoiceSettings,
} from '@/utils/elevenLabsVoiceSettings'

const settings = defineModel<ElevenLabsVoiceSettings>({ required: true })
const props = defineProps<{ models: string[] }>()

const support = computed(() => voiceSettingSupport(props.models))
const setsCloneStrength = computed({
  get: () => settings.value.clone_strength !== null,
  set: (on: boolean) => { settings.value.clone_strength = on ? 0 : null },
})
const cloneStrength = computed({
  get: () => settings.value.clone_strength ?? 0,
  set: (value: number) => { settings.value.clone_strength = value },
})
const stabilityHint = computed(() => {
  const base = 'Low: more emotion and variation. High: steadier, but more monotonous.'
  return support.value.coarseStability ? `${base} Eleven v3 rounds to 0, 0.5 or 1.` : base
})
</script>

<template>
  <UiCard title="ElevenLabs voice parameters" description="Apply to every ElevenLabs voice, narration and dialogue.">
    <template #actions>
      <UiButton size="sm" :icon="RotateCcw" @click="settings = { ...ELEVENLABS_VOICE_DEFAULTS }">Defaults</UiButton>
    </template>
    <div class="space-y-5">
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <UiField id="admin-eleven-stability" label="Stability" :hint="stabilityHint">
          <UiRange v-model="settings.stability" :max="1" :step="0.05" />
        </UiField>
        <UiField
          id="admin-eleven-similarity"
          label="Similarity"
          hint="How closely the speech follows the original voice."
        >
          <UiRange v-model="settings.similarity_boost" :max="1" :step="0.05" />
        </UiField>
        <template v-if="support.delivery">
          <UiField id="admin-eleven-style" label="Style" hint="Exaggerates the voice's own style. Not used by Eleven v3 and v4.">
            <UiRange v-model="settings.style" :max="1" :step="0.05" />
          </UiField>
          <UiField id="admin-eleven-speed" label="Speed" hint="How fast the voice speaks. Not used by Eleven v3 and v4.">
            <UiRange v-model="settings.speed" :min="0.7" :max="1.2" :step="0.05" />
          </UiField>
        </template>
      </div>
      <UiToggle
        v-if="support.delivery"
        v-model="settings.use_speaker_boost"
        label="Speaker boost"
        description="More similar to the original speaker, slightly slower. Not used by Eleven v3 and v4."
      />
      <template v-if="support.clone">
        <UiToggle
          v-model="setsCloneStrength"
          label="Set clone strength"
          description="Only for professional voice clones on Eleven v4. Off: ElevenLabs decides."
        />
        <UiField
          v-if="setsCloneStrength"
          id="admin-eleven-clone"
          label="Clone strength"
          hint="How closely the voice follows its training recordings. ElevenLabs recommends 0, or 0.5 if that causes problems."
        >
          <UiRange v-model="cloneStrength" :max="1" :step="0.05" class="md:max-w-sm" />
        </UiField>
      </template>
    </div>
  </UiCard>
</template>
