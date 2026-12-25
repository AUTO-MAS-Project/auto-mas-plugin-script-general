<script setup lang="ts">
import { DEFAULT_DROPDOWN_LIST_HEIGHT, resolvePluginPopupContainer } from '@auto-mas/controls'
import { useI18n } from 'vue-i18n'
import { FieldLabelWithHint, SectionCard } from '@auto-mas/ui'
import type { ScriptForm } from './useScriptForm'
import { SwitchTile } from '@auto-mas/ui'
import { QuestionCircleOutlined } from '@ant-design/icons-vue'

const { t } = useI18n()
const props = defineProps<{ form: ScriptForm }>()
const { generalConfig, handleChange, handleGameTypeChange } = props.form
</script>

<template>
  <SectionCard variant="plain" :title="t('plugins.general_adapter.panel.edit.gameConfiguration')">
    <a-row :gutter="24">
      <a-col :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.launchMode')"
              variant="form"
            />
          </template>
          <a-select
            :list-height="DEFAULT_DROPDOWN_LIST_HEIGHT"
            :get-popup-container="resolvePluginPopupContainer"
            v-model:value="generalConfig.game_options.type"
            @change="handleGameTypeChange"
          >
            <a-select-option value="Emulator">{{
              t('plugins.general_adapter.panel.edit.emulator2')
            }}</a-select-option>
            <a-select-option value="Client">{{
              t('plugins.general_adapter.panel.edit.pcClient')
            }}</a-select-option>
            <a-select-option value="URL">{{
              t('plugins.general_adapter.panel.edit.urlProtocolEG')
            }}</a-select-option>
          </a-select>
        </a-form-item>
      </a-col>
      <a-col v-if="generalConfig.game_options.type === 'URL'" :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.url')"
              variant="form"
            />
          </template>
          <a-input-group class="path-input-group">
            <a-input
              v-model:value="generalConfig.game_options.url"
              :placeholder="t('plugins.general_adapter.panel.edit.enterUrlEG')"
              @blur="handleChange('game_options', 'url', generalConfig.game_options.url)"
            />
          </a-input-group>
        </a-form-item>
      </a-col>
      <!-- PC客户端独有的配置 -->
      <a-col v-if="generalConfig.game_options.type === 'Client'" :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.launchArguments')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.game_options.arguments"
            :placeholder="t('plugins.general_adapter.panel.edit.enterLaunchArguments')"
            class="modern-input"
            @blur="handleChange('game_options', 'arguments', generalConfig.game_options.arguments)"
          />
        </a-form-item>
      </a-col>
      <a-col v-if="generalConfig.game_options.type === 'Client'" :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.waitAfterLaunchSeconds')"
              variant="form"
            />
          </template>
          <a-input-number
            v-model:value="generalConfig.game_options.wait_time"
            :min="0"
            :max="9999"
            class="modern-number-input"
            style="width: 100%"
            @blur="handleChange('game_options', 'wait_time', generalConfig.game_options.wait_time)"
          />
        </a-form-item>
      </a-col>
      <!-- 自定义协议独有的选项 -->
      <a-col v-if="generalConfig.game_options.type === 'URL'" :xs="24" :md="12">
        <a-form-item>
          <template #label>
            <FieldLabelWithHint
              :text="t('plugins.general_adapter.panel.edit.processName')"
              :hint="t('plugins.general_adapter.panel.edit.processNameEG')"
              variant="form"
            />
          </template>
          <a-input
            v-model:value="generalConfig.game_options.process_name"
            :placeholder="t('plugins.general_adapter.panel.edit.exampleStarrailExe')"
            class="modern-input"
            @blur="
              handleChange('game_options', 'process_name', generalConfig.game_options.process_name)
            "
          />
        </a-form-item>
      </a-col>
    </a-row>
    <a-row :gutter="[24, 12]" class="switch-tile-row">
      <a-col :xs="24" :md="12">
        <SwitchTile
          v-model:checked="generalConfig.game_options.enabled"
          :title="t('plugins.general_adapter.panel.edit.enableGameRelatedFeatures')"
          :description="t('plugins.general_adapter.panel.edit.whetherAutoMasManages')"
          @change="handleChange('game_options', 'enabled', $event)"
        />
      </a-col>
      <a-col v-if="generalConfig.game_options.type === 'Client'" :xs="24" :md="12">
        <SwitchTile
          v-model:checked="generalConfig.game_options.if_force_close"
          :title="t('plugins.general_adapter.panel.edit.forceGameClose')"
          @change="handleChange('game_options', 'if_force_close', $event)"
        />
      </a-col>
    </a-row>
  </SectionCard>
</template>
