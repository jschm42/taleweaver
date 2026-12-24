<script setup lang="ts">
/** Music tab: music and sound-effects volume plus the player's own music. */
import AudioVolumeSetting from './AudioVolumeSetting.vue'
import PlayerMusicSetting from './PlayerMusicSetting.vue'
</script>

<template>
  <div class="flex flex-col gap-4">
    <p class="text-xs leading-relaxed text-slate-400">
      Background music, sound effects and your own player music. Both volumes are relative to the voices and
      remembered in this browser; your own music applies to all your adventures.
    </p>
    <AudioVolumeSetting />
    <PlayerMusicSetting />
  </div>
</template>
