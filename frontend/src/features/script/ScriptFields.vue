<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { useI18n } from 'vue-i18n'
import { FieldLabelWithHint, SectionCard } from '@auto-mas/ui'
import type { ScriptForm } from './useScriptForm'
import { PathPickerField, SwitchTile } from '@auto-mas/ui'
import { DeleteOutlined, QuestionCircleOutlined } from '@ant-design/icons-vue'

const { t } = useI18n()
const props = defineProps<{ form: ScriptForm }>()
const {
  formData,
  generalConfig,
  rules,
  handleChange,
  selectScriptPath,
  selectConfigPath,
  selectTrackProcessExe,
  clearTrackProcessExe,
} = props.form
</script>

<template>
  <!-- 基础配置 -->
  <SectionCard variant="plain" :title="t('plugins.general_adapter.panel.edit.scriptConfiguration')">
    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item name="scriptPath" :rules="rules.scriptPath">
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.mainProgramPath')"
              variant="form"
            />
          </template>
          <PathPickerField
            v-model="formData.scriptPath"
            size="middle"
            mode="file"
            :placeholder="t('plugins.general_adapter.panel.edit.pickScriptSMain')"
            :pick-label="t('plugins.general_adapter.panel.edit.pickFile')"
            @pick="selectScriptPath"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.launchArguments')"
              :hint="t('plugins.general_adapter.panel.edit.extraArgumentsUsedWhen')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.script.arguments"
            :placeholder="t('plugins.general_adapter.panel.edit.enterScriptLaunchArguments')"
            class="modern-input"
            @blur="handleChange('script', 'arguments', generalConfig.script.arguments)"
          />
        </a-form-item>
      </a-col>
    </a-row>
    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item name="configPath" :rules="rules.configPath">
          <template #label>
            <a-tooltip
              :title="
                generalConfig.script.config_path_mode === 'Folder'
                  ? t('plugins.general_adapter.panel.edit.pathFolderHoldingScript')
                  : t('plugins.general_adapter.panel.edit.pathScriptConfigurationFile')
              "
            >
              <span class="form-label">
                {{ t('plugins.general_adapter.panel.edit.configurationFilePath') }}
                <QuestionCircleOutlined class="help-icon" />
              </span>
            </a-tooltip>
          </template>
          <PathPickerField
            v-model="formData.configPath"
            size="middle"
            :mode="generalConfig.script.config_path_mode === 'Folder' ? 'folder' : 'file'"
            :placeholder="
              generalConfig.script.config_path_mode === 'Folder'
                ? t('plugins.general_adapter.panel.edit.pickConfigurationFolder')
                : t('plugins.general_adapter.panel.edit.pickConfigurationFile')
            "
            :pick-label="
              generalConfig.script.config_path_mode === 'Folder'
                ? t('plugins.general_adapter.panel.edit.pickFolder')
                : t('plugins.general_adapter.panel.edit.pickFile')
            "
            @pick="selectConfigPath"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.configurationFileType')"
              variant="form"
            />
          </template>
          <a-select
            :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
            :get-popup-container="resolvePluginPopupContainer"
            v-model:value="generalConfig.script.config_path_mode"
            @change="handleChange('script', 'config_path_mode', $event)"
          >
            <a-select-option value="File">{{
              t('plugins.general_adapter.panel.edit.singleFile')
            }}</a-select-option>
            <a-select-option value="Folder">{{
              t('plugins.general_adapter.panel.edit.folder')
            }}</a-select-option>
          </a-select>
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.whenConfigurationFileUpdated')"
              variant="form"
            />
          </template>
          <a-select
            :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
            :get-popup-container="resolvePluginPopupContainer"
            v-model:value="generalConfig.script.update_config_mode"
            @change="handleChange('script', 'update_config_mode', $event)"
          >
            <a-select-option value="Never">{{
              t('plugins.general_adapter.panel.edit.never')
            }}</a-select-option>
            <a-select-option value="Success">{{
              t('plugins.general_adapter.panel.edit.success')
            }}</a-select-option>
            <a-select-option value="Failure">{{
              t('plugins.general_adapter.panel.edit.failure')
            }}</a-select-option>
            <a-select-option value="Always">{{
              t('plugins.general_adapter.panel.edit.always')
            }}</a-select-option>
          </a-select>
        </a-form-item>
      </a-col>
    </a-row>
    <a-row :gutter="[24, 12]" class="switch-tile-row">
      <a-col :xs="24" :md="12">
        <SwitchTile
          v-model:checked="generalConfig.script.if_track_process"
          :title="t('plugins.general_adapter.panel.edit.trackChildProcesses')"
          :description="t('plugins.general_adapter.panel.edit.treatScriptAsFinished')"
          @change="handleChange('script', 'if_track_process', $event)"
        />
      </a-col>
    </a-row>
    <!-- 追踪子进程配置 -->
    <a-row v-if="generalConfig.script.if_track_process" :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.nameTrackedProcess')"
              :hint="t('plugins.general_adapter.panel.edit.nameProcessTrackOpen')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.script.track_process_name"
            :placeholder="t('plugins.general_adapter.panel.edit.enterProcessNameTrack')"
            class="modern-input"
            @blur="
              handleChange('script', 'track_process_name', generalConfig.script.track_process_name)
            "
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.pathTrackedProcess')"
              :hint="t('plugins.general_adapter.panel.edit.executablePathProcessTrack')"
              variant="form"
            />
          </template>
          <PathPickerField
            v-model="generalConfig.script.track_process_exe"
            size="middle"
            mode="file"
            :placeholder="t('plugins.general_adapter.panel.edit.pickProcessExecutablePath')"
            :pick-label="t('plugins.general_adapter.panel.edit.pickFile')"
            @pick="selectTrackProcessExe"
          >
            <template #after-pick>
              <a-button
                danger
                :aria-label="t('plugins.general_adapter.panel.edit.clearPath')"
                @click="clearTrackProcessExe"
              >
                <template #icon>
                  <DeleteOutlined />
                </template>
              </a-button>
            </template>
          </PathPickerField>
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.trackedProcessCommandLine')"
              :hint="t('plugins.general_adapter.panel.edit.commandLineProcessTrack')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.script.track_process_cmdline"
            :placeholder="t('plugins.general_adapter.panel.edit.enterProcessCommandLine')"
            class="modern-input"
            @blur="
              handleChange(
                'script',
                'track_process_cmdline',
                generalConfig.script.track_process_cmdline
              )
            "
          />
        </a-form-item>
      </a-col>
    </a-row>
  </SectionCard>
</template>
