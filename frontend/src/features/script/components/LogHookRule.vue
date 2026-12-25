<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { FieldLabelWithHint } from '@auto-mas/ui'
import { useI18n } from 'vue-i18n'
import { computed, ref, watch } from 'vue'

import { validateRegexPattern } from '../logRegex'
import LogRuleCard from './LogRuleCard.vue'
import type { LogHookRule, LogHookType } from '../composables/useLogHookRules'

const { t } = useI18n()

const props = defineProps<{
  modelValue: LogHookRule
  index: number
}>()

const emit = defineEmits<{
  'update:modelValue': [value: LogHookRule]
  'type-change': [type: LogHookType]
  remove: []
}>()

const local = ref<LogHookRule>({ ...props.modelValue })

watch(
  () => props.modelValue,
  val => {
    local.value = { ...val }
  },
  { deep: true }
)

const commit = () => {
  emit('update:modelValue', { ...local.value })
}

const onTypeChange = (type: LogHookType) => {
  emit('type-change', type)
}

const onEnabledChange = (enabled: boolean) => {
  local.value.enabled = enabled
  commit()
}

const onNameChange = (name: string | undefined) => {
  local.value.name = name
  commit()
}

// 正则语法提示：后端仍是唯一判据，非法正则在运行时只是被跳过
const matchError = computed(() => {
  const error = validateRegexPattern(local.value.match || '')
  return error ? t('plugins.general_adapter.panel.log.syntax', { error }) : null
})

const getTypeHint = (type: LogHookType): string =>
  type === 'drop'
    ? t('plugins.general_adapter.panel.edit.dropWholeLineWhen')
    : t('plugins.general_adapter.panel.edit.rewriteLineMatchPattern')

const typeOptions = [
  { value: 'drop', label: t('plugins.general_adapter.panel.edit.drop') },
  { value: 'replace', label: t('plugins.general_adapter.panel.edit.rewrite') },
]
</script>

<template>
  <LogRuleCard
    :name="local.name"
    :index="index"
    :enabled="local.enabled !== false"
    @update:name="onNameChange"
    @update:enabled="onEnabledChange"
    @remove="emit('remove')"
  >
    <template #type>
      <a-select
        :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
        :get-popup-container="resolvePluginPopupContainer"
        :value="local.type"
        class="rule-type-select"
        size="small"
        @change="onTypeChange"
      >
        <a-select-option v-for="opt in typeOptions" :key="opt.value" :value="opt.value">
          {{ opt.label }}
        </a-select-option>
      </a-select>
    </template>

    <div class="hook-rule-form">
      <a-row :gutter="16">
        <a-col :span="local.type === 'replace' ? 12 : 24">
          <a-form-item
            class="compact-form-item"
            :validate-status="matchError ? 'error' : undefined"
            :help="matchError || undefined"
          >
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.matchPattern')"
                :hint="t('plugins.general_adapter.panel.edit.requiredEmptyValueDisables3')"
                variant="form"
              />
            </template>
            <a-input
              v-model:value="local.match"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleHeartbeatCurrentProgress')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col v-if="local.type === 'replace'" :span="12">
          <a-form-item class="compact-form-item">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.replace')"
                :hint="t('plugins.general_adapter.panel.edit.replacementTextMatchBack')"
                variant="form"
              />
            </template>
            <a-input
              v-model:value="local.replace"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleToken')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
      </a-row>
    </div>

    <template #footer>
      <div class="hook-rule-footer">
        <span class="footer-type-tag">{{
          local.type === 'drop'
            ? t('plugins.general_adapter.panel.edit.drop')
            : t('plugins.general_adapter.panel.edit.rewrite')
        }}</span>
        <span class="footer-hint">{{ getTypeHint(local.type) }}</span>
      </div>
    </template>
  </LogRuleCard>
</template>

<style scoped>
.rule-type-select {
  width: 96px;
}

.hook-rule-form :deep(.compact-form-item) {
  margin-bottom: 0;
}

.hook-rule-footer {
  display: flex;
  align-items: center;
  gap: 8px;
}

.footer-type-tag {
  font-size: 12px;
  color: var(--ant-color-text-secondary);
  background: var(--ant-color-fill-quaternary);
  border-radius: 4px;
  padding: 1px 6px;
}

.footer-hint {
  font-size: 12px;
  color: var(--ant-color-text-tertiary);
}
</style>
