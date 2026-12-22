<script setup lang="ts">
import UiBadge from '@/components/ui/UiBadge.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
</script>

<template>
  <UiNotice tone="warn" title="Experimental feature">
    <template #action>
      <UiBadge tone="warn">Experimental</UiBadge>
    </template>
    TaleClash is an experimental game. Rules, cards, and deck formats may still change, and saved
    decks or duels may be reset in future updates. It is planned to be integrated directly into
    TaleWeaver adventures later, including collectible card loot.
  </UiNotice>
</template>
