<script setup lang="ts">
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { useEditorData } from '../shared/useEditorData'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const { t } = useI18n()
const { result, busy, error, reload } = useEditorData<{
  scriptName: string
  locked: boolean
  configuredDays: string[]
}>(panel, '/editor/plan/' + panel.target.planId)
// 结束会话时日期目录可以变化，即使计划字段没有发生写入也要重新读取日期状态。
watch(
  () => panel.nativeSessionActive?.value,
  (active, previous) => {
    if (previous && !active) void reload()
  }
)
const info = computed(() => panel.values.value.info)
const locked = computed(
  () =>
    panel.locked.value ||
    panel.busy.value ||
    panel.nativeSessionActive?.value ||
    panel.nativeSessionLoading?.value ||
    result.value?.locked !== false
)
const week = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const days = computed(() => {
  if (info.value?.mode === 'ALL') return ['ALL']
  if (info.value?.mode === 'Rotate') {
    return Array.from(
      { length: Number(info.value.rotate_days ?? 7) },
      (_, index) => 'Day' + (index + 1)
    )
  }
  return week
})

function label(day: string) {
  if (day === 'ALL') return t('plugins.general_adapter.panel.plan.modeAll')
  if (day.startsWith('Day'))
    return t('plugins.general_adapter.panel.plan.rotateDay', { n: day.slice(3) })
  return t('plugins.general_adapter.panel.plan.week.' + day)
}

function isConfigured(day: string) {
  return result.value?.configuredDays.includes(day)
}

async function saveTime(field: 'reset_minute' | 'reset_hour', value: unknown) {
  if (typeof value !== 'number' || locked.value) return
  const saved = await panel.saveConfig([{ group: 'info', field, value }])
  if (!saved.ok && saved.message) panel.notify('error', saved.message)
}
</script>

<template>
  <a-space direction="vertical" style="width: 100%" :size="16">
    <a-alert v-if="error" type="error" :message="error" show-icon />
    <a-descriptions :column="1" size="small"
      ><a-descriptions-item :label="t('plugins.general_adapter.panel.plan.universal.script')">{{
        result?.scriptName || '—'
      }}</a-descriptions-item></a-descriptions
    >
    <a-alert
      type="info"
      show-icon
      :message="t('plugins.general_adapter.panel.plan.universal.intro')"
    />
    <a-space>
      <span>{{ t('plugins.general_adapter.panel.plan.universal.reset') }}</span>
      <a-input-number
        :value="Number(info?.reset_hour ?? 4)"
        :min="0"
        :max="23"
        :disabled="busy || locked"
        :aria-label="t('plugins.general_adapter.panel.plan.universal.hourLabel')"
        @change="saveTime('reset_hour', $event)"
      />
      <span>{{ t('plugins.general_adapter.panel.plan.universal.hour') }}</span>
      <a-input-number
        :value="Number(info?.reset_minute ?? 0)"
        :min="0"
        :max="59"
        :disabled="busy || locked"
        :aria-label="t('plugins.general_adapter.panel.plan.universal.minuteLabel')"
        @change="saveTime('reset_minute', $event)"
      />
      <span>{{ t('plugins.general_adapter.panel.plan.universal.minute') }}</span>
    </a-space>
    <a-list bordered :data-source="days">
      <template #renderItem="{ item }">
        <a-list-item>
          <a-space size="small">
            <span>{{ label(item) }}</span>
            <a-tag :color="isConfigured(item) ? 'success' : undefined">
              {{
                isConfigured(item)
                  ? t('plugins.general_adapter.panel.plan.universal.configured')
                  : t('plugins.general_adapter.panel.plan.universal.unconfigured')
              }}
            </a-tag>
          </a-space>
          <a-button
            :disabled="busy || locked || !panel.startNativeSession"
            :aria-label="
              label(item) + ' · ' + t('plugins.general_adapter.panel.plan.universal.gotoConfig')
            "
            @click="panel.startNativeSession?.('config', item)"
            >{{ t('plugins.general_adapter.panel.plan.universal.gotoConfig') }}</a-button
          >
        </a-list-item>
      </template>
    </a-list>
  </a-space>
</template>
