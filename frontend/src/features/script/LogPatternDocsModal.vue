<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed, nextTick, ref, watch } from 'vue'
import { BookOutlined } from '@ant-design/icons-vue'
import { AppModal } from '@auto-mas/ui'
import { useScriptPanel } from './logPreview'
import { scriptRequest } from './scriptRequest'

const { panel } = useScriptPanel()
const { t } = useI18n()

type DocKey = 'split' | 'regex' | 'expression' | 'multiline'

interface Props {
  open: boolean
  activeKey?: DocKey
}
const props = withDefaults(defineProps<Props>(), { activeKey: 'regex' })
const emit = defineEmits<{
  'update:open': [value: boolean]
  'update:activeKey': [value: DocKey]
}>()

const open = computed({
  get: () => props.open,
  set: (v: boolean) => emit('update:open', v),
})
const activeKey = computed({
  get: () => props.activeKey,
  set: (v: DocKey) => emit('update:activeKey', v),
})

interface HelpTopic {
  html: string
  toc: { level: number; title: string; id: string }[]
}

const docs = ref<Partial<Record<DocKey, HelpTopic>>>({})
const current = computed(() => docs.value[activeKey.value])
const failed = ref(false)

// 只读取插件构建时生成的静态内容。关闭或换页后忽略旧请求的结果。
watch(
  [open, activeKey],
  async ([visible, key], _, onCleanup) => {
    failed.value = false
    if (!visible || docs.value[key]) return
    let stale = false
    onCleanup(() => {
      stale = true
    })
    try {
      const doc = await scriptRequest<HelpTopic>(
        panel,
        'GET',
        'editor/script/' + panel.target.scriptId + '/help/' + key
      )
      if (!stale) docs.value[key] = doc
    } catch {
      if (!stale) failed.value = true
    }
  },
  { immediate: true }
)

const contentRef = ref<HTMLDivElement | null>(null)
const activeAnchor = ref('')

const scrollToHeading = (id: string) => {
  activeAnchor.value = id
  nextTick(() => {
    const container = contentRef.value
    if (!container) return
    const el = container.querySelector(`[id="${id}"]`) as HTMLElement | null
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  })
}

// 切换 Tab 时重置滚动与高亮
watch(activeKey, () => {
  activeAnchor.value = ''
  nextTick(() => {
    if (contentRef.value) {
      contentRef.value.scrollTop = 0
    }
  })
})

// 弹窗打开时默认滚动到顶部
watch(
  () => props.open,
  v => {
    if (v) {
      activeAnchor.value = ''
      nextTick(() => {
        if (contentRef.value) {
          contentRef.value.scrollTop = 0
        }
      })
    }
  }
)
</script>

<template>
  <AppModal
    v-model:open="open"
    :title="t('plugins.general_adapter.panel.edit.extractionPatternReference')"
    :icon="BookOutlined"
    :width="1000"
    footer="none"
    scroll="none"
    :body-style="{
      height: '65vh',
      minHeight: 0,
      display: 'flex',
      flexDirection: 'column',
      overflow: 'hidden',
    }"
    :destroy-on-close="false"
    wrap-class-name="log-pattern-docs-modal"
  >
    <a-tabs v-model:active-key="activeKey" size="small" class="docs-tabs">
      <a-tab-pane key="split" :tab="t('plugins.general_adapter.panel.edit.stringSplittingGuide')" />
      <a-tab-pane key="regex" :tab="t('plugins.general_adapter.panel.edit.regexGuide')" />
      <a-tab-pane key="expression" :tab="t('plugins.general_adapter.panel.edit.expressionGuide')" />
      <a-tab-pane
        key="multiline"
        :tab="t('plugins.general_adapter.panel.edit.multiLineAggregationGuide')"
      />
    </a-tabs>

    <a-alert
      v-if="failed"
      type="error"
      :message="t('plugins.general_adapter.panel.requestFailed')"
    />
    <a-spin v-else-if="!current" />
    <div v-else class="docs-body">
      <aside class="docs-toc">
        <div class="docs-toc-title">{{ t('plugins.general_adapter.panel.edit.directory') }}</div>
        <ul class="docs-toc-list">
          <li
            v-for="item in current.toc"
            :key="item.id"
            :class="['docs-toc-item', `level-${item.level}`, { active: activeAnchor === item.id }]"
            @click="scrollToHeading(item.id)"
          >
            {{ item.title }}
          </li>
        </ul>
      </aside>
      <div
        ref="contentRef"
        class="docs-content markdown-content"
        data-plugin-id="general_adapter"
        v-html="current.html"
      ></div>
    </div>
  </AppModal>
</template>

<style scoped>
.docs-tabs {
  flex-shrink: 0;
  margin-bottom: 8px;
}

.docs-body {
  display: flex;
  gap: 16px;
  flex: 1;
  min-height: 0;
}

.docs-toc {
  width: 220px;
  flex-shrink: 0;
  border-right: 1px solid var(--ant-color-border-secondary);
  padding-right: 12px;
  overflow-y: auto;
}

.docs-toc-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ant-color-text-secondary);
  margin-bottom: 8px;
  padding-left: 4px;
}

.docs-toc-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.docs-toc-item {
  font-size: 12.5px;
  line-height: 1.5;
  padding: 4px 8px;
  border-radius: 4px;
  cursor: pointer;
  color: var(--ant-color-text-secondary);
  transition: all 0.15s ease;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.docs-toc-item:hover {
  background: var(--ant-color-fill-quaternary);
  color: var(--ant-color-primary);
}

.docs-toc-item.active {
  background: var(--ant-color-primary-bg);
  color: var(--ant-color-primary);
  font-weight: 500;
}

.docs-toc-item.level-3 {
  padding-left: 20px;
  font-size: 12px;
}

.docs-content {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  padding: 4px 8px 4px 12px;
}

/* ==================== Markdown 内容样式 ==================== */
.markdown-content[data-plugin-id='general_adapter'] :deep(h1) {
  font-size: 22px;
  font-weight: 600;
  margin: 8px 0 16px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--ant-color-border-secondary);
  color: var(--ant-color-text);
}

.markdown-content[data-plugin-id='general_adapter'] :deep(h2) {
  font-size: 17px;
  font-weight: 600;
  margin: 22px 0 10px;
  color: var(--ant-color-text);
  scroll-margin-top: 12px;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(h3) {
  font-size: 14px;
  font-weight: 600;
  margin: 16px 0 8px;
  color: var(--ant-color-text);
  scroll-margin-top: 12px;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(p) {
  font-size: 13px;
  line-height: 1.7;
  color: var(--ant-color-text);
  margin: 6px 0;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(ul),
.markdown-content[data-plugin-id='general_adapter'] :deep(ol) {
  font-size: 13px;
  line-height: 1.7;
  color: var(--ant-color-text);
  padding-left: 22px;
  margin: 6px 0;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(li) {
  margin: 2px 0;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(strong) {
  font-weight: 600;
  color: var(--ant-color-text);
}

.markdown-content[data-plugin-id='general_adapter'] :deep(code) {
  padding: 1px 6px;
  background: var(--ant-color-fill-quaternary);
  border-radius: 4px;
  font-family:
    ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New',
    monospace;
  font-size: 12px;
  color: var(--ant-color-primary);
}

.markdown-content[data-plugin-id='general_adapter'] :deep(pre) {
  margin: 8px 0;
  padding: 10px 14px;
  background: var(--ant-color-fill-quaternary);
  border-radius: 6px;
  overflow-x: auto;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(pre code) {
  padding: 0;
  background: transparent;
  color: var(--ant-color-text);
  font-size: 12px;
  line-height: 1.6;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 10px 0;
  font-size: 12.5px;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(th),
.markdown-content[data-plugin-id='general_adapter'] :deep(td) {
  border: 1px solid var(--ant-color-border-secondary);
  padding: 6px 10px;
  text-align: left;
  vertical-align: top;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(th) {
  background: var(--ant-color-fill-quaternary);
  font-weight: 600;
  color: var(--ant-color-text);
}

.markdown-content[data-plugin-id='general_adapter'] :deep(td) {
  color: var(--ant-color-text);
}

.markdown-content[data-plugin-id='general_adapter'] :deep(td code),
.markdown-content[data-plugin-id='general_adapter'] :deep(th code) {
  white-space: nowrap;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(a) {
  color: var(--ant-color-primary);
  text-decoration: none;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(a:hover) {
  text-decoration: underline;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(blockquote) {
  margin: 8px 0;
  padding: 6px 12px;
  border-left: 3px solid var(--ant-color-primary);
  background: var(--ant-color-fill-quaternary);
  color: var(--ant-color-text-secondary);
  font-size: 12.5px;
}

.markdown-content[data-plugin-id='general_adapter'] :deep(hr) {
  border: none;
  border-top: 1px solid var(--ant-color-border-secondary);
  margin: 16px 0;
}
</style>
