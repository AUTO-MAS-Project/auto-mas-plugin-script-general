<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { FieldLabelWithHint } from '@auto-mas/ui'
import { useI18n } from 'vue-i18n'
import { BookOutlined, BugOutlined, QuestionCircleOutlined } from '@ant-design/icons-vue'
import { ref, watch } from 'vue'
import LogRuleCard from './LogRuleCard.vue'
import type { PushLogPattern, PushLogPatternType } from '../composables/usePushLogPatterns'

const { t } = useI18n()

const props = defineProps<{
  modelValue: PushLogPattern
  index: number
}>()

const emit = defineEmits<{
  'update:modelValue': [value: PushLogPattern]
  'type-change': [type: PushLogPatternType]
  remove: []
  debug: []
  'open-docs': [key: 'split' | 'regex' | 'expression' | 'multiline']
}>()

const local = ref<PushLogPattern>({ ...props.modelValue })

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

const onTypeChange = (type: PushLogPatternType) => {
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

const onLogTypeChange = (logType: string) => {
  local.value.logType = logType
  commit()
}

const getLogTypeHint = (logType: string | undefined): string => {
  if (logType === '失败') {
    return t('plugins.general_adapter.panel.log.failedOnly')
  }
  return t('plugins.general_adapter.panel.log.always')
}

const getPatternTypeHint = (type: PushLogPatternType): string => {
  if (type === 'split') {
    return t('plugins.general_adapter.panel.edit.filterLinesByKeyword')
  }
  if (type === 'regex') {
    return t('plugins.general_adapter.panel.edit.matchLineRegexThen')
  }
  return t('plugins.general_adapter.panel.edit.extractFieldsFromWindow')
}

const getPatternTypeLabel = (type: PushLogPatternType): string => {
  if (type === 'split') return t('plugins.general_adapter.panel.edit.stringSplitting')
  if (type === 'regex') return t('plugins.general_adapter.panel.edit.expression')
  return t('plugins.general_adapter.panel.edit.multiLineAggregation')
}

const typeOptions = [
  { value: 'split', label: t('plugins.general_adapter.panel.edit.stringSplitting') },
  { value: 'regex', label: t('plugins.general_adapter.panel.edit.expression') },
  { value: 'multiline', label: t('plugins.general_adapter.panel.edit.multiLineAggregation') },
]

const logTypeOptions = [
  { value: '普通', label: t('plugins.general_adapter.panel.edit.normal'), color: 'primary' },
  { value: '失败', label: t('plugins.general_adapter.panel.edit.failed'), color: 'error' },
]
</script>

<template>
  <LogRuleCard
    :name="local.name"
    :index="index"
    :enabled="local.enabled !== false"
    show-debug
    @update:name="onNameChange"
    @update:enabled="onEnabledChange"
    @remove="emit('remove')"
    @debug="emit('debug')"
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

    <template #header-extra>
      <a-radio-group
        :value="local.logType || '普通'"
        size="small"
        class="rule-log-type-group"
        @change="(e: any) => onLogTypeChange(e.target.value)"
      >
        <a-radio-button
          v-for="opt in logTypeOptions"
          :key="opt.value"
          :value="opt.value"
          :class="`is-${opt.color}`"
        >
          {{ opt.label }}
        </a-radio-button>
      </a-radio-group>
    </template>

    <template #debug-icon>
      <BugOutlined />
    </template>

    <!-- 字符串切割 -->
    <template v-if="local.type === 'split'">
      <a-row :gutter="16">
        <a-col :span="24">
          <a-form-item class="compact-form-item">
            <template #label>
              <a-tooltip
                :title="t('plugins.general_adapter.panel.edit.requiredEmptyValueDisables2')"
              >
                <span class="form-label">
                  {{ t('plugins.general_adapter.panel.edit.keyword') }}
                  <QuestionCircleOutlined class="help-icon" />
                  <span class="doc-link" @click.stop="$emit('open-docs', 'split')">
                    <BookOutlined />
                    {{ t('plugins.general_adapter.panel.edit.documentation') }}
                  </span>
                </span>
              </a-tooltip>
            </template>
            <a-input
              v-model:value="local.match"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleTaskDoneSuccess')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col :span="12">
          <a-form-item class="compact-form-item">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.leadingKeyword')"
                :hint="t('plugins.general_adapter.panel.edit.cutFromStartLine')"
                variant="form"
              />
            </template>
            <div class="inline-checkbox-row">
              <a-input
                v-model:value="local.head"
                :placeholder="t('plugins.general_adapter.panel.edit.leaveEmptySkipLeading')"
                size="middle"
                @blur="commit"
              />
              <a-checkbox v-model:checked="local.headInclude" @change="commit">{{
                t('plugins.general_adapter.panel.edit.include')
              }}</a-checkbox>
            </div>
          </a-form-item>
        </a-col>
        <a-col :span="12">
          <a-form-item class="compact-form-item">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.trailingKeyword')"
                :hint="t('plugins.general_adapter.panel.edit.cutFromKeywordEnd')"
                variant="form"
              />
            </template>
            <div class="inline-checkbox-row">
              <a-input
                v-model:value="local.tail"
                :placeholder="t('plugins.general_adapter.panel.edit.leaveEmptySkipTrailing')"
                size="middle"
                @blur="commit"
              />
              <a-checkbox v-model:checked="local.tailInclude" @change="commit">{{
                t('plugins.general_adapter.panel.edit.include')
              }}</a-checkbox>
            </div>
          </a-form-item>
        </a-col>
      </a-row>
    </template>

    <!-- 正则 -->
    <template v-else-if="local.type === 'regex'">
      <a-row :gutter="16">
        <a-col :span="24">
          <a-form-item class="compact-form-item">
            <template #label>
              <a-tooltip
                :title="t('plugins.general_adapter.panel.edit.requiredEmptyValueDisables4')"
              >
                <span class="form-label">
                  {{ t('plugins.general_adapter.panel.edit.matchPattern') }}
                  <QuestionCircleOutlined class="help-icon" />
                  <span class="doc-link" @click.stop="$emit('open-docs', 'regex')">
                    <BookOutlined />
                    {{ t('plugins.general_adapter.panel.edit.documentation') }}
                  </span>
                </span>
              </a-tooltip>
            </template>
            <a-input
              v-model:value="local.match"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleTaskRun')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col :span="24">
          <a-form-item class="compact-form-item">
            <template #label>
              <a-tooltip :title="t('plugins.general_adapter.panel.edit.expressionSyntaxHint')">
                <span class="form-label">
                  {{ t('plugins.general_adapter.panel.edit.extractionPattern') }}
                  <QuestionCircleOutlined class="help-icon" />
                  <span class="doc-link" @click.stop="$emit('open-docs', 'expression')">
                    <BookOutlined />
                    {{ t('plugins.general_adapter.panel.edit.documentation') }}
                  </span>
                </span>
              </a-tooltip>
            </template>
            <a-input
              v-model:value="local.extract"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleTaskRunS')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
      </a-row>
    </template>

    <!-- 多行聚合 -->
    <template v-else>
      <a-row :gutter="16">
        <a-col :span="12">
          <a-form-item class="compact-form-item">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.startPattern')"
                :hint="t('plugins.general_adapter.panel.edit.requiredEmptyValueDisables')"
                variant="form"
              />
            </template>
            <a-input
              v-model:value="local.start"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleFullRunStarted')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col :span="12">
          <a-form-item class="compact-form-item">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.endPattern')"
                :hint="t('plugins.general_adapter.panel.edit.lineMatchingThisPattern')"
                variant="form"
              />
            </template>
            <a-input
              v-model:value="local.end"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleTaskFinished')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col :span="20">
          <a-form-item class="compact-form-item">
            <template #label>
              <a-tooltip :title="t('plugins.general_adapter.panel.edit.windowExtractionHint')">
                <span class="form-label">
                  {{ t('plugins.general_adapter.panel.edit.extractionPattern') }}
                  <QuestionCircleOutlined class="help-icon" />
                  <span class="doc-link" @click.stop="$emit('open-docs', 'expression')">
                    <BookOutlined />
                    {{ t('plugins.general_adapter.panel.edit.documentation') }}
                  </span>
                </span>
              </a-tooltip>
            </template>
            <a-input
              v-model:value="local.extract"
              :placeholder="t('plugins.general_adapter.panel.edit.exampleStartSEnd')"
              size="middle"
              @blur="commit"
            />
          </a-form-item>
        </a-col>
        <a-col :span="4">
          <a-form-item class="compact-form-item">
            <template #label>
              <a-tooltip :title="t('plugins.general_adapter.panel.edit.maximumLinesWindowBefore')">
                <span class="form-label">{{
                  t('plugins.general_adapter.panel.edit.maximumLines')
                }}</span>
              </a-tooltip>
            </template>
            <a-input-number
              v-model:value="local.maxLines"
              :min="2"
              :step="1"
              size="middle"
              style="width: 100%"
              @blur="commit"
              @change="commit"
            />
          </a-form-item>
        </a-col>
      </a-row>
    </template>

    <template #footer>
      <div class="rule-footer-content">
        <div class="footer-left">
          <span class="footer-type-tag">{{ getPatternTypeLabel(local.type) }}</span>
          <span class="footer-hint">{{ getPatternTypeHint(local.type) }}</span>
        </div>
        <div class="footer-right">
          <a-tag size="small" :color="local.logType === '失败' ? 'error' : 'processing'">
            {{ local.logType || t('plugins.general_adapter.panel.edit.normal') }}
          </a-tag>
          <span class="footer-hint">{{ getLogTypeHint(local.logType) }}</span>
        </div>
      </div>
    </template>
  </LogRuleCard>
</template>

<style scoped>
.rule-type-select {
  width: 120px;
}

[data-plugin-id='general_adapter'] .rule-log-type-group :deep(.ant-radio-button-wrapper) {
  padding: 0 8px;
  font-size: 12px;
}

[data-plugin-id='general_adapter']
  .rule-log-type-group
  :deep(.ant-radio-button-wrapper-checked.is-primary) {
  color: var(--ant-color-primary);
  background: var(--ant-color-primary-bg);
}

[data-plugin-id='general_adapter']
  .rule-log-type-group
  :deep(.ant-radio-button-wrapper-checked.is-error) {
  color: var(--ant-color-error);
  background: var(--ant-color-error-bg);
}

.compact-form-item {
  margin-bottom: 16px;
}

[data-plugin-id='general_adapter'] .compact-form-item :deep(.ant-form-item-label > label) {
  font-size: 13px;
}

.inline-checkbox-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

[data-plugin-id='general_adapter'] .inline-checkbox-row .ant-input {
  flex: 1;
  min-width: 0;
}

[data-plugin-id='general_adapter'] .inline-checkbox-row .ant-checkbox-wrapper {
  flex-shrink: 0;
  white-space: nowrap;
}

.rule-footer-content {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.footer-left,
.footer-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  line-height: 1.6;
}

.footer-right {
  justify-content: flex-end;
}

.footer-type-tag {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  font-size: 12px;
  line-height: 20px;
  border: 1px solid var(--ant-color-border);
  border-radius: 4px;
  color: var(--ant-color-text-secondary);
  background: transparent;
  white-space: nowrap;
}

.footer-hint {
  font-size: 12px;
  color: var(--ant-color-text-secondary);
}

.form-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.help-icon {
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
}

.doc-link {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: 8px;
  color: var(--ant-color-primary);
  font-size: 12px;
  cursor: pointer;
}

.doc-link:hover {
  text-decoration: underline;
}
</style>
