<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { computed, onUnmounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { message, type FormInstance } from 'ant-design-vue'
import { CloudUploadOutlined } from '@ant-design/icons-vue'
import { DataCenterAccount } from '@auto-mas/blocks'
import { AppModal } from '@auto-mas/ui'
import { scriptRequest } from './scriptRequest'
interface ShareRiskItem {
  field: string
  reason: string
}
const props = defineProps<{ panel: PluginPanelContext }>()
const scriptId = props.panel.target.scriptId!
const { t } = useI18n()

const uploadFormRef = ref<FormInstance>()
const shareError = ref<string | null>(null)
const username = ref('')
const accountRevision = ref(0)
const updating = ref(false)
const selectedId = ref<number>()
const page = ref(1)
const total = ref(0)
const changeNote = ref('')
interface Resource {
  fileId: number
  displayName: string
  latestVersionNo: number
}
const targets = ref<Resource[]>([])
const fetching = ref(false)
const selected = computed(() => targets.value.find(item => item.fileId === selectedId.value))

async function saveBeforeShare() {
  if (!props.panel.checkpoint || (await props.panel.checkpoint())) return true
  shareError.value = t('plugins.general_adapter.panel.shareSaveFailed')
  return false
}

async function templateRequest<T>(action: string, body: object): Promise<T | null> {
  shareError.value = null
  try {
    if (!(await saveBeforeShare())) return null
    return await scriptRequest<T>(props.panel, 'POST', 'share/' + action, body)
  } catch (error) {
    shareError.value =
      error instanceof Error
        ? error.message
        : t('plugins.general_adapter.panel.edit.uploadFailedCheckYour')
    return null
  }
}
const uploadModalVisible = ref(false)
const uploadLoading = ref(false)
const dialogLoading = ref(false)
const shareRisks = ref<ShareRiskItem[]>([])
const riskAcknowledged = ref(false)
const uploadForm = reactive({ config_name: '', description: '' })
const uploadRules = {
  config_name: [
    {
      required: true,
      message: t('plugins.general_adapter.panel.edit.enterConfigurationName'),
      trigger: 'blur',
    },
  ],
  description: [
    {
      required: true,
      message: t('plugins.general_adapter.panel.edit.enterDescription'),
      trigger: 'blur',
    },
  ],
}
const configName = computed(() =>
  updating.value ? (selected.value?.displayName ?? '') : uploadForm.config_name
)
let dialogVersion = 0
let riskVersion = 0
const currentDialog = (version: number) => uploadModalVisible.value && version === dialogVersion

watch([username, updating], () => {
  page.value = 1
  selectedId.value = undefined
  riskAcknowledged.value = false
})
watch(
  [username, updating, page, uploadModalVisible],
  async ([user, update, number, visible], _, onCleanup) => {
    let current = true
    onCleanup(() => {
      current = false
    })
    selectedId.value = undefined
    targets.value = []
    fetching.value = false
    if (!user || !update || !visible) return
    fetching.value = true
    try {
      const result = await scriptRequest<{ items: Resource[]; total: number }>(
        props.panel,
        'POST',
        'share/mine',
        { page: number }
      )
      if (!current) return
      targets.value = result.items
      total.value = result.total
    } catch (error) {
      if (current) {
        message.error(error instanceof Error ? error.message : props.panel.t('panel.requestFailed'))
        accountRevision.value++
      }
    } finally {
      if (current) fetching.value = false
    }
  }
)

const refreshShareRisks = async (name: string, dialog: number): Promise<boolean> => {
  const request = ++riskVersion
  const risks = (
    await templateRequest<{ risks: ShareRiskItem[] }>('inspect', {
      configName: name || t('plugins.general_adapter.panel.edit.scriptName'),
    })
  )?.risks
  if (!currentDialog(dialog) || request !== riskVersion || name !== configName.value) return false
  if (!risks) {
    return false
  }
  const knownFields = new Set(shareRisks.value.map(risk => risk.field))
  if (risks.some(risk => !knownFields.has(risk.field))) riskAcknowledged.value = false
  shareRisks.value = risks
  return true
}
const showUploadModal = async () => {
  if (!scriptId || props.panel.locked.value || props.panel.busy.value) return
  if (!(await saveBeforeShare())) {
    message.error(shareError.value)
    return
  }
  const dialog = ++dialogVersion
  uploadModalVisible.value = true
  dialogLoading.value = true
  if (!uploadForm.config_name) uploadForm.config_name = props.panel.scriptName?.value || ''
  try {
    if (
      !(await refreshShareRisks(configName.value, dialog)) &&
      currentDialog(dialog) &&
      shareError.value
    )
      message.error(shareError.value)
  } finally {
    if (currentDialog(dialog)) dialogLoading.value = false
  }
}

function handleUploadCancel() {
  dialogVersion++
  uploadModalVisible.value = false
  riskAcknowledged.value = false
  shareRisks.value = []
  username.value = ''
  updating.value = false
  changeNote.value = ''
  total.value = 0
  uploadLoading.value = false
}

async function handleUpload() {
  if (!username.value || uploadLoading.value || dialogLoading.value || props.panel.locked.value)
    return
  const dialog = dialogVersion
  const snapshot = {
    configName: configName.value.trim(),
    username: username.value,
    description: updating.value ? '' : uploadForm.description.trim(),
    fileId: updating.value ? selected.value?.fileId : undefined,
    changeNote: updating.value ? changeNote.value.trim() : '',
  }
  const current = () => currentDialog(dialog) && snapshot.username === username.value
  if (updating.value && (!snapshot.fileId || !snapshot.changeNote)) return
  uploadLoading.value = true
  try {
    if (!updating.value) {
      try {
        await uploadFormRef.value?.validate()
      } catch {
        return
      }
    }
    if (!current()) return
    if (!(await refreshShareRisks(configName.value, dialog))) {
      if (current())
        message.error(
          shareError.value ?? t('plugins.general_adapter.panel.edit.uploadFailedCheckYour')
        )
      return
    }
    if (!current()) return
    if (shareRisks.value.length && !riskAcknowledged.value) {
      message.warning(t('plugins.general_adapter.panel.edit.share.riskConfirm'))
      return
    }
    const uploaded = await templateRequest('upload', {
      ...snapshot,
      acknowledged: riskAcknowledged.value,
    })
    if (!current()) return
    if (!uploaded) {
      message.error(
        shareError.value ?? t('plugins.general_adapter.panel.edit.uploadFailedCheckYour')
      )
      accountRevision.value++
      return
    }
    message.success(t('plugins.general_adapter.panel.edit.configurationUploadedItWill'))
    handleUploadCancel()
    uploadForm.config_name = uploadForm.description = ''
  } finally {
    if (currentDialog(dialog)) uploadLoading.value = false
  }
}

onUnmounted(() => {
  dialogVersion++
})
</script>
<template>
  <a-button size="large" type="primary" class="upload-button" @click="showUploadModal">
    <template #icon>
      <CloudUploadOutlined />
    </template>
    {{ t('plugins.general_adapter.panel.edit.shareThisConfigurationConfig') }}
  </a-button>
  <!-- 上传脚本弹窗 -->
  <AppModal
    v-model:open="uploadModalVisible"
    size="md"
    :title="t('plugins.general_adapter.panel.edit.uploadThisScriptConfiguration')"
    :submitting="uploadLoading"
    :ok-text="
      updating
        ? t('plugins.general_adapter.panel.edit.share.submitVersion')
        : t('plugins.general_adapter.panel.edit.share.submit')
    "
    :ok-disabled="!username || dialogLoading || (updating && (!selected || !changeNote.trim()))"
    :mask-closable="false"
    @ok="handleUpload"
    @cancel="handleUploadCancel"
  >
    <a-form
      ref="uploadFormRef"
      :model="uploadForm"
      :rules="uploadRules"
      layout="vertical"
      class="upload-form"
      data-plugin-id="general_adapter"
      :disabled="uploadLoading"
    >
      <DataCenterAccount
        v-if="uploadModalVisible"
        :key="accountRevision"
        class="share-account"
        @change="username = $event"
      />
      <a-radio-group v-model:value="updating" class="share-mode" button-style="solid">
        <a-radio-button :value="false">{{
          t('plugins.general_adapter.panel.edit.share.create')
        }}</a-radio-button>
        <a-radio-button :value="true" :disabled="!username">{{
          t('plugins.general_adapter.panel.edit.share.update')
        }}</a-radio-button>
      </a-radio-group>
      <template v-if="updating">
        <a-form-item :label="t('plugins.general_adapter.panel.edit.share.target')" required>
          <a-select
            v-model:value="selectedId"
            :loading="fetching"
            :placeholder="t('plugins.general_adapter.panel.edit.share.target')"
            :options="
              targets.map(item => ({
                value: item.fileId,
                label: item.displayName + ' · v' + item.latestVersionNo,
              }))
            "
          />
          <a-pagination
            v-if="total > 20"
            v-model:current="page"
            size="small"
            :page-size="20"
            :total="total"
            :show-size-changer="false"
          />
        </a-form-item>
        <a-form-item :label="t('plugins.general_adapter.panel.edit.share.changeNote')" required>
          <a-textarea v-model:value="changeNote" :rows="3" :maxlength="500" show-count />
        </a-form-item>
      </template>
      <template v-else>
        <a-form-item
          name="config_name"
          :label="t('plugins.general_adapter.panel.edit.configurationName')"
        >
          <a-input
            v-model:value="uploadForm.config_name"
            :placeholder="t('plugins.general_adapter.panel.edit.giveYourScriptConfiguration')"
            size="large"
            :maxlength="50"
            show-count
            class="modern-input"
          />
        </a-form-item>

        <a-form-item
          name="description"
          :label="t('plugins.general_adapter.panel.edit.description')"
        >
          <a-textarea
            v-model:value="uploadForm.description"
            :placeholder="t('plugins.general_adapter.panel.edit.brieflyDescribeWhatThis')"
            size="large"
            :rows="4"
            :maxlength="200"
            show-count
            class="modern-textarea"
          />
        </a-form-item>
      </template>

      <a-alert
        v-if="shareRisks.length"
        type="warning"
        show-icon
        class="share-risk-alert"
        :message="t('plugins.general_adapter.panel.edit.share.riskTitle')"
      >
        <template #description>
          <ul class="share-risk-list">
            <li v-for="risk in shareRisks" :key="risk.field">
              <code>{{ risk.field }}</code> — {{ risk.reason }}
            </li>
          </ul>
          <a-checkbox v-model:checked="riskAcknowledged">{{
            t('plugins.general_adapter.panel.edit.share.riskConfirm')
          }}</a-checkbox>
        </template>
      </a-alert>

      <a-alert :message="t('plugins.general_adapter.panel.edit.aboutSharing')" type="info">
        <template #description>
          <p>{{ t('plugins.general_adapter.panel.edit.share.privacyNotice') }}</p>
        </template>
      </a-alert>
    </a-form>
  </AppModal>
</template>
<style scoped>
.modern-input {
  border: 1px solid var(--ant-color-border);
  border-radius: var(--ant-border-radius);
  background: var(--ant-color-bg-container);
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.modern-input:hover {
  border-color: var(--ant-color-primary-hover);
}

.modern-input:focus,
[data-plugin-id='general_adapter'] .modern-input.ant-input-focused {
  border-color: var(--ant-color-primary);
  box-shadow: 0 0 0 2px var(--ant-color-primary-bg);
}

/* 分享弹窗 */
.share-account,
.share-mode,
.share-risk-alert {
  margin-bottom: 16px;
}
.share-risk-list {
  margin: 0 0 8px;
  padding-left: 18px;
}
</style>
