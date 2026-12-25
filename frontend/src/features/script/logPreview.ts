import { inject, onScopeDispose, provide, ref, watch, type InjectionKey } from 'vue'
import type { PluginPanelContext, scriptDesktop } from '@auto-mas/host'

type Desktop = ReturnType<typeof scriptDesktop>
type Mode = 'head' | 'tail'
type Source = () => {
  path?: string | null
  root?: string | null
  format?: string | null
}

const previewKey: InjectionKey<ReturnType<typeof createLogPreview>> = Symbol('generalLogPreview')

export function createLogPreview(panel: PluginPanelContext, desktop: Desktop, source: Source) {
  const { notify, t } = panel
  let rootSaved = Promise.resolve(true)
  let pathSaved = Promise.resolve(true)

  // 只包住保存后的同步赋值，等待回读期间用户的真实编辑仍应作废旧请求。
  let normalizing = false
  function applyNormalizedPath(write: () => void) {
    normalizing = true
    try {
      write()
    } finally {
      normalizing = false
    }
  }

  function onChange(reset: () => void) {
    watch(
      source,
      (next, prev) => {
        if (
          next.format !== prev.format ||
          (!normalizing && (next.path !== prev.path || next.root !== prev.root))
        )
          reset()
      },
      { flush: 'sync' }
    )
  }

  // 根目录联动会同时写日志路径；仅等队列清空无法区分已保存与保存失败。
  function track(save: Promise<boolean>, fields: 'root' | 'log' | 'both' = 'log') {
    if (fields !== 'log') rootSaved = save
    if (fields !== 'root') pathSaved = save
    return save
  }

  async function read(mode: Mode, lines: number, current: () => boolean) {
    const { format } = source()
    const saves = [rootSaved, pathSaved]
    if (panel.checkpoint && !(await panel.checkpoint())) throw new Error('checkpoint_failed')
    const saved = await Promise.all(saves)
    if (!current()) return
    if (saved.includes(false)) {
      notify('error', t('panel.edit.previewSaveFailed'))
      return
    }
    const response = await desktop.previewLog(mode, lines, format ?? undefined)
    if (!current()) return
    if (response.code !== 200 || !response.data) {
      const reasons = new Map([
        ['noMatch', 'panel.edit.previewNoMatch'],
        ['format', 'panel.edit.previewFormat'],
        ['limit', 'panel.edit.previewLimit'],
        ['missing', 'panel.edit.previewMissing'],
      ])
      notify('error', t(reasons.get(response.message ?? '') ?? 'panel.edit.previewFailed'))
      return
    }
    return response.data
  }
  return { panel, remote: desktop.remote, onChange, track, read, applyNormalizedPath }
}

export function provideLogPreview(panel: PluginPanelContext, desktop: Desktop, source: Source) {
  const preview = createLogPreview(panel, desktop, source)
  provide(previewKey, preview)
  return { trackPathSave: preview.track, applyNormalizedPath: preview.applyNormalizedPath }
}

export function useScriptPanel() {
  return inject(previewKey)!
}

export function useScriptLogPreview(mode: Mode, apply: (rows: string[]) => void) {
  const preview = useScriptPanel()
  const { notify, t } = preview.panel
  const loading = ref(false)
  let generation = 0
  function reset() {
    generation++
    loading.value = false
    apply([])
  }
  preview.onChange(reset)
  onScopeDispose(() => {
    generation++
  })

  async function load(lines: number) {
    const id = ++generation
    const current = () => generation === id
    loading.value = true
    try {
      const data = await preview.read(mode, lines, current)
      if (!current() || !data) return
      const rows = mode === 'head' ? data.lines.filter(line => line.trim()) : data.lines
      apply(mode === 'head' ? rows.slice(0, 50) : rows)
      if (!rows.length) {
        notify('warning', t('panel.edit.logFileEmptyCould'))
        return
      }
      const truncated = data.truncated || (mode === 'head' && rows.length > 50)
      const key = truncated ? 'panel.edit.previewTruncated' : 'panel.edit.previewLoaded'
      notify('success', t(key, { name: data.fileName }))
    } catch {
      if (current()) notify('error', t('panel.edit.previewFailed'))
    } finally {
      if (current()) loading.value = false
    }
  }
  return { loading, load }
}
