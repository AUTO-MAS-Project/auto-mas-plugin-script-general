import type { PluginPanelContext } from '@auto-mas/host'

export async function scriptRequest<T>(
  panel: PluginPanelContext,
  method: 'GET' | 'POST',
  action: string,
  body?: unknown
): Promise<T> {
  const response = await panel.request<T>(method, '/' + action, body)
  if (!response.ok) {
    const reason = response.data?.detail || response.data?.message
    throw new Error(typeof reason === 'string' ? reason : panel.t('panel.requestFailed'))
  }
  return response.data
}

/** 在表单自己的输入提交守卫之后注册。已暂存的改动尚未落盘时也要保留托管。 */
export function registerSetupCancellation(panel: PluginPanelContext) {
  if (panel.target.kind !== 'setup') return
  const initial = JSON.stringify(panel.values.value)
  return panel.registerBeforeLeave?.(async ({ signal }) => {
    if (signal.aborted) return false
    if (panel.locked.value || initial !== JSON.stringify(panel.values.value)) return true
    await scriptRequest(panel, 'POST', 'setup/cancel')
    return true
  })
}
