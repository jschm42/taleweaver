<script setup lang="ts">
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import SceneChecklist from '@/components/editor/entity/SceneChecklist.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const ef = useEntityFormContext()
</script>

<template>
  <UiSection v-if="ef.type === 'npc'" title="Movement">
    <UiToggle
      v-model="ef.localForm.moveable"
      label="Can move between scenes"
      description="The Game Master decides when the character moves."
    />

    <template v-if="ef.localForm.moveable">
      <SceneChecklist
        v-model="ef.localForm.usual_scenes_input"
        label="Usually found in"
        hint="Where the character normally is; the Game Master may send them elsewhere when the story gives a reason."
        empty-label="No preference"
        :scenes="ef.sceneReferenceOptions"
      />
      <SceneChecklist
        v-model="ef.localForm.allowed_scenes_input"
        label="Allowed scenes"
        hint="A hard limit the character can never leave; with none selected, they may go anywhere."
        empty-label="All scenes"
        :scenes="ef.sceneReferenceOptions"
      />
    </template>
  </UiSection>
</template>
