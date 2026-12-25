<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { CalendarOutlined } from '@ant-design/icons-vue'
import { usePanel, useScriptNavigation, type PluginPanelContext } from '@auto-mas/host'
import {
  BasicInfoBlock,
  ConfigSourceBlock,
  GameBindingBlock,
  NotifyBlock,
  ScriptHooksBlock,
} from '@auto-mas/blocks'
import { FieldLabelWithHint, SectionCard } from '@auto-mas/ui'
import { useEditorData } from '../shared/useEditorData'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const { openPlans } = useScriptNavigation()
const { t } = useI18n()
const { scriptId, userId } = panel.target
const { result, busy, error } = useEditorData<{
  scriptName: string
  options: { label: string; value: string }[]
}>(panel, '/editor/user/' + scriptId + '/' + userId + '/plans')
const selected = computed(() => String(panel.values.value.info?.plan_id ?? '-'))
const enabled = computed(() => selected.value !== '-')
const planOptions = computed(() => result.value?.options ?? [])
const options = computed(() => [
  { label: t('plugins.general_adapter.panel.plan.universal.fixed'), value: '-' },
  ...planOptions.value,
])
const disabled = computed(() => panel.busy.value || panel.locked.value)

async function selectPlan(value: unknown) {
  if (typeof value !== 'string' || value === selected.value || disabled.value) return
  const saved = await panel.saveConfig([{ group: 'info', field: 'plan_id', value }])
  if (!saved.ok && saved.message) panel.notify('error', saved.message)
}

async function openOwner() {
  if (panel.checkpoint && !(await panel.checkpoint())) return
  panel.openScriptSettings?.()
}

async function goToPlans() {
  if (panel.checkpoint && !(await panel.checkpoint())) return
  openPlans(enabled.value ? selected.value : undefined)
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
      {{ t('plugins.general_adapter.panel.plan.universal.script') }}
      <a role="link" tabindex="0" @click="openOwner" @keydown.enter.prevent="openOwner">{{
        result.scriptName
      }}</a>
    </div>
    <BasicInfoBlock :panel="panel" />
    <ConfigSourceBlock
      :panel="panel"
      :options="generalConfigModeOptions"
      :base-binding="{ group: 'info', field: 'mode' }"
      :show-quick-config="false"
      :alert-message="t('plugins.general_adapter.panel.edit.generalConfigSourceHint')"
    />
    <SectionCard variant="plain">
      <a-form layout="vertical">
        <a-row :gutter="24">
          <a-col :xs="24" :md="12">
            <a-form-item>
              <template #label>
                <FieldLabelWithHint
                  :text="t('plugins.general_adapter.panel.plan.type.universal')"
                  :hint="t('plugins.general_adapter.panel.plan.universal.priority')"
                  variant="form"
                />
              </template>
              <a-select
                :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
                :get-popup-container="resolvePluginPopupContainer"
                class="universal-plan-select"
                size="large"
                :value="selected"
                :options="options"
                :loading="busy"
                :disabled="disabled || busy || Boolean(error)"
                @change="selectPlan"
              />
            </a-form-item>
          </a-col>
          <a-col v-if="enabled || !planOptions.length" :xs="24" :md="12" class="plans-link-col">
            <a-button type="link" class="plans-button" :disabled="busy" @click="goToPlans">
              <template #icon><CalendarOutlined /></template>
              {{ t('plugins.general_adapter.panel.edit.goPlan') }}
            </a-button>
          </a-col>
        </a-row>
        <a-alert v-if="error" type="error" show-icon :message="error" />
      </a-form>
    </SectionCard>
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
.universal-plan-select {
  width: 100%;
}

.plans-link-col {
  display: flex;
  align-items: flex-end;
  padding-bottom: 24px;
}

.plans-button {
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>
