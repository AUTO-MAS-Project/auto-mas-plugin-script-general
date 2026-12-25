import { onScopeDispose, ref, shallowRef } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'

export function useEditorData<T extends object>(panel: PluginPanelContext, path: string) {
  const result = shallowRef<T>()
  const error = ref('')
  const busy = ref(false)
  let revision = 0
  async function reload() {
    const request = ++revision
    busy.value = true
    error.value = ''
    try {
      const response = await panel.request<T>('GET', path)
      if (request !== revision) return
      if (!response.ok) {
        throw new Error(
          response.data.detail || response.data.message || panel.t('panel.loadFailed')
        )
      }
      result.value = response.data
    } catch (reason) {
      if (request === revision) {
        result.value = undefined
        error.value = reason instanceof Error ? reason.message : panel.t('panel.loadFailed')
      }
    } finally {
      if (request === revision) busy.value = false
    }
  }
  const unsubscribe = panel.onConfigReloaded(reload)
  onScopeDispose(() => {
    revision++
    unsubscribe()
  })
  void reload()
  return { result, error, busy, reload }
}
