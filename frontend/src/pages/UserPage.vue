<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import {
  BasicInfoBlock,
  ConfigSourceBlock,
  GameBindingBlock,
  NotifyBlock,
  ScriptHooksBlock,
} from '@auto-mas/blocks'
import { SectionCard } from '@auto-mas/ui'
import { useEditorData } from '../shared/useEditorData'

const props = defineProps<{ panel: PluginPanelContext }>()
// 账号共用宿主草稿，跨字段输入期间不会因上一次保存的回读丢失内容。
const panel = usePanel(props.panel, { checkpoint: true })
const { t } = useI18n()
const { scriptId, userId } = panel.target
const { result, busy, error, reload } = useEditorData<{
  scriptName: string
  configuredDays: string[]
}>(panel, '/editor/user/' + scriptId + '/' + userId + '/weekly')
const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const labels = (key: string) => t('plugins.general_adapter.panel.weekly.' + key)
const rotation = computed(() => panel.values.value.weekly ?? {})
const enabled = computed(() => rotation.value.enabled === true)
const saving = ref(false)
const disabled = computed(() => saving.value || panel.busy.value || panel.locked.value ||
  panel.nativeSessionActive?.value || panel.nativeSessionLoading?.value)
const selected = computed(() => String(rotation.value.edit_day ?? 'Monday'))
const configured = (day: string) => result.value?.configuredDays.includes(day)
const reset = computed(() => [rotation.value.reset_hour ?? 4, rotation.value.reset_minute ?? 0]
  .map(value => String(value).padStart(2, '0')).join(':'))

async function save(values: Record<string, string | number | boolean>) {
  if (disabled.value) return
  saving.value = true
  try {
    const saved = await panel.saveConfig(Object.entries(values).map(([field, value]) => ({
      group: 'weekly', field, value,
    })))
    if (!saved.ok && saved.message) panel.notify('error', saved.message)
  } finally {
    saving.value = false
  }
}
function changeTime(event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.value) {
    input.value = reset.value
    return
  }
  const [hour, minute] = input.value.split(':').map(Number)
  void save({ reset_hour: hour, reset_minute: minute })
}
async function editDay() {
  if (disabled.value || (panel.checkpoint && !(await panel.checkpoint()))) return
  await panel.startNativeSession?.('config')
}
watch(() => panel.nativeSessionActive?.value, (active, previous) => {
  if (previous && !active) void reload()
})

async function openOwner() {
  if (panel.checkpoint && !(await panel.checkpoint())) return
  panel.openScriptSettings?.()
}

// 「共享」置灰：通用脚本运行/配置始终按 per-user 目录（AutoProxy/ScriptConfig 均不区分共享来源），
// 选了也不生效——禁用并悬停说明原因
const generalConfigModeOptions = computed<
  Array<{
    label: string
    value: 'shared' | 'independent' | 'native'
    title: string
    description: string
    icon: 'database' | 'setting'
    disabled?: boolean
    disabledReason?: string
  }>
>(() => [
  {
    label: t('plugins.general_adapter.panel.edit.script'),
    value: 'shared',
    title: t('plugins.general_adapter.panel.edit.script'),
    description: t('plugins.general_adapter.panel.edit.useScriptS'),
    icon: 'database',
    disabled: true,
    disabledReason: t('plugins.general_adapter.panel.edit.scriptModeDisabled'),
  },
  {
    label: t('plugins.general_adapter.panel.edit.user'),
    value: 'independent',
    title: t('plugins.general_adapter.panel.edit.user'),
    description: t('plugins.general_adapter.panel.edit.useThisUserS'),
    icon: 'database',
  },
  {
    label: t('plugins.general_adapter.panel.edit.directControl'),
    value: 'native',
    title: t('plugins.general_adapter.panel.edit.directControl'),
    description: t('plugins.general_adapter.panel.edit.useScriptSCurrent'),
    icon: 'setting',
  },
])
</script>

<template>
  <div class="general-page">
    <div v-if="result?.scriptName && panel.openScriptSettings" class="general-owner">
      {{ labels('script') }}
      <a role="link" tabindex="0" @click="openOwner" @keydown.enter.prevent="openOwner">{{
        result.scriptName
      }}</a>
    </div>
    <BasicInfoBlock :panel="panel" />
    <SectionCard variant="plain">
      <a-space direction="vertical" class="rotation" :size="16">
        <a-radio-group class="rotation-mode" :value="enabled" :disabled="disabled"
          button-style="solid" @change="save({ enabled: $event.target.value })">
          <a-radio-button :value="false">{{ labels('fixed') }}</a-radio-button>
          <a-radio-button :value="true">{{ labels('weekly') }}</a-radio-button>
        </a-radio-group>
        <template v-if="enabled">
          <div class="rotation-settings">
            <label>{{ labels('reset') }}
              <input type="time" required :value="reset" :disabled="disabled" @change="changeTime" />
            </label>
            <a-button type="primary" :disabled="disabled || !panel.startNativeSession" @click="editDay">
              {{ labels('gotoConfig') }} · {{ labels('week.' + selected) }}
            </a-button>
          </div>
          <div class="weekdays">
            <button v-for="day in weekdays" :key="day" type="button"
              :aria-pressed="day === selected" :disabled="disabled" @click="save({ edit_day: day })">
              <strong>{{ labels('week.' + day) }}</strong>
              <span v-if="!busy && !error" :class="{ ready: configured(day) }">
                {{ labels(configured(day) ? 'configured' : 'unconfigured') }}
              </span>
            </button>
          </div>
          <a-alert v-if="error" type="error" show-icon :message="error" />
          <a-alert type="info" show-icon :message="labels('intro')" />
        </template>
      </a-space>
    </SectionCard>
    <ConfigSourceBlock v-if="!enabled"
      :panel="panel"
      :options="generalConfigModeOptions"
      :base-binding="{ group: 'info', field: 'mode' }"
      :show-quick-config="false"
      :alert-message="t('plugins.general_adapter.panel.edit.generalConfigSourceHint')"
    />
    <ScriptHooksBlock :panel="panel" />
    <NotifyBlock :panel="panel" />
    <GameBindingBlock :panel="panel" />
  </div>
</template>
<style scoped>
.general-owner {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
  color: var(--ant-color-text-secondary);
}
[data-plugin-id='general_adapter'] .general-owner a {
  overflow-wrap: anywhere;
}
.rotation { width: 100%; }
.rotation-settings, .rotation-settings label { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }
.weekdays { display: grid; grid-template-columns: repeat(auto-fit, minmax(92px, 1fr)); gap: 8px; }
.weekdays button, input[type='time'] {
  border: 1px solid var(--ant-color-border);
  border-radius: var(--ant-border-radius);
  background: var(--ant-color-bg-container);
  color: var(--ant-color-text);
  padding: 8px 10px;
}
.weekdays button { display: grid; gap: 4px; cursor: pointer; }
.weekdays button[aria-pressed='true'] { background: var(--ant-color-primary-bg); border-color: var(--ant-color-primary); color: var(--ant-color-primary); }
.weekdays button:disabled { cursor: not-allowed; opacity: 0.65; }
.weekdays span { font-size: 12px; color: var(--ant-color-text-secondary); }
.weekdays .ready { color: var(--ant-color-success); }
</style>
