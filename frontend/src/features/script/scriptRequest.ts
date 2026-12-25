import type { PluginPanelContext } from '@auto-mas/host'

export async function scriptRequest<T>(
  panel: PluginPanelContext,
  method: 'GET' | 'POST',
  action: string,
  body?: unknown
): Promise<T> {
  const response = await panel.request<T>(
    method,
    '/editor/script/' + panel.target.scriptId + '/' + action,
    body
  )
  if (!response.ok) {
    const reason = response.data?.detail || response.data?.message
    throw new Error(typeof reason === 'string' ? reason : panel.t('panel.requestFailed'))
  }
  return response.data
}
