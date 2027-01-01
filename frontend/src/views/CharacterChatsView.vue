<script setup lang="ts">
/**
 * Saved character chats (/characters/chats). Spec: docs/specs/character_chat.md.
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { LayoutGrid, MessageSquare, MessageSquarePlus, Pencil, Trash2, UserRound } from 'lucide-vue-next'
import type { CharacterChat } from '@/types/characterChat'
import { SKINS } from '@/skins/skinRegistry'
import { characterChatService } from '@/services/characterChatService'
import { useCharacterLibrary } from '@/composables/useCharacterLibrary'
import { useConfirm, usePrompt } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { getImageUrl } from '@/utils/game_icons'
import { characterInitials } from '@/utils/characterInitials'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import WorkbenchNav, { type WorkbenchNavGroup } from '@/components/workbench/WorkbenchNav.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import NewChatModal from '@/components/characters/NewChatModal.vue'

const CHATS_NAV = '__chats__'
const OVERVIEW_NAV = '__overview__'

const router = useRouter()
const confirm = useConfirm()
const prompt = usePrompt()
const toast = useToast()
const library = useCharacterLibrary()

const chats = ref<CharacterChat[]>([])
const loading = ref(true)
const newChatOpen = ref(false)

const skinLabels = new Map(SKINS.map((s) => [s.id, s.label]))

const navGroups = computed<WorkbenchNavGroup[]>(() => {
  const charItems = library.characters.value.map((c) => ({
    id: c.id,
    label: c.sheet.name || 'Unnamed',
    icon: UserRound,
  }))
  const libraryGroup: WorkbenchNavGroup = {
    title: 'Library',
    items: [
      { id: OVERVIEW_NAV, label: 'All characters', icon: LayoutGrid, badge: charItems.length },
      { id: CHATS_NAV, label: 'Chats', icon: MessageSquare, badge: chats.value.length || null },
    ],
  }
  return charItems.length ? [libraryGroup, { title: 'Characters', items: charItems }] : [libraryGroup]
})

function onSelectNav(id: string): void {
  if (id === CHATS_NAV) return
  if (id === OVERVIEW_NAV) {
    void router.push({ name: 'characters' })
    return
  }
  void router.push({ name: 'character-edit', params: { characterId: id } })
}

async function loadChats(): Promise<void> {
  loading.value = true
  try {
    chats.value = await characterChatService.list()
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to load chats.')
  } finally {
    loading.value = false
  }
}

function portrait(url: string | null): string {
  return url ? getImageUrl(url) || url : ''
}

function formatDate(iso: string | null): string {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  } catch {
    return ''
  }
}

async function renameChat(chat: CharacterChat): Promise<void> {
  const nextTitle = await prompt({
    title: 'Rename chat',
    label: 'Title',
    initial: chat.title,
    validate: (value) => (value.trim() ? null : 'Enter a title.'),
  })
  if (!nextTitle || nextTitle.trim() === chat.title) return
  try {
    const updated = await characterChatService.update(chat.id, { title: nextTitle.trim() })
    chats.value = chats.value.map((item) => (item.id === updated.id ? updated : item))
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to rename chat.')
  }
}

async function deleteChat(chat: CharacterChat): Promise<void> {
  const ok = await confirm({
    title: 'Delete chat?',
    message: `Delete "${chat.title}" and all of its messages? This cannot be undone.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await characterChatService.remove(chat.id)
    chats.value = chats.value.filter((item) => item.id !== chat.id)
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to delete chat.')
  }
}

function openChat(chatId: string): void {
  void router.push({ name: 'character-chat', params: { chatId } })
}

onMounted(() => {
  void library.load()
  void loadChats()
})
</script>

<template>
  <WorkbenchShell
    title="My characters"
    subtitle="Character chats"
    back-label="Back to the portal"
    page-key="character-chats"
    @back="router.push({ name: 'portal' })"
  >
    <template #nav>
      <WorkbenchNav :groups="navGroups" :active="CHATS_NAV" @select="onSelectNav" />
    </template>

    <PageHeader title="Chats" description="Direct conversations with 1 to 5 characters from your library.">
      <template #actions>
        <UiButton
          variant="primary"
          size="sm"
          :icon="MessageSquarePlus"
          :disabled="!library.characters.value.length"
          @click="newChatOpen = true"
        >
          New chat
        </UiButton>
      </template>
    </PageHeader>

    <div v-if="loading" class="flex justify-center py-12"><UiSpinner /></div>

    <UiEmptyState
      v-else-if="!chats.length"
      :icon="MessageSquare"
      title="No chats yet"
      :description="
        library.characters.value.length
          ? 'Start a conversation with one or more characters from your library.'
          : 'Create a character in your library first, then start a chat.'
      "
    >
      <template #action>
        <UiButton
          v-if="library.characters.value.length"
          variant="primary"
          size="sm"
          :icon="MessageSquarePlus"
          @click="newChatOpen = true"
        >
          New chat
        </UiButton>
        <UiButton v-else size="sm" @click="router.push({ name: 'characters' })">
          Go to characters
        </UiButton>
      </template>
    </UiEmptyState>

    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <UiCard
        v-for="chat in chats"
        :key="chat.id"
        class="cursor-pointer transition-colors hover:border-wb-line-strong"
        @click="openChat(chat.id)"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="flex min-w-0 items-center gap-3">
            <div class="flex -space-x-2">
              <template v-for="member in chat.members" :key="member.key">
                <img
                  v-if="portrait(member.profile_image)"
                  :src="portrait(member.profile_image)"
                  :alt="member.name"
                  class="h-10 w-10 rounded-full border-2 border-wb-surface object-cover object-top"
                />
                <span
                  v-else
                  class="flex h-10 w-10 items-center justify-center rounded-full border-2 border-wb-surface bg-wb-raised text-xs font-semibold text-wb-muted"
                >
                  {{ characterInitials(member.name) }}
                </span>
              </template>
            </div>
            <div class="min-w-0">
              <h3 class="wb-heading truncate text-wb-strong">{{ chat.title }}</h3>
              <p v-if="chat.situation" class="wb-hint truncate">{{ chat.situation }}</p>
              <p v-else class="wb-hint truncate">
                {{ chat.members.map((m) => m.name).join(', ') }}
              </p>
            </div>
          </div>

          <div class="flex shrink-0 items-center gap-1" @click.stop>
            <UiIconButton :icon="Pencil" label="Rename chat" size="sm" @click="renameChat(chat)" />
            <UiIconButton :icon="Trash2" label="Delete chat" size="sm" @click="deleteChat(chat)" />
          </div>
        </div>

        <div class="mt-3 flex items-center justify-between gap-2">
          <UiBadge>{{ skinLabels.get(chat.ui_skin) || chat.ui_skin }}</UiBadge>
          <span class="wb-hint">{{ formatDate(chat.last_activity_at) }}</span>
        </div>
      </UiCard>
    </div>

    <NewChatModal
      v-model:open="newChatOpen"
      :characters="library.characters.value"
      @created="(chat) => openChat(chat.id)"
    />
  </WorkbenchShell>
</template>
