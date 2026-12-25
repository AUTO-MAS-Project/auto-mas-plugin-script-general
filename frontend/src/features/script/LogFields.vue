<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { useI18n } from 'vue-i18n'
import { FieldLabelWithHint, SectionCard } from '@auto-mas/ui'
import type { ScriptForm } from './useScriptForm'
import { PathPickerField } from '@auto-mas/ui'
import { computed } from 'vue'
import { QuestionCircleOutlined } from '@ant-design/icons-vue'
import LogTimestampSelector from './components/LogTimestampSelector.vue'
import LogHookConfig from './components/LogHookConfig.vue'
import PushLogConfig from './components/PushLogConfig.vue'
import { validateRegexPattern } from './logRegex'

const { t } = useI18n()
const props = defineProps<{ form: ScriptForm }>()
const { formData, generalConfig, rules, handleChange, selectLogPath } = props.form
const logTimeFormatPreview = computed(() => {
  const format = formData.logTimeFormat || ''
  if (!format.trim()) {
    return t('plugins.general_adapter.panel.log.timeExample')
  }

  const tokenMap: Record<string, string> = {
    '%Y': '2025',
    '%m': '07',
    '%d': '16',
    '%H': '14',
    '%M': '30',
    '%S': '45',
    '%f': '123456',
    '%A': 'Wednesday',
    '%a': 'Wed',
    '%B': 'July',
    '%b': 'Jul',
  }

  return format
    .replace(/%%/g, '__PERCENT__')
    .replace(/%[YmdHMSfAabB]/g, token => tokenMap[token] ?? token)
    .replace(/__PERCENT__/g, '%')
})

const hasFractionalSecondToken = computed(() => {
  const format = formData.logTimeFormat || ''
  return /(^|[^%])%f/.test(format)
})

// ==================== 成功/失败标志匹配模式 ====================
const logSignModeTip = computed(() => t('plugins.general_adapter.panel.log.modeTip'))

const successLogPlaceholder = computed(() =>
  generalConfig.script.success_log_mode === 'Regex'
    ? t('plugins.general_adapter.panel.log.successRegex')
    : t('plugins.general_adapter.panel.log.successKeywords')
)

const errorLogPlaceholder = computed(() =>
  generalConfig.script.error_log_mode === 'Regex'
    ? t('plugins.general_adapter.panel.log.errorRegex')
    : t('plugins.general_adapter.panel.log.errorKeywords')
)

// 正则模式下给出编辑期语法提示；后端仍是唯一判据，非法正则只是永不命中
const successLogRegexError = computed(() => {
  if (generalConfig.script.success_log_mode !== 'Regex') return null
  const error = validateRegexPattern(generalConfig.script.success_log)
  return error ? t('plugins.general_adapter.panel.log.syntax', { error }) : null
})

const errorLogRegexError = computed(() => {
  if (generalConfig.script.error_log_mode !== 'Regex') return null
  const error = validateRegexPattern(generalConfig.script.error_log)
  return error ? t('plugins.general_adapter.panel.log.syntax', { error }) : null
})
</script>

<template>
  <SectionCard variant="plain" :title="t('plugins.general_adapter.panel.scheduler.log.title')">
    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item name="logPath" :rules="rules.logPath">
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.logFilePath')"
              variant="form"
            />
          </template>
          <PathPickerField
            v-model="formData.logPath"
            size="middle"
            mode="file"
            :placeholder="t('plugins.general_adapter.panel.edit.pickLogFile')"
            :pick-label="t('plugins.general_adapter.panel.edit.pickFile')"
            @pick="selectLogPath"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <span class="form-label">
              {{ t('plugins.general_adapter.panel.edit.logFileNameFormat') }}
              <a-tooltip :title="t('plugins.general_adapter.panel.edit.formatLogFileName')">
                <QuestionCircleOutlined class="help-icon" />
              </a-tooltip>
              <a-tooltip :title="t('plugins.general_adapter.panel.edit.mxuLogsNamedBy')">
                <QuestionCircleOutlined class="help-icon" style="margin-left: 2px" />
              </a-tooltip>
            </span>
          </template>
          <a-input
            v-model:value="generalConfig.script.log_path_format"
            :placeholder="t('plugins.general_adapter.panel.edit.logFileNameFormat2')"
            class="modern-input"
            @blur="handleChange('script', 'log_path_format', generalConfig.script.log_path_format)"
          />
        </a-form-item>
      </a-col>
    </a-row>

    <LogTimestampSelector
      :form-data="formData"
      :log-file-path="formData.logPath"
      :handle-change="handleChange"
      :rules="rules"
    />

    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item name="logTimeFormat" :rules="rules.logTimeFormat">
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.logTimestampFormat')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="formData.logTimeFormat"
            :placeholder="t('plugins.general_adapter.panel.edit.enterScriptLogTimestamp')"
            class="modern-input"
            @blur="handleChange('script', 'log_time_format', formData.logTimeFormat)"
          />
          <div class="format-preview">
            {{ t('plugins.general_adapter.panel.edit.examplePreview')
            }}<span class="format-preview-value">{{ logTimeFormatPreview }}</span>
          </div>
          <div v-if="hasFractionalSecondToken" class="format-preview-tip">
            {{ t('plugins.general_adapter.panel.edit.tipFAcceptsBoth') }}
            {{ t('plugins.general_adapter.panel.edit.k123456DigitCountLog') }}
          </div>
        </a-form-item>
      </a-col>
    </a-row>

    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.successLog')"
              :hint="t('plugins.general_adapter.panel.edit.whenSetIfAny')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.script.success_log"
            :placeholder="successLogPlaceholder"
            class="modern-input"
            @blur="handleChange('script', 'success_log', generalConfig.script.success_log)"
          >
            <template #addonBefore>
              <a-tooltip :title="logSignModeTip">
                <a-select
                  :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
                  :get-popup-container="resolvePluginPopupContainer"
                  v-model:value="generalConfig.script.success_log_mode"
                  class="log-sign-mode-select"
                  @change="handleChange('script', 'success_log_mode', $event)"
                >
                  <a-select-option value="Split">{{
                    t('plugins.general_adapter.panel.edit.keyword2')
                  }}</a-select-option>
                  <a-select-option value="Regex">{{
                    t('plugins.general_adapter.panel.edit.regex')
                  }}</a-select-option>
                </a-select>
              </a-tooltip>
            </template>
          </a-input>
          <div v-if="successLogRegexError" class="log-sign-regex-error">
            {{ successLogRegexError }}
          </div>
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item name="errorLog" :rules="rules.errorLog">
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.failureLog')"
              :hint="t('plugins.general_adapter.panel.edit.ifFailureLogAppears')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="formData.errorLog"
            :placeholder="errorLogPlaceholder"
            class="modern-input"
            @blur="handleChange('script', 'error_log', formData.errorLog)"
          >
            <template #addonBefore>
              <a-tooltip :title="logSignModeTip">
                <a-select
                  :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
                  :get-popup-container="resolvePluginPopupContainer"
                  v-model:value="generalConfig.script.error_log_mode"
                  class="log-sign-mode-select"
                  @change="handleChange('script', 'error_log_mode', $event)"
                >
                  <a-select-option value="Split">{{
                    t('plugins.general_adapter.panel.edit.keyword2')
                  }}</a-select-option>
                  <a-select-option value="Regex">{{
                    t('plugins.general_adapter.panel.edit.regex')
                  }}</a-select-option>
                </a-select>
              </a-tooltip>
            </template>
          </a-input>
          <div v-if="errorLogRegexError" class="log-sign-regex-error">
            {{ errorLogRegexError }}
          </div>
        </a-form-item>
      </a-col>
    </a-row>

    <LogHookConfig
      v-model:enabled="generalConfig.script.log_hook_enabled"
      v-model:rules="generalConfig.script.log_hook_rules"
      @change="(group, key, value) => handleChange(group, key, value)"
    />
    <PushLogConfig
      v-model:enabled="generalConfig.script.push_log_enabled"
      v-model:patterns="generalConfig.script.push_log_patterns"
      :log-path="generalConfig.script.log_path"
      @change="(group, key, value) => handleChange(group, key, value)"
    />
  </SectionCard>
</template>
<style scoped>
.switch-tile-row {
  margin-bottom: 16px;
}

.format-preview {
  margin-top: 8px;
  color: var(--ant-color-text-secondary);
  font-size: 13px;
}

.format-preview-value {
  color: var(--ant-color-text);
  font-family:
    ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New',
    monospace;
}

.format-preview-tip {
  margin-top: 8px;
  color: var(--ant-color-text-secondary);
  font-size: 12px;
  line-height: 1.5;
  padding: 8px 10px;
  border-radius: 6px;
  border-left: 3px solid var(--ant-color-primary);
  background: var(--ant-color-primary-bg);
}

.log-sign-mode-select {
  width: 88px;
}

.log-sign-regex-error {
  margin-top: 6px;
  color: var(--ant-color-error);
  font-size: 12px;
  line-height: 1.5;
}
</style>
