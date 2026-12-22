<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Copy, Pencil, Plus, ShieldAlert, Swords, Trash2 } from 'lucide-vue-next'
import type { DefaultArena, DuelArena } from '@/types/cardArenas'
import { cardArenasService } from '@/services/cardArenasService'
import { configState } from '@/store/config'
import { useArenaDeletion } from '@/composables/useArenaDeletion'
import { useDuelArenas } from '@/composables/useDuelArenas'
import { useToast } from '@/composables/useToast'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import WorkbenchNav, { type WorkbenchNavGroup } from '@/components/workbench/WorkbenchNav.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import ArenaEditorModal from '@/components/cards/arenas/ArenaEditorModal.vue'
import ArenaTile from '@/components/cards/arenas/ArenaTile.vue'
import ExperimentalNotice from '@/components/cards/ExperimentalNotice.vue'

/** "My arenas": the player's own arenas, and the default arenas of the server to import. */
const NAV: WorkbenchNavGroup[] = [
  { title: 'TaleClash', items: [{ id: 'arenas', label: 'My arenas', icon: Swords }] },
]
const GRID = 'grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3'

const router = useRouter()
const toast = useToast()
// Changing an arena here does not choose it for the next duel; the lobby does that.
const state = useDuelArenas({ arenaId: ref('') })
const { arenas } = state
const remove = useArenaDeletion(state)

const loading = ref(true)
const defaults = ref<DefaultArena[]>([])
const importing = ref('')
const editorOpen = ref(false)
const editing = ref<DuelArena | null>(null)

function edit(arena: DuelArena | null): void {
  editing.value = arena
  editorOpen.value = true
}

async function loadDefaults(): Promise<void> {
  try {
    defaults.value = await cardArenasService.listDefaults()
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'The default arenas could not be loaded.')
  }
}

async function load(): Promise<void> {
  if (configState.isTalewyrdEnabled) await Promise.all([state.load(), loadDefaults()])
  loading.value = false
}

async function importArena(arena: DefaultArena): Promise<void> {
  importing.value = arena.key
  try {
    state.saved(await cardArenasService.importDefault(arena.key))
    toast.success(`Added "${arena.name}" to your arenas.`)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'The arena could not be added.')
  } finally {
    importing.value = ''
  }
}

// After a page reload the server settings may arrive later than this view.
watch(() => configState.isTalewyrdEnabled, load, { immediate: true })
</script>

<template>
  <WorkbenchShell
    title="My arenas"
    subtitle="TaleClash arenas"
    back-label="Back to the portal"
    wide
    @back="router.push({ name: 'portal' })"
  >
    <template #nav>
      <WorkbenchNav :groups="NAV" active="arenas" />
    </template>

    <div class="space-y-6">
      <PageHeader
        title="My arenas"
        description="Places for your duels: a board design with your own background image and music."
      >
        <template #actions>
          <UiButton v-if="configState.isTalewyrdEnabled" :icon="Plus" @click="edit(null)">New arena</UiButton>
        </template>
      </PageHeader>

      <ExperimentalNotice />

      <UiEmptyState
        v-if="!configState.isTalewyrdEnabled"
        :icon="ShieldAlert"
        title="TaleClash is disabled"
        description="An administrator can enable TaleClash under Admin console → Experimental."
      />

      <div v-else-if="loading" class="flex justify-center py-12"><UiSpinner /></div>

      <template v-else>
        <section class="space-y-3">
          <h2 class="wb-subheading text-wb-text">Your arenas</h2>
          <UiEmptyState
            v-if="arenas.length === 0"
            :icon="Swords"
            title="No arenas yet"
            description="Create one or add a default arena below. You choose the arena of a duel in the lobby."
          />
          <div v-else :class="GRID">
            <ArenaTile
              v-for="arena in arenas"
              :key="arena.id"
              :name="arena.name"
              :design="arena.style"
              :image-url="arena.image_url"
              :music="arena.music?.name ?? null"
            >
              <template #actions>
                <UiButton size="sm" :icon="Pencil" @click="edit(arena)">Edit</UiButton>
                <UiIconButton :icon="Trash2" size="sm" :label="`Delete the arena ${arena.name}`" @click="remove(arena)" />
              </template>
            </ArenaTile>
          </div>
        </section>

        <section v-if="defaults.length > 0" class="space-y-3">
          <div>
            <h2 class="wb-subheading text-wb-text">Default arenas</h2>
            <p class="wb-hint">Come with the server. You get your own copy, which you can change freely. Its music goes to "My music".</p>
          </div>
          <div :class="GRID">
            <ArenaTile
              v-for="arena in defaults"
              :key="arena.key"
              :name="arena.name"
              :design="arena.style"
              :image-url="arena.image_url"
              :music="arena.music"
            >
              <template #actions>
                <UiButton
                  size="sm"
                  :icon="Copy"
                  :loading="importing === arena.key"
                  :disabled="importing !== ''"
                  @click="importArena(arena)"
                >
                  Copy to my arenas
                </UiButton>
              </template>
            </ArenaTile>
          </div>
        </section>
      </template>

      <ArenaEditorModal v-model:open="editorOpen" :arena="editing" @saved="state.saved" />
    </div>
  </WorkbenchShell>
</template>
