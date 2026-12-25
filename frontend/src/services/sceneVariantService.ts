/** A scene's images for dawn, dusk and night (backend: editing/scene_variant_routes.py). */
import { API_BASE, authHeaders } from '@/services/http'

export type VariantPhase = 'dawn' | 'dusk' | 'night'
export type SceneImageVariants = Partial<Record<VariantPhase, string>>

function url(adventureId: string, sceneId: string, phase: VariantPhase): string {
  return `${API_BASE}/adventures/${adventureId}/editor/scenes/${encodeURIComponent(sceneId)}/image-variants/${phase}`
}

async function send(target: string, init: RequestInit, fallback: string): Promise<SceneImageVariants> {
  const res = await fetch(target, init)
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : fallback)
  return data.image_variants || {}
}

export const sceneVariantService = {
  draw(adventureId: string, sceneId: string, phase: VariantPhase): Promise<SceneImageVariants> {
    return send(
      url(adventureId, sceneId, phase),
      { method: 'POST', headers: authHeaders(true), body: '{}' },
      'The image could not be drawn.',
    )
  },

  upload(adventureId: string, sceneId: string, phase: VariantPhase, file: File): Promise<SceneImageVariants> {
    const body = new FormData()
    body.append('file', file)
    return send(
      `${url(adventureId, sceneId, phase)}/upload`,
      { method: 'POST', headers: authHeaders(), body },
      'The image could not be uploaded.',
    )
  },

  remove(adventureId: string, sceneId: string, phase: VariantPhase): Promise<SceneImageVariants> {
    return send(
      url(adventureId, sceneId, phase),
      { method: 'DELETE', headers: authHeaders() },
      'The image could not be removed.',
    )
  },
}
