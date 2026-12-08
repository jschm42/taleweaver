<script setup lang="ts">
/**
 * Combat tab of a library character: special attacks and talents, edited in the character's
 * draft and saved with the sheet (the server checks their scripts then). Unlock conditions
 * name adventure entities, so a library character's skills are never set to start locked here.
 */
import { reactive, watch } from 'vue'
import SpecialAttacksEditor from '@/components/editor/SpecialAttacksEditor.vue'
import TalentsEditor from '@/components/editor/TalentsEditor.vue'
import UiSection from '@/components/ui/UiSection.vue'
import type { SpecialAttack, Talent } from '@/types'
import type { HeroPreset } from '@/types/heroes'

const character = defineModel<HeroPreset>({ required: true })

const emit = defineEmits<{
  /** A skill list has problems (missing name, bad id, ...) that block saving. */
  invalid: [invalid: boolean]
}>()

const invalid = reactive({ attacks: false, talents: false })
watch(() => invalid.attacks || invalid.talents, (value) => emit('invalid', value), { immediate: true })
</script>

<template>
  <div class="space-y-8">
    <SpecialAttacksEditor
      draft-mode
      target-type="protagonist"
      :target-id="character.id"
      :owner-name="character.name || 'This character'"
      :attacks="character.special_actions as unknown as SpecialAttack[]"
      @update:attacks="character.special_actions = $event as unknown as Record<string, unknown>[]"
      @invalid="invalid.attacks = $event"
    />
    <UiSection
      title="Talents"
      description="Non-combat abilities the player can use. A talent whose script names things an adventure does not have is left out there."
      class="border-t border-wb-line pt-6"
    >
      <TalentsEditor
        draft-mode
        :character-id="character.id"
        :owner-name="character.name || 'This character'"
        :talents="character.talents as unknown as Talent[]"
        @update:talents="character.talents = $event as unknown as Record<string, unknown>[]"
        @invalid="invalid.talents = $event"
      />
    </UiSection>
  </div>
</template>
