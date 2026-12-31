import { inject, onScopeDispose, provide, ref, type InjectionKey } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'

type Mode = 'head' | 'tail'
const panelKey: InjectionKey<PluginPanelContext> = Symbol('generalScriptPanel')
const maxBytes = 512 * 1024
const maxLines = 5000

export function provideLogPreview(panel: PluginPanelContext) {
  provide(panelKey, panel)
}

export function useScriptPanel() {
  return { panel: inject(panelKey)! }
}

// 仅从用户在浏览器里选中的文件读取一个窗口。预览不发送路径、文件或内容。
export async function readPreview(file: Blob, mode: Mode, count: number) {
  const tail = mode === 'tail'
  // 额外检查相邻的一个换行字节，以免窗口恰好落在完整行边界时丢掉该行。
  const start = tail ? Math.max(0, file.size - maxBytes - 1) : 0
  const bytes = new Uint8Array(await file.slice(start, start + maxBytes + 1).arrayBuffer())
  const clipped = file.size > maxBytes
  let first = 0
  let end = bytes.length
  if (clipped) {
    const boundary = tail ? bytes.indexOf(10) : bytes.lastIndexOf(10)
    if (boundary < 0 || (tail && boundary === end - 1)) throw new RangeError('line_too_long')
    if (tail) first = boundary + 1
    else end = Math.min(boundary + 1, maxBytes)
  }
  const window = bytes.subarray(first, end)
  let text: string
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(window)
  } catch {
    text = new TextDecoder('gb18030').decode(window)
  }
  const rows = text ? text.split(/\r\n?|\n/) : []
  if (rows.at(-1) === '') rows.pop()
  const limit = count > 0 ? Math.min(Math.trunc(count), maxLines) : maxLines
  const lines = tail
    ? rows.slice(-limit)
    : rows
        .slice(0, limit)
        .filter(line => line.trim())
        .slice(0, 50)
  return {
    lines,
    truncated:
      clipped || rows.length > limit || (!tail && rows.filter(line => line.trim()).length > 50),
  }
}

export function useScriptLogPreview(mode: Mode, apply: (rows: string[]) => void) {
  const { notify, t } = useScriptPanel().panel
  const loading = ref(false)
  let generation = 0
  onScopeDispose(() => {
    generation++
  })

  function load(lines: number) {
    const id = ++generation
    const input = document.createElement('input')
    input.type = 'file'
    input.onchange = async () => {
      const file = input.files?.[0]
      if (!file || generation !== id) return
      loading.value = true
      try {
        const preview = await readPreview(file, mode, lines)
        if (generation !== id) return
        apply(preview.lines)
        if (!preview.lines.length) {
          notify('warning', t('panel.edit.logFileEmptyCould'))
          return
        }
        const key = preview.truncated ? 'panel.edit.previewTruncated' : 'panel.edit.previewLoaded'
        notify('success', t(key, { name: file.name }))
      } catch (error) {
        if (generation === id)
          notify(
            'error',
            t(error instanceof RangeError ? 'panel.edit.previewLimit' : 'panel.edit.previewFailed')
          )
      } finally {
        if (generation === id) loading.value = false
      }
    }
    input.click()
  }
  return { loading, load }
}
