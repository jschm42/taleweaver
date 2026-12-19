<script setup lang="ts">
import { computed, reactive } from 'vue'
import { PlugZap, Plus, Trash2 } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import type { BuiltinSource, SourceSettings } from '@/services/librarySettingsService'
import { defaultSourceError, defaultSourceOptions } from '@/utils/librarySources'

/**
 * Built-in source, default source and server sources of one library. The default slot sits
 * between the defaults and the server sources.
 */
const settings = defineModel<SourceSettings>({ required: true })

const props = withDefaults(
  defineProps<{
    builtin: BuiltinSource
    /** What a source publishes, e.g. "adventures". */
    content: string
    /** Loads the index below a URL and describes it; adds a Test button to every source. */
    test?: (url: string) => Promise<string>
  }>(),
  { test: undefined },
)

const MAX_SERVER_SOURCES = 20

interface TestState {
  url: string
  running: boolean
  ok: boolean
  text: string
}

const results = reactive<Record<string, TestState>>({})
const defaultOptions = computed(() => defaultSourceOptions(settings.value, props.builtin))
const defaultError = computed(() => defaultSourceError(settings.value, props.builtin))

/** New sources get their id on the client so they can be picked as default before saving. */
function newSourceId(): string {
  return Math.random().toString(36).slice(2, 10).padEnd(8, '0')
}

function addSource(): void {
  if (settings.value.sources.length < MAX_SERVER_SOURCES) {
    settings.value.sources.push({ id: newSourceId(), name: '', url: '' })
  }
}

/** The result of the last test, as long as the URL is still the tested one. */
function resultOf(key: string, url: string): TestState | null {
  const result = results[key]
  return result && result.url === url ? result : null
}

async function runTest(key: string, url: string): Promise<void> {
  if (!props.test) return
  results[key] = { url, running: true, ok: true, text: 'Testing...' }
  let outcome: TestState
  try {
    outcome = { url, running: false, ok: true, text: await props.test(url) }
  } catch (err) {
    outcome = { url, running: false, ok: false, text: err instanceof Error ? err.message : String(err) }
  }
  if (results[key]?.url === url) results[key] = outcome
}
</script>

<template>
  <div class="space-y-6">
    <UiCard title="Defaults">
      <div class="space-y-5">
        <div class="space-y-2">
          <UiToggle
            v-model="settings.builtin_enabled"
            :label="`Offer ${builtin.name}`"
            :description="builtin.url"
          />
          <div v-if="test" class="flex flex-wrap items-center gap-3">
            <UiButton
              variant="secondary"
              size="sm"
              :icon="PlugZap"
              :loading="resultOf(builtin.id, builtin.url)?.running"
              @click="runTest(builtin.id, builtin.url)"
            >
              Test
            </UiButton>
            <span
              v-if="resultOf(builtin.id, builtin.url)"
              class="wb-hint"
              :class="{ 'text-wb-danger-text': !resultOf(builtin.id, builtin.url)?.ok }"
              role="status"
            >{{ resultOf(builtin.id, builtin.url)?.text }}</span>
          </div>
        </div>
        <UiField
          label="Default source"
          hint="Opened first in the library; players can switch to any other source."
          :error="defaultError"
        >
          <template #default="{ id }">
            <UiSelect
              :id="id"
              v-model="settings.default_source_id"
              :options="defaultOptions"
              :disabled="defaultOptions.length === 0"
              placeholder="No source available"
            />
          </template>
        </UiField>
      </div>
    </UiCard>

    <slot />

    <UiCard title="Server sources" :description="`Any https server that publishes ${content} in the TaleWeaver library format.`">
      <UiEmptyState
        v-if="settings.sources.length === 0"
        title="No server sources"
        :description="`Add a source to share more ${content} with all players.`"
      />
      <div v-else class="space-y-3">
        <div v-for="(source, index) in settings.sources" :key="source.id ?? index" class="space-y-1">
          <div class="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
            <UiField :label="`Name ${index + 1}`">
              <template #default="{ id }">
                <UiInput :id="id" v-model="source.name" :placeholder="`Community ${content}`" />
              </template>
            </UiField>
            <UiField label="URL">
              <template #default="{ id }">
                <UiInput :id="id" v-model="source.url" type="url" mono placeholder="https://example.org/library" />
              </template>
            </UiField>
            <div class="flex items-center gap-1">
              <UiIconButton
                v-if="test"
                :icon="PlugZap"
                label="Test source"
                :disabled="!source.url.trim() || resultOf(source.id ?? '', source.url)?.running"
                @click="runTest(source.id ?? '', source.url)"
              />
              <UiIconButton
                :icon="Trash2"
                label="Remove source"
                variant="danger"
                @click="settings.sources.splice(index, 1)"
              />
            </div>
          </div>
          <p
            v-if="resultOf(source.id ?? '', source.url)"
            class="wb-hint"
            :class="{ 'text-wb-danger-text': !resultOf(source.id ?? '', source.url)?.ok }"
            role="status"
          >
            {{ resultOf(source.id ?? '', source.url)?.text }}
          </p>
        </div>
      </div>
      <div class="mt-4">
        <UiButton
          variant="secondary"
          size="sm"
          :icon="Plus"
          :disabled="settings.sources.length >= MAX_SERVER_SOURCES"
          @click="addSource"
        >
          Add source
        </UiButton>
      </div>
    </UiCard>
  </div>
</template>
