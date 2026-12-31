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
export async function readPreview(file: Blob, mode: Mode, count: number | null) {
  const limit = count === -1 ? maxLines : Math.min(Math.trunc(count ?? 0), maxLines)
  if (!(limit > 0)) return { lines: [], truncated: file.size > 0 }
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
  // 先按字节找行界，只解码选中的行。某一行使用旧编码时，保留相邻的 UTF-8 日志。
  const starts = [0]
  for (let i = 0; i < window.length; i++) {
    if (window[i] !== 10 && window[i] !== 13) continue
    if (window[i] === 13 && window[i + 1] === 10) i++
    starts.push(i + 1)
  }
  if (starts.at(-1) === window.length) starts.pop()

  const utf8 = new TextDecoder('utf-8', { fatal: true })
  const gb18030 = new TextDecoder('gb18030')
  const rows: string[] = []
  const from = tail ? Math.max(0, starts.length - limit) : 0
  for (let i = from; i < Math.min(from + limit, starts.length); i++) {
    const start = starts[i]
    let end = starts[i + 1] ?? window.length
    while (end > start && (window[end - 1] === 10 || window[end - 1] === 13)) end--
    const line = window.subarray(start, end)
    try {
      rows.push(utf8.decode(line))
    } catch {
      rows.push(gb18030.decode(line))
    }
  }
  const visible = tail ? rows : rows.filter(line => line.trim())
  return {
    lines: tail ? visible : visible.slice(0, 50),
    truncated: clipped || starts.length > limit || (!tail && visible.length > 50),
  }
}

export function useScriptLogPreview(mode: Mode, apply: (rows: string[]) => void) {
  const { notify, t } = useScriptPanel().panel
  const loading = ref(false)
  let generation = 0
  onScopeDispose(() => {
    generation++
  })

  function load(lines: number | null) {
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
