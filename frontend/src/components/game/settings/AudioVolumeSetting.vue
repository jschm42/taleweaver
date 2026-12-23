<script setup lang="ts">
import {
  AUDIO_DEFAULT_VOLUME,
  audioMuted,
  audioVolume,
  setAudioVolume,
  setSfxVolume,
  sfxMuted,
  sfxVolume,
} from '@/store/audioPreferences'
import { musicDisabled } from '@/store/musicPolicy'
import VolumeSettingCard from './VolumeSettingCard.vue'

const defaultPercent = Math.round(AUDIO_DEFAULT_VOLUME * 100)
</script>

<template>
  <VolumeSettingCard
    v-model:muted="audioMuted"
    title="Music volume"
    description="Background music and script audio, relative to the voices (speech always plays at 100%)."
    :hint="`Applies immediately and is remembered in this browser. Default: ${defaultPercent}%, about half as loud as the voices. Also used for the audio preview in the library.`"
    :volume="audioVolume"
    @volume="setAudioVolume"
  >
    <p v-if="musicDisabled" class="mt-3 text-xs text-amber-300">
      Music is switched off in your profile (or by the server's reduced effects), so no background audio plays.
    </p>
  </VolumeSettingCard>
  <VolumeSettingCard
    v-model:muted="sfxMuted"
    title="Sound effects"
    description="Hits, spells and dice in fights and Talewyrd duels."
    :hint="`Independent of the music. Remembered in this browser. Default: ${defaultPercent}%.`"
    :volume="sfxVolume"
    @volume="setSfxVolume"
  />
</template>
