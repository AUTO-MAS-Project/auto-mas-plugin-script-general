<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { DatabaseOutlined, SearchOutlined, SettingOutlined } from '@ant-design/icons-vue'
import { type PluginPanelContext, usePanel } from '@auto-mas/host'
import { AppModal } from '@auto-mas/ui'
import { registerSetupCancellation, scriptRequest } from './scriptRequest'

type Template = {
  configKey: string
  displayName: string
  description: string
  ownerUsername: string
  publishedAt: string
  publishedVersionNo: number | null
}
type Page = { items: Template[]; page: number; pageSize: number; total: number }

const props = defineProps<{ panel: PluginPanelContext }>()
const emit = defineEmits<{ continue: [] }>()
const panel = usePanel(props.panel)
const { t } = useI18n()
const label = (key: string) => t('plugins.general_adapter.panel.setup.' + key)
const browsing = ref(false)
const firstChoice = ref<HTMLButtonElement>()
// 面板随路由挂载，弹窗首次渲染即已打开。让键盘直接操作选项或按 Esc 返回。
watch(firstChoice, button => button?.focus(), { flush: 'post' })
const query = ref('')
const page = ref<Page>()
const chosen = ref<Template>()
const loading = ref(false)
const applying = ref(false)
const error = ref('')
const blocked = computed(() => applying.value || panel.busy.value || panel.locked.value)
let timer: ReturnType<typeof setTimeout> | undefined
let revision = 0

function cancelSearch() {
  ++revision
  clearTimeout(timer)
  loading.value = false
  chosen.value = undefined
  error.value = ''
}

function search(number = 1, delay = 0) {
  cancelSearch()
  browsing.value = true
  loading.value = true
  const request = revision
  timer = setTimeout(async () => {
    try {
      const result = await scriptRequest<Page>(panel, 'POST', 'templates/list', {
        page: number, keyword: query.value.trim(),
      })
      if (request === revision) page.value = result
    } catch (reason) {
      if (request === revision) {
        page.value = undefined
        error.value = reason instanceof Error ? reason.message : String(reason)
      }
    } finally {
      if (request === revision) loading.value = false
    }
  }, delay)
}

function back() {
  cancelSearch()
  browsing.value = false
  query.value = ''
  page.value = undefined
}

// 导入由插件后端提交。等宿主原有的配置变更通知回读完成，避免先显示空白表单。
let stopWaiting: (() => void) | undefined
function waitForReadback(previous: number) {
  if (panel.configRevision.value !== previous) return true
  return new Promise<boolean>(resolve => {
    const off = panel.onConfigReloaded(() => finish(true))
    const timeout = setTimeout(() => finish(false), 8000)
    function finish(ok: boolean) {
      clearTimeout(timeout)
      off()
      stopWaiting = undefined
      resolve(ok)
    }
    stopWaiting = () => finish(false)
  })
}

async function proceed(template?: Template) {
  if (blocked.value || loading.value) return
  applying.value = true
  error.value = ''
  try {
    if (template) {
      const previous = panel.configRevision.value
      const result = await scriptRequest<{ changed: boolean }>(panel, 'POST', 'templates/import', {
        configKey: template.configKey, versionNo: template.publishedVersionNo,
      })
      if (result.changed && !(await waitForReadback(previous))) {
        error.value = label('refreshFailed')
        return
      }
    }
    emit('continue')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason)
  } finally {
    applying.value = false
  }
}

panel.registerBeforeLeave?.(() => !applying.value)
const stopCancellation = registerSetupCancellation(panel)
function cancel() {
  if (applying.value) return
  // 新建从列表进入，沿浏览器历史返回，离页守卫会清理空白托管。
  // 直接打开的向导没有站内前页，SDK 的 back 会打开当前托管，须保留其数据。
  const navigation = (window as Window & { navigation?: { canGoBack: boolean } }).navigation
  if (navigation?.canGoBack ?? window.history.length > 1) {
    window.history.back()
    return
  }
  stopCancellation?.()
  panel.back()
}
onScopeDispose(() => {
  cancelSearch()
  stopWaiting?.()
})
</script>

<template>
  <AppModal
    :open="true"
    size="md"
    wrap-class-name="general-adapter-setup"
    footer="none"
    :title="label(browsing ? 'templateHeading' : 'sourceHeading')"
    :mask-closable="false"
    :submitting="applying"
    @cancel="cancel"
  >
    <div class="setup-source">
      <a-alert v-if="error" show-icon type="error" :message="error" />
      <template v-if="!browsing">
        <div class="source-options">
          <button ref="firstChoice" type="button" :disabled="blocked" @click="search()">
            <DatabaseOutlined />
            <strong>{{ label('fromTemplate') }}</strong>
            <span>{{ label('fromTemplateDesc') }}</span>
          </button>
          <button type="button" :disabled="blocked" @click="proceed()">
            <SettingOutlined />
            <strong>{{ label('custom') }}</strong>
            <span>{{ label('customDesc') }}</span>
          </button>
        </div>
      </template>
      <template v-else>
        <div class="search">
          <a-input v-model:value="query" allow-clear :maxlength="256" :disabled="applying"
            :placeholder="label('templateSearch')" @update:value="search(1, 350)" @press-enter="search()">
            <template #prefix><SearchOutlined /></template>
          </a-input>
          <a-button :loading="loading" :disabled="applying" @click="search()">{{ label('reload') }}</a-button>
        </div>
        <a-spin v-if="loading" />
        <a-radio-group v-else-if="page?.items.length" class="results" :disabled="blocked"
          :value="chosen?.configKey"
          @change="chosen = page?.items.find(item => item.configKey === $event.target.value)">
          <a-radio v-for="item in page.items" :key="item.configKey" :value="item.configKey">
            <strong>{{ item.displayName }}</strong>
            <small>{{ item.ownerUsername || label('unknownAuthor') }} · {{ item.publishedAt.slice(0, 10) }}</small>
            <div v-if="item.description" class="description">{{ item.description }}</div>
          </a-radio>
        </a-radio-group>
        <a-empty v-else-if="!error" :description="label(query ? 'noTemplateMatch' : 'noTemplates')" />
        <a-pagination v-if="page && page.total > page.pageSize" size="small" :current="page.page"
          :page-size="page.pageSize" :total="page.total" :show-size-changer="false"
          :disabled="loading || applying" @change="search($event)" />
        <div class="actions">
          <a-button :disabled="applying" @click="back">{{ label('back') }}</a-button>
          <a-button type="primary" :disabled="!chosen || blocked || loading"
            :loading="applying" @click="proceed(chosen)">{{ label('next') }}</a-button>
        </div>
      </template>
    </div>
  </AppModal>
</template>

<style scoped>
:global(.general-adapter-setup) {
  background: color-mix(in srgb, var(--ant-color-bg-layout) 62%, transparent);
  backdrop-filter: blur(8px);
}
.setup-source, .results { display: grid; gap: 14px; min-width: 0; }
.source-options { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 16px; }
.source-options button {
  display: grid; grid-template-columns: 30px 1fr; align-items: center; gap: 8px;
  border: 1px solid var(--ant-color-border); background: var(--ant-color-bg-container);
  text-align: left; color: var(--ant-color-text); border-radius: 10px; padding: 22px;
  font: inherit; cursor: pointer;
}
.source-options button:disabled { opacity: .55; cursor: default; }
.source-options button:enabled:hover, .source-options button:focus-visible {
  border-color: var(--ant-color-primary); background: var(--ant-color-primary-bg);
}
.source-options .anticon { color: var(--ant-color-primary); font-size: 21px; }
.source-options button > span:last-child { grid-column: 2; color: var(--ant-color-text-secondary); }
.search, .actions { display: flex; gap: 12px; justify-content: space-between; }
.results .ant-radio-wrapper { overflow-wrap: anywhere; margin: 0; padding: 12px; border: 1px solid var(--ant-color-border-secondary); border-radius: 8px; }
.results .ant-radio-wrapper-checked { border-color: var(--ant-color-primary); }
.description, small { display: block; white-space: pre-wrap; color: var(--ant-color-text-secondary); }
</style>
