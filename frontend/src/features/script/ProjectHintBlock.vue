<template>
  <a-modal
    :open="!!hint"
    :title="t('plugins.general_adapter.panel.edit.mfwHintTitle')"
    :mask-closable="!converting"
    :closable="!converting"
    :keyboard="!converting"
    @cancel="converting || (hint = null)"
  >
    <template v-if="hint">
      <p>{{ body }}</p>
      <a class="mfw-hint-doc" :href="docUrl" @click.prevent="openDoc">
        {{ t('plugins.general_adapter.panel.edit.mfwHintDocLink') }}
        <ExportOutlined />
      </a>
    </template>
    <template #footer>
      <template v-if="hint?.canConvert">
        <a-button :disabled="converting" @click="hint = null">
          {{ t('plugins.general_adapter.panel.edit.mfwHintKeep') }}
        </a-button>
        <a-button type="primary" :loading="converting" @click="convert">
          {{ t('plugins.general_adapter.panel.edit.mfwHintConvert') }}
        </a-button>
      </template>
      <a-button v-else type="primary" @click="hint = null">
        {{ t('plugins.general_adapter.panel.edit.mfwHintGotIt') }}
      </a-button>
    </template>
  </a-modal>
</template>

<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'
import { ExportOutlined } from '@ant-design/icons-vue'
import { useScriptNavigation, scriptDesktop } from '@auto-mas/host'
import { scriptRequest } from './scriptRequest'

interface MfwProjectHint {
  projectPath: string
  canConvert: boolean
  name?: string | null
  version?: string | null
}

const props = defineProps<{ panel: PluginPanelContext }>()

const { t } = useI18n()
const { openSetup } = useScriptNavigation()
const desktop = scriptDesktop(props.panel)
const hint = ref<MfwProjectHint | null>(null)
const converting = ref(false)
let latest = 0

/** 作废还没返回的检测，收起没在转换中的提示 */
const cancel = () => {
  latest++
  if (!converting.value) hint.value = null
}

/** 后台查选中的根目录；saving 是这一次的保存 */
const detect = async (path: string, saving: Promise<boolean>) => {
  cancel()
  const mine = latest
  if (!path || desktop.remote) return
  try {
    if (!(await saving) || !alive || mine !== latest) return
    if (props.panel.checkpoint && !(await props.panel.checkpoint())) return
    const { hint: found } = await scriptRequest<{ hint: MfwProjectHint | null }>(
      props.panel,
      'GET',
      'project'
    )
    if (alive && mine === latest) hint.value = found
  } catch {
    // 自动探测是可选提示，服务不可用时仍保留已保存的通用脚本。
    if (mine === latest) hint.value = null
  }
}

// 离开页面后，转换完成也不再跳转、不再弹提示
let alive = true
onBeforeUnmount(() => (alive = false))
defineExpose({ detect, cancel })

const convert = async () => {
  const current = hint.value
  if (!current || converting.value) return
  converting.value = true
  try {
    const { scriptId } = await scriptRequest<{ scriptId: string }>(props.panel, 'POST', 'project', {
      projectPath: current.projectPath,
    })
    if (!alive) return
    message.success(t('plugins.general_adapter.panel.edit.mfwHintConverted'))
    hint.value = null
    openSetup('MaaFW', scriptId)
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error)
    if (alive)
      message.error(t('plugins.general_adapter.panel.edit.mfwHintConvertFailed', { reason }))
  } finally {
    converting.value = false
  }
}

const body = computed(() => {
  const current = hint.value
  if (!current?.canConvert) return t('plugins.general_adapter.panel.edit.mfwHintNoMfwBody')
  if (!current.name) return t('plugins.general_adapter.panel.edit.mfwHintConvertBody')
  const project = current.version ? `${current.name} ${current.version}` : current.name
  return t('plugins.general_adapter.panel.edit.mfwHintConvertBodyNamed', { project })
})
// 文档站只有中、英两版，其余界面语言沿用宿主的中文回退。
const docUrl = computed(
  () =>
    new URL(
      props.panel.locale.value === 'en-US'
        ? '/en/docs/script-guide/maafw.html'
        : '/docs/script-guide/maafw.html',
      'https://doc.auto-mas.top'
    ).href
)
const openDoc = () => props.panel.openExternal(docUrl.value)
</script>

<style scoped>
.mfw-hint-doc {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
</style>
