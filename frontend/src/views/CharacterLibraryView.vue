<script setup lang="ts">
/**
 * "My characters": the player's hero library outside any adventure (overview at /characters,
 * one character at /characters/:characterId). Spec: docs/specs/selectable_protagonists.md.
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { LayoutGrid, MessageSquare, UserRound } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import { usePrompt } from '@/composables/useDialogs'
import { LIBRARY_LIMIT, useCharacterLibrary } from '@/composables/useCharacterLibrary'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import WorkbenchNav, { type WorkbenchNavGroup } from '@/components/workbench/WorkbenchNav.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import CharacterOverview from '@/components/characters/CharacterOverview.vue'
import CharacterEditor from '@/components/characters/CharacterEditor.vue'
import NewChatModal from '@/components/characters/NewChatModal.vue'

const props = defineProps<{ characterId?: string }>()

const OVERVIEW = '__overview__'
const CHATS = '__chats__'
const router = useRouter()
const prompt = usePrompt()
const library = useCharacterLibrary()
const newChatOpen = ref(false)
const preselectedChatCharId = ref<string | null>(null)

const current = computed(() => library.characters.value.find((c) => c.id === props.characterId) ?? null)
const navGroups = computed<WorkbenchNavGroup[]>(() => {
  const items = library.characters.value.map((c) => ({ id: c.id, label: c.sheet.name || 'Unnamed', icon: UserRound }))
  const overview = {
    title: 'Library',
    items: [
      { id: OVERVIEW, label: 'All characters', icon: LayoutGrid, badge: items.length },
      { id: CHATS, label: 'Chats', icon: MessageSquare },
    ],
  }
  return items.length ? [overview, { title: 'Characters', items }] : [overview]
})

function open(id: string): void {
  if (id === CHATS) router.push({ name: 'character-chats' })
  else if (id === OVERVIEW) router.push({ name: 'characters' })
  else router.push({ name: 'character-edit', params: { characterId: id } })
}

function openNewChat(characterId: string | null = null): void {
  preselectedChatCharId.value = characterId
  newChatOpen.value = true
}

function opened(character: LibraryCharacter | null): void {
  if (character) open(character.id)
}

async function create(): Promise<void> {
  const name = await prompt({
    title: 'New character',
    label: 'Name',
    placeholder: 'e.g. Mira Vex',
    validate: (value) => (value.trim() ? null : 'Enter a name.'),
  })
  if (name) opened(await library.create(name.trim()))
}

async function importFile(file: File): Promise<void> {
  opened(await library.importFile(file))
}

function deleted(id: string): void {
  library.drop(id)
  open(OVERVIEW)
}

onMounted(library.load)
</script>

<template>
  <WorkbenchShell
    title="My characters"
    subtitle="Hero library"
    back-label="Back to the portal"
    :page-key="props.characterId || OVERVIEW"
    @back="router.push({ name: 'portal' })"
  >
    <template #nav>
      <WorkbenchNav :groups="navGroups" :active="props.characterId || OVERVIEW" @select="open" />
    </template>

    <CharacterEditor
      v-if="current"
      :key="current.id"
      :character="current"
      :style-options="library.styleOptions.value"
      :known-tags="library.knownTags.value"
      @changed="library.upsert"
      @duplicated="(copy) => { library.upsert(copy); open(copy.id) }"
      @deleted="deleted"
      @chat="openNewChat"
    />
    <UiEmptyState
      v-else-if="props.characterId && !library.loading.value"
      :icon="UserRound"
      title="Character not found"
      description="It was deleted or belongs to another account."
    >
      <template #action>
        <UiButton size="sm" @click="open(OVERVIEW)">All characters</UiButton>
      </template>
    </UiEmptyState>
    <CharacterOverview
      v-else
      :characters="library.characters.value"
      :defaults="library.defaults.value"
      :loading="library.loading.value"
      :importing="library.importing.value"
      :importing-default="library.importingDefault.value"
      :limit="LIBRARY_LIMIT"
      @open="open"
      @create="create"
      @chat="openNewChat()"
      @import="importFile"
      @import-default="library.importDefault"
    />
    <NewChatModal
      v-model:open="newChatOpen"
      :characters="library.characters.value"
      :preselected-character-id="preselectedChatCharId"
      @created="(chat) => router.push({ name: 'character-chat', params: { chatId: chat.id } })"
    />
  </WorkbenchShell>
</template>
