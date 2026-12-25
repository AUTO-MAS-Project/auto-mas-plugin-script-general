import { useI18n } from 'vue-i18n'
import { reactive } from 'vue'
import type { createGeneralScriptDraft } from './draft'

export function useScriptFields(generalConfig: ReturnType<typeof createGeneralScriptDraft>) {
  const { t } = useI18n()
  const formData = reactive({
    get name() {
      return generalConfig.info.name
    },
    set name(value) {
      generalConfig.info.name = value
    },
    get rootPath() {
      return generalConfig.info.root_path
    },
    set rootPath(value) {
      generalConfig.info.root_path = value
    },
    get scriptPath() {
      return generalConfig.script.script_path
    },
    set scriptPath(value) {
      generalConfig.script.script_path = value
    },
    get configPath() {
      return generalConfig.script.config_path
    },
    set configPath(value) {
      generalConfig.script.config_path = value
    },
    get logPath() {
      return generalConfig.script.log_path
    },
    set logPath(value) {
      generalConfig.script.log_path = value
    },
    get logTimeStart() {
      return generalConfig.script.log_time_start
    },
    set logTimeStart(value) {
      generalConfig.script.log_time_start = value
    },
    get logTimeEnd() {
      return generalConfig.script.log_time_end
    },
    set logTimeEnd(value) {
      generalConfig.script.log_time_end = value
    },
    get logTimeFormat() {
      return generalConfig.script.log_time_format
    },
    set logTimeFormat(value) {
      generalConfig.script.log_time_format = value
    },
    get errorLog() {
      return generalConfig.script.error_log
    },
    set errorLog(value) {
      generalConfig.script.error_log = value
    },
  })
  const rules = {
    name: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.enterScriptName'),
        trigger: 'blur',
      },
    ],
    rootPath: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.pickScriptRootDirectory2'),
        trigger: 'blur',
      },
    ],
    scriptPath: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.pickMainProgramPath'),
        trigger: 'blur',
      },
    ],
    configPath: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.pickConfigurationFilePath'),
        trigger: 'blur',
      },
    ],
    logPath: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.pickLogFilePath'),
        trigger: 'blur',
      },
    ],
    logTimeStart: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.enterWhereLogTimestamp2'),
        trigger: 'blur',
      },
    ],
    logTimeEnd: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.enterWhereLogTimestamp'),
        trigger: 'blur',
      },
    ],
    logTimeFormat: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.enterLogTimestampFormat'),
        trigger: 'blur',
      },
    ],
    errorLog: [
      {
        required: true,
        message: t('plugins.general_adapter.panel.edit.enterFailureLog'),
        trigger: 'blur',
      },
    ],
  }

  return { formData, rules }
}
