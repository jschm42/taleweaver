/** The saved item holders of the open adventure, plus the pickers' shared filter switch. */
import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { collectItemHolders, type HoldingEntity, type ItemHolder } from '@/components/editor/items/itemHolders'
import { castOf } from '@/components/editor/protagonist/heroes/heroCast'
import { useEditor } from '@/composables/editor/editorContext'

/** "Unassigned only" stays on from one picker to the next while assigning several items. */
const unassignedOnly = ref(false)

export function useItemHolders(): { holders: ComputedRef<Map<string, ItemHolder[]>>; unassignedOnly: Ref<boolean> } {
  const editor = useEditor()
  const holders = computed(() => {
    const cast = castOf(editor.debugData?.adventure as Record<string, unknown> | undefined)
    return collectItemHolders({
      entities: (editor.debugData?.entities_all ?? []) as HoldingEntity[],
      characters: cast.characters,
      libraryKit: cast.selection.library_kit,
    })
  })
  return { holders, unassignedOnly }
}
