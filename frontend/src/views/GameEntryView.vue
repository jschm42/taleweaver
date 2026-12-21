<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import AiNotice from '@/components/portal/AiNotice.vue'
import { authState } from '@/store/auth'
import { confirmAiNotice, isAiNoticeConfirmed } from '@/store/aiNotice'
import GameView from '@/views/GameView.vue'

/**
 * Entry of every game, new, continued or opened by link. The game view only mounts once the
 * player has confirmed the AI notice, so no narration or speech starts before that.
 */
defineProps<{ id: string }>()

const router = useRouter()
const userId = computed(() => authState.user?.id ?? '')
</script>

<template>
  <template v-if="userId">
    <GameView v-if="isAiNoticeConfirmed(userId)" :id="id" />
    <AiNotice v-else @confirm="confirmAiNotice(userId)" @back="router.push({ name: 'portal' })" />
  </template>
</template>
