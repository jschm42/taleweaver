import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { API_BASE, apiFetch } from '@/services/http'

/**
 * Image source for a URL that may point to the authenticated API.
 *
 * `<img>` cannot send the bearer token, so URLs below `/api/` (e.g. library covers served
 * by the server, `GET /adventures/library/cover`) are fetched with `apiFetch` and shown as
 * a `blob:` URL. Other URLs are used as they are. `failed` turns true when the fetch fails.
 */
export function useApiImage(url: Ref<string | null | undefined>): {
  src: Ref<string | undefined>
  failed: Ref<boolean>
} {
  const src = ref<string | undefined>(undefined)
  const failed = ref(false)
  let objectUrl: string | null = null
  let generation = 0

  function release(): void {
    if (objectUrl) {
      URL.revokeObjectURL(objectUrl)
      objectUrl = null
    }
  }

  async function load(value: string | null | undefined): Promise<void> {
    const current = ++generation
    release()
    failed.value = false
    if (!value || !value.startsWith(`${API_BASE}/`)) {
      src.value = value ?? undefined
      return
    }
    src.value = undefined
    try {
      const res = await apiFetch(value.slice(API_BASE.length))
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const blob = await res.blob()
      if (current !== generation) return
      objectUrl = URL.createObjectURL(blob)
      src.value = objectUrl
    } catch {
      if (current === generation) failed.value = true
    }
  }

  watch(url, (value) => void load(value), { immediate: true })
  onBeforeUnmount(() => {
    generation += 1
    release()
  })

  return { src, failed }
}
