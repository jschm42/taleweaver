import { openRouterService, type ModelSetId } from '@/services/openRouterService'
import { settingsService } from '@/services/settingsService'
import { configState, refreshConfig } from '@/store/config'

/** Saves the set on the server and reloads the settings; returns the message to show. */
export async function applyModelSet(setId: ModelSetId, includeImages: boolean): Promise<string> {
  const { message } = await openRouterService.applyModelSet(setId, includeImages)
  await settingsService.fetchSettings()
  await refreshConfig()
  return message
}

/** Images are suggested unless another image provider is already set up. */
export function suggestImages(): boolean {
  return !configState.hasT2iConfig || settingsService.t2iForm.value.advanced_model_provider === 'openrouter'
}
