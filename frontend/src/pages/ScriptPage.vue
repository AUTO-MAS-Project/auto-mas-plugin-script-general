<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { PathPickerField, SectionCard, FieldLabelWithHint } from '@auto-mas/ui'
import { GameBindingBlock } from '@auto-mas/blocks'
import { useScriptForm } from '../features/script/useScriptForm'
import ScriptTemplateBlock from '../features/script/ScriptTemplateBlock.vue'
import ProjectHintBlock from '../features/script/ProjectHintBlock.vue'
import ScriptFields from '../features/script/ScriptFields.vue'
import LogFields from '../features/script/LogFields.vue'
import GameFields from '../features/script/GameFields.vue'
import ScriptRunLimitsSection from '../features/script/components/ScriptRunLimitsSection.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const { t } = useI18n()
const form = useScriptForm(panel)
const { formData, generalConfig, rules, handleChange, selectRootPath, mfwHint } = form
</script>

<template>
  <a-form
    class="general-page"
    layout="vertical"
    :model="formData"
    :rules="rules"
    :disabled="panel.locked.value || panel.busy.value"
  >
    <SectionCard variant="plain" :title="t('plugins.general_adapter.panel.edit.basicInfo')">
      <template #actions
        ><ScriptTemplateBlock v-if="panel.shareAuthorization" :panel="panel"
      /></template>
      <a-row :gutter="24">
        <a-col :xs="24" :md="12">
          <a-form-item name="name" :label="t('plugins.general_adapter.panel.edit.scriptName')">
            <a-input
              v-model:value="formData.name"
              :placeholder="t('plugins.general_adapter.panel.edit.enterScriptName')"
              @blur="handleChange('info', 'name', formData.name)"
            />
          </a-form-item>
        </a-col>
        <a-col :xs="24" :md="12">
          <a-form-item name="rootPath" :rules="rules.rootPath">
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.general_adapter.panel.edit.scriptRootDirectory')"
                :hint="t('plugins.general_adapter.panel.edit.rootDirectoryScriptEvery')"
                variant="form"
              />
            </template>
            <PathPickerField
              v-model="formData.rootPath"
              size="middle"
              mode="folder"
              :placeholder="t('plugins.general_adapter.panel.edit.pickScriptRootDirectory2')"
              :pick-label="t('plugins.general_adapter.panel.edit.pickFolder')"
              @pick="selectRootPath"
            />
          </a-form-item>
        </a-col>
      </a-row>
    </SectionCard>
    <ScriptFields :form="form" />
    <LogFields :form="form" />
    <GameFields :form="form" />
    <GameBindingBlock :panel="panel" />
    <!-- 运行配置 -->
    <SectionCard variant="plain" :title="t('plugins.general_adapter.panel.edit.runConfiguration')">
      <ScriptRunLimitsSection
        v-model:hard-time-limit="generalConfig.run.hard_time_limit"
        v-model:daily-limit="generalConfig.run.proxy_times_limit"
        v-model:retry-limit="generalConfig.run.run_times_limit"
        v-model:timeout="generalConfig.run.run_time_limit"
        :daily-hint="t('plugins.general_adapter.panel.edit.skipRunOnceThis')"
        :retry-label="t('plugins.general_adapter.panel.edit.retryLimit')"
        enhanced
        :retry-hint="t('plugins.general_adapter.panel.edit.ifRunStillUnfinished')"
        :timeout-hint="t('plugins.general_adapter.panel.edit.treatRunAsTimed')"
        @save="key => handleChange('run', key, generalConfig.run[key])"
      />
    </SectionCard>
  </a-form>
  <ProjectHintBlock ref="mfwHint" :panel="panel" />
</template>
