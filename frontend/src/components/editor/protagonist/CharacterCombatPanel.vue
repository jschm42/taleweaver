<script setup lang="ts">
/**
 * Combat tab of a character page: special attacks and talents. Each editor saves on its own
 * (the server checks their scripts); the page then reloads the character.
 */
import { useEditor } from '@/composables/editor/editorContext'
import SpecialAttacksEditor from '@/components/editor/SpecialAttacksEditor.vue'
import TalentsEditor from '@/components/editor/TalentsEditor.vue'
import UiSection from '@/components/ui/UiSection.vue'
import type { SpecialAttack, Talent } from '@/types'
import type { AdventureCharacter } from '@/types/heroes'

const props = defineProps<{ character: AdventureCharacter }>()
const editor = useEditor()
</script>

<template>
  <div class="space-y-8">
    <SpecialAttacksEditor
      :adventure-id="editor.adventureId"
      target-type="protagonist"
      :target-id="props.character.id"
      :owner-name="props.character.name"
      :attacks="props.character.special_actions as unknown as SpecialAttack[]"
      :reference-options="editor.referenceOptions"
      @saved="editor.onSpecialAttacksSaved"
    />
    <UiSection title="Talents" description="Non-combat abilities the player can use." class="border-t border-wb-line pt-6">
      <TalentsEditor
        :adventure-id="editor.adventureId"
        :character-id="props.character.id"
        :owner-name="props.character.name"
        :talents="props.character.talents as unknown as Talent[]"
        :reference-options="editor.referenceOptions"
        @saved="editor.onSpecialAttacksSaved"
      />
    </UiSection>
  </div>
</template>
