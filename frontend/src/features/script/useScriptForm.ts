import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  checkLocalLogFile,
  executableFilters,
  provideScriptLogPreview,
  scriptAppDataPath,
  type PluginPanelChange,
  type PluginPanelContext,
  type PluginPanelPickPathOptions,
  type PluginPanelValue,
  type PluginPanelConfig,
} from '@auto-mas/host'
import { createGeneralScriptDraft } from './draft'
import { createDraftSync } from './draftSync'
import { useScriptFields } from './fields'
import { generalPathLocation, generalLogPathRelation, pathUtils, pickGeneralLogFile } from './paths'

export type ScriptForm = ReturnType<typeof useScriptForm>
type ScriptPath = 'script_path' | 'config_path' | 'track_process_exe'
type ProjectHint = {
  cancel: () => void
  detect: (path: string, saving: Promise<boolean>) => Promise<void>
}

export function useScriptForm(panel: PluginPanelContext) {
  const { t } = useI18n()
  const mfwHint = ref<ProjectHint | null>(null)
  const generalConfig = reactive(createGeneralScriptDraft())
  const { info, script } = generalConfig
  const values: PluginPanelConfig = generalConfig
  const { formData, rules } = useScriptFields(generalConfig)
  const { trackPathSave, applyNormalizedPath } = provideScriptLogPreview(panel, () => ({
    path: script.log_path,
    root: info.root_path,
    format: script.log_path_format,
  }))

  const sync = createDraftSync(values, applyNormalizedPath)
  watch(panel.values, value => sync.read(value), { immediate: true, deep: true })

  async function persist(changes: PluginPanelChange[]): Promise<boolean> {
    if (!changes.length) return true
    if (panel.locked.value) return false
    sync.begin(changes)
    try {
      const saved = await panel.saveConfig(changes)
      if (saved.ok) {
        sync.read(panel.values.value, changes)
        return true
      }
      if (saved.message) panel.notify('error', saved.message)
    } catch (error) {
      panel.notify('error', String(error))
    } finally {
      sync.finish(changes)
    }
    return false
  }

  panel.registerBeforeLeave?.(() => persist(sync.unsaved()), { checkpoint: true })

  function handleChange(group: string, field: string, value: unknown) {
    if (!Object.hasOwn(values, group) || !Object.hasOwn(values[group], field))
      return Promise.resolve(false)
    if (
      value !== null &&
      typeof value !== 'string' &&
      typeof value !== 'number' &&
      typeof value !== 'boolean'
    )
      return Promise.resolve(false)
    const changes: PluginPanelChange[] = [{ group, field, value }]
    // 文件与文件夹不能沿用同一路径。与模式一次提交，避免回读得到不匹配的组合。
    if (
      group === 'script' &&
      field === 'config_path_mode' &&
      script.config_path &&
      value !== sync.last.script?.config_path_mode
    ) {
      changes.push({ group, field: 'config_path', value: null })
    }
    return persist(changes)
  }

  function handleGameTypeChange(type: string) {
    const fields: Record<string, PluginPanelValue> = { type }
    if (type !== 'URL') fields.url = ''
    if (type !== 'Client')
      Object.assign(fields, { path: null, arguments: '', wait_time: 0, if_force_close: false })
    return persist(
      Object.entries(fields).map(([field, value]) => ({ group: 'game_options', field, value }))
    )
  }

  async function choose(options: PluginPanelPickPathOptions) {
    const result = await panel.pickPath(options)
    if (result.ok === false && !result.cancelled)
      panel.notify('error', t('core.edit.couldNotPickFile'))
    return result.path || ''
  }

  async function selectRootPath() {
    const selected = await choose({ mode: 'folder' })
    if (!selected) return
    mfwHint.value?.cancel()
    const oldRoot = info.root_path
    const root = pathUtils.normalizePath(selected)
    if (root === oldRoot) return
    const changes: PluginPanelChange[] = [{ group: 'info', field: 'root_path', value: root }]
    if (oldRoot && oldRoot !== '.') {
      // 只迁移旧根目录内的路径，保留跨盘、UNC、Roaming 和 Local 下的外部文件。
      for (const field of [
        'script_path',
        'config_path',
        'track_process_exe',
        'log_path',
      ] as const) {
        const relative = generalLogPathRelation(oldRoot, script[field])
        if (!relative || relative === '.' || relative.startsWith('..')) continue
        changes.push({ group: 'script', field, value: pathUtils.resolvePath(root, relative) })
      }
    }
    const saving = trackPathSave(
      persist(changes),
      changes.some(c => c.field === 'log_path') ? 'both' : 'root'
    )
    if (!oldRoot || oldRoot === '.') void mfwHint.value?.detect(root, saving)
    if (await saving)
      panel.notify(
        'success',
        t(changes.length > 1 ? 'core.edit.rootPathSelectedOther' : 'core.edit.rootPathSelected')
      )
  }

  async function selectPath(field: ScriptPath, options: PluginPanelPickPathOptions, name: string) {
    const selected = await choose(options)
    if (!selected) return
    const check = generalPathLocation(info.root_path, await scriptAppDataPath(), selected)
    if (check !== 'allowed') {
      panel.notify(
        'error',
        t(
          check === 'missing-root'
            ? 'core.edit.setScriptRootDirectory'
            : 'core.edit.p0MustSitUnder',
          { p0: name }
        )
      )
      return
    }
    await handleChange('script', field, pathUtils.normalizePath(selected))
  }

  function selectConfigPath() {
    const folder = script.config_path_mode === 'Folder'
    return selectPath(
      'config_path',
      {
        mode: folder ? 'folder' : 'file',
        filters: folder
          ? undefined
          : [
              {
                name: t('core.edit.configurationFiles'),
                extensions: ['json', 'yaml', 'yml', 'ini', 'conf', 'toml'],
              },
              { name: t('core.edit.allFiles'), extensions: ['*'] },
            ],
      },
      t(folder ? 'core.edit.pathFolderHoldingScript' : 'core.edit.pathScriptConfigurationFile')
    )
  }

  async function selectLogPath() {
    const result = await pickGeneralLogFile(
      {
        selectFile: async () => [await choose({ mode: 'file' })],
        checkGeneralLocalLogFile: checkLocalLogFile,
      },
      info.root_path,
      await scriptAppDataPath()
    )
    if (result.status === 'canceled') return
    if (result.status === 'selected') {
      if (await trackPathSave(handleChange('script', 'log_path', result.path))) {
        panel.notify('success', t('core.edit.logPathSelected'))
      }
      return
    }
    const messages = {
      'missing-root': 'core.edit.setScriptRootDirectory',
      outside: 'core.edit.p0MustSitUnder',
      'outside-local': 'core.edit.logPathAllowedRoots',
    }
    panel.notify('error', t(messages[result.status], { p0: t('core.edit.logFilePath') }))
  }

  return {
    generalConfig,
    formData,
    rules,
    handleChange,
    handleGameTypeChange,
    mfwHint,
    selectRootPath,
    selectConfigPath,
    selectLogPath,
    selectScriptPath: () =>
      selectPath(
        'script_path',
        { mode: 'file', filters: executableFilters(t, ['exe', 'bat']) },
        t('core.edit.mainProgramPath')
      ),
    selectTrackProcessExe: () =>
      selectPath(
        'track_process_exe',
        { mode: 'file', filters: executableFilters(t, ['exe']) },
        t('core.edit.pathTrackedProcess')
      ),
    clearTrackProcessExe: () => handleChange('script', 'track_process_exe', ''),
  }
}
