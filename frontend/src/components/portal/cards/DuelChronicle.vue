<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { PanelRightClose, PanelRightOpen, Send, Volume2 } from 'lucide-vue-next'
import { useToast } from '@/composables/useToast'
import { configState } from '@/store/config'
import type { DuelLogEntry } from '@/types/cards'
import { parseBanterDisplay } from '@/utils/banterDisplay'
import { remarkSpeaker, speakDuelLine, type DuelSpeaker } from '@/utils/duelSpeech'

/** The duel's log with the remark field; collapses to a narrow rail to give the board more room. */
const props = defineProps<{
  collapsed: boolean
  entries: DuelLogEntry[]
  opponentName: string
  opponentVoice?: string | null
  busy: boolean
}>()

const emit = defineEmits<{
  toggle: []
  remark: [message: string]
}>()

const toast = useToast()
const remarkInput = ref('')
const logScroller = ref<HTMLElement | null>(null)

async function scrollToEnd(): Promise<void> {
  await nextTick()
  if (logScroller.value) logScroller.value.scrollTop = logScroller.value.scrollHeight
}

onMounted(scrollToEnd)
watch(() => [props.entries.length, props.collapsed], scrollToEnd)

/** Who says an entry in quotes; null for plain events. */
function speakerOf(entry: DuelLogEntry): DuelSpeaker | null {
  if (entry.kind === 'fighter_remark') return remarkSpeaker(entry)
  return entry.kind === 'banter' ? { name: props.opponentName, voice: props.opponentVoice } : null
}

function speakLine(entry: DuelLogEntry): void {
  const speaker = speakerOf(entry)
  if (!speaker) return
  if (!configState.isTtsEnabled) {
    toast.info('Speech (TTS) is disabled in Admin console → Speech.')
    return
  }
  speakDuelLine(entry.text, speaker)
}

function submitRemark(): void {
  const text = remarkInput.value.trim()
  if (!text || props.busy) return
  remarkInput.value = ''
  emit('remark', text)
}
</script>

<template>
  <aside
    v-if="!collapsed"
    class="tw-duel-chronicle p-3 flex flex-col min-h-[260px] max-h-full overflow-hidden"
  >
    <div class="flex items-center justify-between mb-2">
      <span class="tw-duel-label text-xs font-bold">Chronicle</span>
      <button
        type="button"
        class="rounded-md p-1 opacity-70 hover:opacity-100"
        aria-label="Collapse chronicle"
        aria-expanded="true"
        title="Collapse chronicle"
        @click="emit('toggle')"
      >
        <PanelRightClose class="w-4 h-4" aria-hidden="true" />
      </button>
    </div>
    <div ref="logScroller" class="flex-1 overflow-y-auto space-y-1.5 pr-1 text-xs">
      <div
        v-for="(entry, idx) in entries"
        :key="idx"
        class="tw-duel-entry px-2 py-1 leading-snug"
        :class="[
          entry.kind === 'banter'
            ? 'tw-duel-tone-gold italic'
            : entry.kind === 'remark'
              ? 'tw-duel-tone-info'
              : entry.kind === 'fighter_remark'
                ? 'tw-duel-tone-magic italic'
                : 'tw-duel-entry--event',
        ]"
      >
        <span class="mr-1 opacity-60">R{{ entry.round_number }}</span>
        <template v-if="speakerOf(entry)">
          <strong v-if="entry.kind === 'fighter_remark'" class="mr-1 not-italic">{{ entry.meta.name }}:</strong>
          <span
            v-for="tag in parseBanterDisplay(entry.text).tags"
            :key="tag"
            class="inline-block mr-1 text-[10px] not-italic opacity-75"
          >
            {{ tag }}
          </span>
          <span>{{ parseBanterDisplay(entry.text).text }}</span>
          <button
            v-if="configState.isTtsEnabled"
            type="button"
            class="ml-1.5 inline-flex align-middle opacity-75 hover:opacity-100"
            :aria-label="`Speak the remark of ${speakerOf(entry)?.name}`"
            @click="speakLine(entry)"
          >
            <Volume2 class="w-3 h-3" />
          </button>
        </template>
        <span v-else>{{ entry.text }}</span>
      </div>
    </div>
    <form class="mt-2 flex gap-1.5" @submit.prevent="submitRemark">
      <input
        v-model="remarkInput"
        type="text"
        maxlength="240"
        placeholder="Say something to your opponent..."
        class="flex-1 min-w-0 tw-duel-field px-2.5 py-1.5 text-xs"
      />
      <button
        type="submit"
        class="tw-duel-button tw-duel-tone-gold px-2.5 py-1.5"
        :disabled="!remarkInput.trim() || busy"
        aria-label="Send remark"
      >
        <Send class="w-3.5 h-3.5" />
      </button>
    </form>
  </aside>
  <button
    v-else
    type="button"
    class="tw-duel-chronicle p-2 flex md:flex-col items-center gap-2"
    aria-label="Expand chronicle"
    aria-expanded="false"
    title="Expand chronicle"
    @click="emit('toggle')"
  >
    <PanelRightOpen class="w-4 h-4" aria-hidden="true" />
    <span class="tw-duel-label text-xs font-bold md:[writing-mode:vertical-rl]">Chronicle</span>
  </button>
</template>
