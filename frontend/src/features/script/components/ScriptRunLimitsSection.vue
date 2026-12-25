<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { ScriptHardTimeoutField, ScriptRunLimitField } from '@auto-mas/ui'

defineProps<{
  hideDaily?: boolean
  columnSpan?: number
  dailyLabel?: string
  dailyHint?: string
  retryLabel?: string
  retryHint: string
  timeoutLabel?: string
  timeoutHint: string
  enhanced?: boolean
}>()

const hardTimeLimit = defineModel<number>('hardTimeLimit', { required: true })
const dailyLimit = defineModel<number>('dailyLimit')
const retryLimit = defineModel<number>('retryLimit', { required: true })
const timeout = defineModel<number>('timeout', { required: true })
// 失焦归一化先同步到页面草稿；保存时由页面读取，避免消费尚未回刷的子组件值。
const emit = defineEmits<{
  save: [key: 'hard_time_limit' | 'proxy_times_limit' | 'run_times_limit' | 'run_time_limit']
}>()
const { t } = useI18n()
</script>

<template>
  <a-row :gutter="24">
    <slot name="before-limits" />
    <a-col :xs="24" :md="columnSpan ?? 12">
      <ScriptHardTimeoutField
        v-model:value="hardTimeLimit"
        full-width
        @save="emit('save', 'hard_time_limit')"
      />
    </a-col>
    <a-col v-if="!hideDaily" :xs="24" :md="columnSpan ?? 12">
      <ScriptRunLimitField
        v-model="dailyLimit"
        kind="daily"
        :label="dailyLabel ?? t('plugins.general_adapter.panel.edit.runsPerDay')"
        :hint="dailyHint ?? t('plugins.general_adapter.panel.edit.k0MeansNoLimit')"
        :enhanced="enhanced"
        @save="emit('save', 'proxy_times_limit')"
      />
    </a-col>
    <a-col :xs="24" :md="columnSpan ?? 12">
      <ScriptRunLimitField
        v-model="retryLimit"
        kind="retry"
        :label="retryLabel ?? t('plugins.general_adapter.panel.edit.retryLimit2')"
        :hint="retryHint"
        :enhanced="enhanced"
        @save="emit('save', 'run_times_limit')"
      />
    </a-col>
    <a-col :xs="24" :md="columnSpan ?? 12">
      <ScriptRunLimitField
        v-model="timeout"
        kind="timeout"
        :label="timeoutLabel ?? t('plugins.general_adapter.panel.edit.runTimeoutMinutes')"
        :hint="timeoutHint"
        :enhanced="enhanced"
        @save="emit('save', 'run_time_limit')"
      />
    </a-col>
    <slot />
  </a-row>
</template>
