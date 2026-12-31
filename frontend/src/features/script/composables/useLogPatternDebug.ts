import { computed, ref } from 'vue'
import { useScriptLogPreview, useScriptPanel } from '../logPreview'
import { scriptRequest } from '../scriptRequest'
import type { PushLogPattern } from './usePushLogPatterns'

interface DebugResult {
  idx: number
  hit: boolean
  extracted: string
  line: string
  error?: string | null
}

export function useLogPatternDebug() {
  const { panel } = useScriptPanel()
  const modalOpen = ref(false)
  const input = ref('')
  const results = ref<DebugResult[]>([])
  const compileError = ref<string | null>(null)
  const running = ref(false)
  const onlyHit = ref(false)
  const logLines = ref<number | null>(500)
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
    if (input.value.length > 512 * 1024 || input.value.split('\n', 5001).length > 5000) {
      compileError.value = panel.t('panel.debugLimit')
      results.value = []
      return
    }
    const pattern = currentPattern.value

    running.value = true
    compileError.value = null
    try {
      const data = await scriptRequest<{ configError?: string | null; results: DebugResult[] }>(
        panel,
        'POST',
        'debug-pattern',
        { pattern, logText: input.value }
      )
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
      compileError.value = (error as Error).message || panel.t('panel.requestFailed')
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
