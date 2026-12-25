import { computed, ref } from 'vue'
import { useScriptLogPreview } from '@auto-mas/host'
import { debugLogPattern } from '@auto-mas/host'
import type { PushLogPattern } from './usePushLogPatterns'

interface DebugResult {
  idx: number
  hit: boolean
  extracted: string
  line: string
  error?: string | null
}

export function useLogPatternDebug() {
  const modalOpen = ref(false)
  const input = ref('')
  const results = ref<DebugResult[]>([])
  const compileError = ref<string | null>(null)
  const running = ref(false)
  const onlyHit = ref(false)
  const logLines = ref(500)
  const currentPattern = ref<PushLogPattern | null>(null)

  const hitCount = computed(() => results.value.filter(r => r.hit).length)
  const filteredResults = computed(() => results.value.filter(r => !onlyHit.value || r.hit))
  const isMultiline = computed(() => currentPattern.value?.type === 'multiline')

  const open = (pattern: PushLogPattern) => {
    currentPattern.value = pattern
    input.value = ''
    results.value = []
    compileError.value = null
    modalOpen.value = true
  }

  const clear = () => {
    input.value = ''
    results.value = []
    compileError.value = null
  }

  const close = () => {
    modalOpen.value = false
  }

  const runDebug = async () => {
    if (!currentPattern.value) return
    const pattern = currentPattern.value

    running.value = true
    compileError.value = null
    try {
      const data = await debugLogPattern(pattern, input.value)
      if (data.code !== 200) {
        compileError.value = data.message || '调试请求失败'
        results.value = []
        return
      }
      if (data.configError) {
        compileError.value = data.configError
        results.value = []
        return
      }
      results.value = (data.results || []).map(r => ({
        idx: r.idx,
        hit: r.hit,
        extracted: r.extracted || '',
        line: r.line || '',
        error: r.error || null,
      }))
    } catch (error) {
      compileError.value = '调试请求失败: ' + (error as Error).message
      results.value = []
    } finally {
      running.value = false
    }
  }

  const { loading: loadingLog, load } = useScriptLogPreview('tail', rows => {
    clear()
    input.value = rows.join('\n')
  })
  const loadLog = () => load(logLines.value)

  return {
    modalOpen,
    input,
    results,
    compileError,
    running,
    loadingLog,
    onlyHit,
    logLines,
    currentPattern,
    isMultiline,
    hitCount,
    filteredResults,
    open,
    clear,
    close,
    runDebug,
    loadLog,
  }
}
