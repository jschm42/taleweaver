<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Download,
  MessageCircle,
  MoreVertical,
  Palette,
  Pencil,
  RefreshCw,
  Send,
  Trash2,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-vue-next'
import type { CharacterChat, CharacterChatMember, CharacterChatMessage } from '@/types/characterChat'
import { SKINS, type SkinId } from '@/skins/skinRegistry'
import { characterChatService } from '@/services/characterChatService'
import { audioService } from '@/services/audioService'
import { useCharacterLibrary } from '@/composables/useCharacterLibrary'
import { useConfirm, usePrompt } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { usePhoneLayout } from '@/composables/useViewport'
import { saveChatSkin } from '@/utils/characterInitials'
import ChatBubble from '@/components/character-chat/ChatBubble.vue'
import ChatCastStrip from '@/components/character-chat/ChatCastStrip.vue'
import EditCastModal from '@/components/character-chat/EditCastModal.vue'

const props = defineProps<{ chatId: string }>()

const router = useRouter()
const confirm = useConfirm()
const prompt = usePrompt()
const toast = useToast()
const isPhone = usePhoneLayout()
const library = useCharacterLibrary()

const chat = ref<CharacterChat | null>(null)
const messages = ref<CharacterChatMessage[]>([])
const hasMore = ref(false)
const loading = ref(true)
const loadingOlder = ref(false)
const sending = ref(false)
const lastError = ref('')
const draftInput = ref('')
const autoRead = ref(false)
const castModalOpen = ref(false)
const savingCast = ref(false)
const skinMenuOpen = ref(false)
const moreMenuOpen = ref(false)

interface StreamingBubble {
  turn_index: number
  speaker_id: string
  speaker_name: string
  text: string
}
const streamingBubbles = ref<StreamingBubble[]>([])
const feedEl = ref<HTMLElement | null>(null)

const membersById = computed(() => {
  const map = new Map<string, CharacterChatMember>()
  for (const m of chat.value?.members ?? []) {
    map.set(m.character_id, m)
  }
  return map
})

const isGroup = computed(() => (chat.value?.members.length ?? 0) >= 2)
const canRetry = computed(
  () => !sending.value && (Boolean(lastError.value) || messages.value.length > 0),
)
const activeSpeakerLabel = computed(() => {
  const pcId = chat.value?.player_character_id
  if (!pcId) return 'Gamer'
  const found = library.characters.value.find((c) => c.id === pcId)
  return found?.sheet.name || 'Character'
})

function scrollToBottom(): void {
  void nextTick(() => {
    if (feedEl.value) {
      feedEl.value.scrollTop = feedEl.value.scrollHeight
    }
  })
}

async function loadChat(): Promise<void> {
  loading.value = true
  lastError.value = ''
  try {
    const res = await characterChatService.get(props.chatId, { limit: 50 })
    chat.value = res.chat
    messages.value = res.messages
    hasMore.value = res.has_more
    scrollToBottom()
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Chat not found.')
    void router.push({ name: 'character-chats' })
  } finally {
    loading.value = false
  }
}

async function loadOlder(): Promise<void> {
  if (!hasMore.value || loadingOlder.value || !messages.value.length) return
  loadingOlder.value = true
  const prevHeight = feedEl.value?.scrollHeight ?? 0
  try {
    const res = await characterChatService.get(props.chatId, {
      limit: 50,
      before: messages.value[0].id,
    })
    messages.value = [...res.messages, ...messages.value]
    hasMore.value = res.has_more
    void nextTick(() => {
      if (feedEl.value) {
        feedEl.value.scrollTop = feedEl.value.scrollHeight - prevHeight
      }
    })
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to load older messages.')
  } finally {
    loadingOlder.value = false
  }
}

function onFeedScroll(): void {
  if (!feedEl.value || !hasMore.value || loadingOlder.value) return
  if (feedEl.value.scrollTop < 80) {
    void loadOlder()
  }
}

function speakMessage(msg: CharacterChatMessage, enqueue = false): void {
  if (msg.sender !== 'character' || !msg.text) return
  const member = msg.speaker_id ? membersById.value.get(msg.speaker_id) : undefined
  const npcMetadata = member?.voice
    ? { [msg.speaker_name]: { voice: member.voice } }
    : undefined
  const line = `${msg.speaker_name}: ${msg.text}`
  if (enqueue) {
    void audioService.enqueueSpeak(line, { npcMetadata })
  } else {
    void audioService.speak(line, { npcMetadata })
  }
}

function streamHandlers() {
  return {
    onUserMessage(msg: CharacterChatMessage): void {
      messages.value = [...messages.value, msg]
      scrollToBottom()
    },
    onReplyStart(payload: { turn_index: number; speaker_id: string; speaker_name: string }): void {
      streamingBubbles.value = [
        ...streamingBubbles.value,
        { ...payload, text: '' },
      ]
      scrollToBottom()
    },
    onReplyDelta(payload: { turn_index: number; delta: string }): void {
      streamingBubbles.value = streamingBubbles.value.map((b) =>
        b.turn_index === payload.turn_index ? { ...b, text: b.text + payload.delta } : b,
      )
      scrollToBottom()
    },
    onDone(saved: CharacterChatMessage[]): void {
      streamingBubbles.value = []
      messages.value = [...messages.value, ...saved]
      scrollToBottom()
      if (autoRead.value) {
        saved.forEach((m, idx) => speakMessage(m, idx > 0))
      }
    },
    onError(detail: string): void {
      streamingBubbles.value = []
      lastError.value = detail
    },
  }
}

async function send(continueGroup = false): Promise<void> {
  if (sending.value || !chat.value) return
  const content = draftInput.value.trim()
  if (!continueGroup && !content) return

  sending.value = true
  lastError.value = ''
  streamingBubbles.value = []
  if (!continueGroup) draftInput.value = ''

  try {
    await characterChatService.sendMessage(
      chat.value.id,
      continueGroup ? { continue_group: true } : { content },
      streamHandlers(),
    )
  } catch (err) {
    lastError.value = err instanceof Error ? err.message : 'Failed to send message.'
    if (!continueGroup && !messages.value.some((m) => m.sender === 'user' && m.text === content)) {
      draftInput.value = content
    }
  } finally {
    sending.value = false
    streamingBubbles.value = []
  }
}

async function retryLast(): Promise<void> {
  if (sending.value || !chat.value) return
  sending.value = true
  lastError.value = ''
  streamingBubbles.value = []
  // Remove trailing character replies locally to match server retry
  const next = [...messages.value]
  while (next.length && next[next.length - 1].sender === 'character') {
    next.pop()
  }
  messages.value = next

  try {
    await characterChatService.retry(chat.value.id, streamHandlers())
  } catch (err) {
    lastError.value = err instanceof Error ? err.message : 'Failed to retry.'
  } finally {
    sending.value = false
    streamingBubbles.value = []
  }
}

async function changeSkin(skin: SkinId): Promise<void> {
  skinMenuOpen.value = false
  if (!chat.value || chat.value.ui_skin === skin) return
  try {
    chat.value = await characterChatService.update(chat.value.id, { ui_skin: skin })
    saveChatSkin(skin)
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to change skin.')
  }
}

async function renameChat(): Promise<void> {
  moreMenuOpen.value = false
  if (!chat.value) return
  const next = await prompt({
    title: 'Rename chat',
    label: 'Title',
    initial: chat.value.title,
    validate: (v) => (v.trim() ? null : 'Enter a title.'),
  })
  if (!next || next.trim() === chat.value.title) return
  try {
    chat.value = await characterChatService.update(chat.value.id, { title: next.trim() })
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to rename chat.')
  }
}

async function editSituation(): Promise<void> {
  moreMenuOpen.value = false
  if (!chat.value) return
  const next = await prompt({
    title: 'Situation',
    label: 'One-line setting or mood',
    initial: chat.value.situation,
    placeholder: 'e.g. By the campfire at night',
  })
  if (next === null) return
  try {
    chat.value = await characterChatService.update(chat.value.id, { situation: next.trim() })
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to update situation.')
  }
}

async function saveCastAndPersona(payload: {
  character_ids: string[]
  player_character_id: string | null
}): Promise<void> {
  if (!chat.value) return
  savingCast.value = true
  try {
    chat.value = await characterChatService.update(chat.value.id, payload)
    castModalOpen.value = false
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to update cast.')
  } finally {
    savingCast.value = false
  }
}

async function exportChat(): Promise<void> {
  moreMenuOpen.value = false
  if (!chat.value) return
  try {
    await characterChatService.exportMarkdown(chat.value.id, chat.value.title)
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to export chat.')
  }
}

async function deleteChat(): Promise<void> {
  moreMenuOpen.value = false
  if (!chat.value) return
  const ok = await confirm({
    title: 'Delete chat?',
    message: `Delete "${chat.value.title}" and all of its messages?`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await characterChatService.remove(chat.value.id)
    void router.push({ name: 'character-chats' })
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to delete chat.')
  }
}

function onComposerKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !isPhone.value) {
    event.preventDefault()
    void send(false)
  }
}

watch(() => props.chatId, loadChat)

onMounted(() => {
  void library.load()
  void loadChat()
})
</script>

<template>
  <div
    class="tw-skin tw-chat-root flex h-full w-full flex-col overflow-hidden"
    :data-skin="chat?.ui_skin || 'classic'"
  >
    <header class="tw-chat-panel relative z-20 flex shrink-0 items-center justify-between gap-2 border-b px-3 py-2.5 sm:px-4">
      <div class="flex min-w-0 items-center gap-2">
        <button
          type="button"
          class="tw-chat-btn inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border"
          aria-label="Back to chats"
          @click="router.push({ name: 'character-chats' })"
        >
          <ArrowLeft class="h-4 w-4" />
        </button>
        <div class="min-w-0">
          <h1 class="truncate text-base font-bold leading-tight sm:text-lg">
            {{ chat?.title || 'Character chat' }}
          </h1>
          <p v-if="chat?.situation" class="truncate text-xs opacity-75">
            {{ chat.situation }}
          </p>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-1.5">
        <div class="relative">
          <button
            type="button"
            class="tw-chat-btn inline-flex h-10 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium"
            aria-label="Change dialog skin"
            @click="skinMenuOpen = !skinMenuOpen; moreMenuOpen = false"
          >
            <Palette class="h-4 w-4" />
            <span class="hidden sm:inline">Skin</span>
          </button>
          <div
            v-if="skinMenuOpen"
            class="tw-chat-panel absolute right-0 top-11 z-30 grid w-56 grid-cols-1 gap-1 rounded-xl border p-2 shadow-xl"
          >
            <button
              v-for="skin in SKINS"
              :key="skin.id"
              type="button"
              class="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors hover:opacity-90"
              :class="chat?.ui_skin === skin.id ? 'tw-chat-active font-bold' : ''"
              @click="changeSkin(skin.id)"
            >
              <span class="flex shrink-0 gap-0.5">
                <span class="h-3.5 w-1.5 rounded-l-sm" :style="{ backgroundColor: skin.swatch[0] }" />
                <span class="h-3.5 w-1.5" :style="{ backgroundColor: skin.swatch[1] }" />
                <span class="h-3.5 w-1.5 rounded-r-sm" :style="{ backgroundColor: skin.swatch[2] }" />
              </span>
              <span class="truncate">{{ skin.label }}</span>
            </button>
          </div>
        </div>

        <button
          type="button"
          class="tw-chat-btn inline-flex h-10 w-10 items-center justify-center rounded-lg border"
          :class="autoRead ? 'tw-chat-active' : ''"
          :aria-label="autoRead ? 'Disable auto-read' : 'Auto-read replies'"
          :title="autoRead ? 'Auto-read on' : 'Auto-read off'"
          @click="autoRead = !autoRead"
        >
          <Volume2 v-if="autoRead" class="h-4 w-4" />
          <VolumeX v-else class="h-4 w-4" />
        </button>

        <div class="relative">
          <button
            type="button"
            class="tw-chat-btn inline-flex h-10 w-10 items-center justify-center rounded-lg border"
            aria-label="Chat options"
            @click="moreMenuOpen = !moreMenuOpen; skinMenuOpen = false"
          >
            <MoreVertical class="h-4 w-4" />
          </button>
          <div
            v-if="moreMenuOpen"
            class="tw-chat-panel absolute right-0 top-11 z-30 flex w-52 flex-col gap-1 rounded-xl border p-1.5 shadow-xl"
          >
            <button
              type="button"
              class="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs hover:opacity-85"
              @click="castModalOpen = true; moreMenuOpen = false"
            >
              <Users class="h-4 w-4" />
              <span>Cast & speak as ({{ activeSpeakerLabel }})</span>
            </button>
            <button
              type="button"
              class="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs hover:opacity-85"
              @click="renameChat"
            >
              <Pencil class="h-4 w-4" />
              <span>Rename chat</span>
            </button>
            <button
              type="button"
              class="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs hover:opacity-85"
              @click="editSituation"
            >
              <MessageCircle class="h-4 w-4" />
              <span>Edit situation</span>
            </button>
            <button
              type="button"
              class="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs hover:opacity-85"
              @click="exportChat"
            >
              <Download class="h-4 w-4" />
              <span>Export Markdown</span>
            </button>
            <button
              type="button"
              class="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs text-red-400 hover:opacity-85"
              @click="deleteChat"
            >
              <Trash2 class="h-4 w-4" />
              <span>Delete chat</span>
            </button>
          </div>
        </div>
      </div>
    </header>

    <div
      class="flex min-h-0 flex-1"
      :class="isPhone ? 'flex-col' : 'flex-row'"
      @click="skinMenuOpen = false; moreMenuOpen = false"
    >
      <ChatCastStrip
        v-if="chat"
        :members="chat.members"
        :phone="isPhone"
      />

      <main class="flex min-h-0 flex-1 flex-col">
        <div
          ref="feedEl"
          class="flex-1 space-y-4 overflow-y-auto px-3 py-4 sm:px-6"
          @scroll="onFeedScroll"
        >
          <div v-if="hasMore" class="flex justify-center">
            <button
              type="button"
              class="tw-chat-btn rounded-lg border px-3 py-1.5 text-xs"
              :disabled="loadingOlder"
              @click="loadOlder"
            >
              {{ loadingOlder ? 'Loading…' : 'Load older messages' }}
            </button>
          </div>

          <div
            v-if="!loading && !messages.length && !streamingBubbles.length"
            class="mx-auto max-w-md py-12 text-center opacity-75"
          >
            <p class="text-sm sm:text-base">
              Say hello to {{ chat?.members.map((m) => m.name).join(', ') }}<span v-if="isGroup"> or let them start talking</span>.
            </p>
          </div>

          <ChatBubble
            v-for="msg in messages"
            :key="msg.id"
            :message="msg"
            :member="msg.speaker_id ? membersById.get(msg.speaker_id) : null"
            @speak="speakMessage"
          />

          <ChatBubble
            v-for="bubble in streamingBubbles"
            :key="`stream-${bubble.turn_index}`"
            :message="{
              id: `stream-${bubble.turn_index}`,
              chat_id: props.chatId,
              sender: 'character',
              speaker_id: bubble.speaker_id,
              speaker_name: bubble.speaker_name,
              text: bubble.text,
              created_at: null,
            }"
            :member="membersById.get(bubble.speaker_id)"
            streaming
          />

          <div
            v-if="lastError"
            class="mx-auto flex max-w-lg items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/40 px-4 py-2.5 text-xs text-red-200"
          >
            <span>{{ lastError }}</span>
            <button
              type="button"
              class="inline-flex shrink-0 items-center gap-1 rounded-lg border border-red-400/50 px-2.5 py-1.5 font-semibold hover:bg-red-500/20"
              @click="retryLast"
            >
              <RefreshCw class="h-3.5 w-3.5" />
              <span>Retry</span>
            </button>
          </div>
        </div>

        <footer class="tw-chat-panel shrink-0 border-t px-3 py-2.5 sm:px-4">
          <div class="mx-auto flex max-w-4xl flex-col gap-2">
            <div class="flex items-end gap-2">
              <textarea
                v-model="draftInput"
                rows="2"
                :disabled="sending"
                :placeholder="`Message as ${activeSpeakerLabel}…`"
                class="tw-chat-input min-h-[44px] flex-1 resize-none rounded-xl border px-3 py-2 text-base focus:outline-none"
                @keydown="onComposerKeydown"
              />
              <button
                type="button"
                class="tw-chat-send inline-flex h-11 min-w-[44px] shrink-0 items-center justify-center gap-1.5 rounded-xl px-4 text-sm font-semibold disabled:opacity-50"
                :disabled="sending || !draftInput.trim()"
                aria-label="Send message"
                @click="send(false)"
              >
                <Send class="h-4 w-4" />
                <span class="hidden sm:inline">Send</span>
              </button>
            </div>

            <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div class="flex items-center gap-2">
                <button
                  v-if="isGroup"
                  type="button"
                  class="tw-chat-btn inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 font-medium disabled:opacity-50"
                  :disabled="sending"
                  @click="send(true)"
                >
                  <MessageCircle class="h-3.5 w-3.5" />
                  <span>Let them talk</span>
                </button>
                <button
                  v-if="canRetry && !lastError"
                  type="button"
                  class="tw-chat-btn inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 font-medium disabled:opacity-50"
                  :disabled="sending"
                  @click="retryLast"
                >
                  <RefreshCw class="h-3.5 w-3.5" />
                  <span>Retry</span>
                </button>
              </div>
              <span class="opacity-70">Speaking as {{ activeSpeakerLabel }}</span>
            </div>
          </div>
        </footer>
      </main>
    </div>

    <EditCastModal
      v-if="chat"
      v-model:open="castModalOpen"
      :chat="chat"
      :characters="library.characters.value"
      :saving="savingCast"
      @save="saveCastAndPersona"
    />
  </div>
</template>

<style scoped>
.tw-chat-root {
  background: var(--tw-panel-bg);
  color: var(--tw-panel-ink);
  font-family: var(--tw-font-body);
}

.tw-chat-panel {
  background: var(--tw-panel-bg);
  border-color: var(--tw-panel-border);
  color: var(--tw-panel-ink);
}

.tw-chat-card {
  background: var(--tw-card-bg);
  border-color: var(--tw-card-border);
  color: var(--tw-card-ink);
}

.tw-chat-initials {
  background: var(--tw-label-bg);
  color: var(--tw-label-ink);
}

.tw-chat-bubble-char {
  background: var(--tw-bubble-bg);
  color: var(--tw-bubble-ink);
  border: var(--tw-bubble-border-width) solid var(--tw-bubble-color);
  border-radius: var(--tw-bubble-radius);
  box-shadow: var(--tw-bubble-shadow);
  font-family: var(--tw-font-dialogue);
  padding: 0.75rem 1rem;
}

.tw-chat-bubble-user {
  background: color-mix(in srgb, var(--tw-player) 18%, var(--tw-card-bg));
  color: var(--tw-panel-ink);
  border: 1px solid color-mix(in srgb, var(--tw-player) 55%, transparent);
  border-radius: var(--tw-bubble-radius);
  padding: 0.75rem 1rem;
}

.tw-chat-speaker {
  color: var(--tw-accent-soft);
  font-family: var(--tw-font-label);
}

.tw-chat-btn {
  background: var(--tw-tab-bg);
  color: var(--tw-tab-ink);
  border-color: var(--tw-tab-border);
}

.tw-chat-active {
  background: var(--tw-tab-active-bg);
  color: var(--tw-tab-active-ink);
  border-color: var(--tw-tab-active-border);
}

.tw-chat-input {
  background: var(--tw-card-bg);
  color: var(--tw-card-ink);
  border-color: var(--tw-panel-border);
}

.tw-chat-send {
  background: var(--tw-label-bg);
  color: var(--tw-label-ink);
}
</style>
