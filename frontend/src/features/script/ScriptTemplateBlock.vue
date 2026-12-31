<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { onUnmounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { message, type FormInstance } from 'ant-design-vue'
import { CloudUploadOutlined } from '@ant-design/icons-vue'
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
interface ShareAuthState {
  status: 'idle' | 'pending' | 'authorized' | 'denied' | 'expired'
  username?: string
  displayName?: string
  verificationUri?: string
  userCode?: string
  interval?: number
  message?: string
}
const IDLE_SHARE_AUTH: ShareAuthState = { status: 'idle' }
const shareError = ref<string | null>(null)
let starting: Promise<ShareAuthState | null> | undefined
let pending = false
let cancelling: Promise<ShareAuthState | null> | undefined

async function authorization(action: 'status' | 'start' | 'poll' | 'cancel') {
  try {
    const status = await scriptRequest<ShareAuthState>(props.panel, 'POST', 'share/auth/' + action)
    if (action === 'start' || status.status !== 'pending') pending = status.status === 'pending'
    return status
  } catch (error) {
    shareError.value = error instanceof Error ? error.message : props.panel.t('panel.requestFailed')
    return null
  }
}
const getShareAuthStatus = () => authorization('status')
const pollShareAuth = () => authorization('poll')
async function startShareAuth() {
  starting = authorization('start')
  try {
    return await starting
  } finally {
    starting = undefined
  }
}
async function cancelShareAuth(explicit = false) {
  // 离页可能早于发起授权的响应。面板仍有效时先等响应，再撤销等待。
  if (starting) await starting
  if (cancelling) return cancelling
  if (!pending && !explicit) return null
  pending = false
  cancelling = authorization('cancel')
  try {
    return await cancelling
  } finally {
    cancelling = undefined
  }
}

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
// 弹窗和授权各自标记代次，关闭后仅让已发出的请求完成，不再更新新的视图。
const uploadModalVisible = ref(false)
const uploadLoading = ref(false)
const dialogLoading = ref(false)
const shareAuthLoading = ref(false)
const shareAuth = ref<ShareAuthState>({ ...IDLE_SHARE_AUTH })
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
let alive = true
let dialogOpen = false
let dialogVersion = 0
let authVersion = 0
let riskVersion = 0
let sharePollTimer: ReturnType<typeof setTimeout> | null = null
const currentDialog = (version: number) =>
  alive && uploadModalVisible.value && version === dialogVersion
const stopSharePolling = () => {
  if (sharePollTimer !== null) clearTimeout(sharePollTimer)
  sharePollTimer = null
}
const startSharePolling = (interval: number, dialog: number, authorization: number) => {
  stopSharePolling()
  const current = () => currentDialog(dialog) && authorization === authVersion
  if (!current()) return
  sharePollTimer = setTimeout(
    async () => {
      sharePollTimer = null
      if (!current()) return
      const status = await pollShareAuth()
      if (!current()) return
      if (!status) {
        startSharePolling(interval, dialog, authorization)
        return
      }
      shareAuth.value = status
      if (status.status === 'pending')
        startSharePolling(status.interval || interval, dialog, authorization)
      else if (status.status === 'authorized')
        message.success(
          t('plugins.general_adapter.panel.edit.share.authorized', {
            name: status.displayName || status.username,
          })
        )
    },
    Math.max(interval, 1) * 1000
  )
}
const refreshShareRisks = async (name: string, dialog: number): Promise<boolean> => {
  const request = ++riskVersion
  const risks = (
    await templateRequest<{ risks: ShareRiskItem[] }>('inspect', {
      configName: name || t('plugins.general_adapter.panel.edit.scriptName'),
    })
  )?.risks
  if (!currentDialog(dialog) || request !== riskVersion || name !== uploadForm.config_name)
    return false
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
  dialogOpen = true
  const dialog = ++dialogVersion
  const authorization = ++authVersion
  stopSharePolling()
  uploadModalVisible.value = true
  uploadLoading.value = false
  dialogLoading.value = true
  shareAuthLoading.value = false
  if (!uploadForm.config_name) uploadForm.config_name = props.panel.scriptName?.value || ''
  // 开启新弹窗前完成上次撤销，避免迟到的撤销把新授权一并取消。
  try {
    if (starting) await starting
    if (cancelling) await cancelling
    if (!currentDialog(dialog) || authorization !== authVersion) return
    const status = await getShareAuthStatus()
    if (!currentDialog(dialog) || authorization !== authVersion) return
    if (status) shareAuth.value = status
    if (status?.status === 'pending') startSharePolling(status.interval || 5, dialog, authorization)
    if (
      !(await refreshShareRisks(uploadForm.config_name, dialog)) &&
      currentDialog(dialog) &&
      shareError.value
    ) {
      message.error(shareError.value)
    }
  } finally {
    if (dialog === dialogVersion) dialogLoading.value = false
  }
}
const closeUploadModal = async () => {
  if (!dialogOpen) {
    // 手动关闭后立即返回时，等同一次撤销完成，再由宿主终止面板请求。
    await cancelShareAuth()
    return
  }
  dialogOpen = false
  uploadModalVisible.value = false
  dialogVersion++
  authVersion++
  riskVersion++
  stopSharePolling()
  await cancelShareAuth()
}
const handleUploadCancel = () => closeUploadModal()
const openShareVerificationPage = () => {
  const uri = shareAuth.value.verificationUri
  if (uri && /^https?:\/\//i.test(uri)) {
    props.panel.openExternal(uri)
    return
  }
}
const handleStartShareAuth = async () => {
  if (
    !uploadModalVisible.value ||
    dialogLoading.value ||
    uploadLoading.value ||
    shareAuthLoading.value
  )
    return
  const dialog = dialogVersion
  const authorization = ++authVersion
  const current = () => currentDialog(dialog) && authorization === authVersion
  stopSharePolling()
  shareAuthLoading.value = true
  try {
    const status = await startShareAuth()
    if (!current()) return
    if (!status) {
      message.error(shareError.value ?? t('plugins.general_adapter.panel.edit.share.startFailed'))
      return
    }
    shareAuth.value = status
    openShareVerificationPage()
    if (status.status === 'pending') startSharePolling(status.interval || 5, dialog, authorization)
  } finally {
    if (current()) shareAuthLoading.value = false
  }
}
const handleCancelShareAuth = async () => {
  const dialog = dialogVersion
  const authorization = ++authVersion
  stopSharePolling()
  const status = await cancelShareAuth(true)
  if (currentDialog(dialog) && authorization === authVersion) {
    shareAuth.value = status ?? { ...IDLE_SHARE_AUTH }
    shareAuthLoading.value = false
  }
}
const handleUpload = async () => {
  if (
    !uploadModalVisible.value ||
    dialogLoading.value ||
    shareAuthLoading.value ||
    uploadLoading.value
  )
    return
  const dialog = dialogVersion
  const snapshot = { configName: uploadForm.config_name, description: uploadForm.description }
  const authorization = authVersion
  const current = () =>
    currentDialog(dialog) &&
    !shareAuthLoading.value &&
    authorization === authVersion &&
    snapshot.configName === uploadForm.config_name &&
    snapshot.description === uploadForm.description
  uploadLoading.value = true
  try {
    try {
      await uploadFormRef.value?.validate()
    } catch {
      return
    }
    if (!current()) return
    if (shareAuth.value.status !== 'authorized') {
      message.warning(t('plugins.general_adapter.panel.edit.share.loginRequired'))
      return
    }
    if (!(await refreshShareRisks(snapshot.configName, dialog))) {
      if (current())
        message.error(
          shareError.value ?? t('plugins.general_adapter.panel.edit.uploadFailedCheckYour')
        )
      return
    }
    if (!current()) return
    if (shareRisks.value.length > 0 && !riskAcknowledged.value) {
      message.warning(t('plugins.general_adapter.panel.edit.share.riskConfirm'))
      return
    }
    const uploaded = await templateRequest('upload', {
      ...snapshot,
      acknowledged: riskAcknowledged.value,
    })
    if (!currentDialog(dialog)) return
    if (!uploaded) {
      const errorMsg =
        shareError.value ?? t('plugins.general_adapter.panel.edit.uploadFailedCheckYour')
      message.error(errorMsg)
      const authorization = authVersion
      const status = await getShareAuthStatus()
      if (currentDialog(dialog) && authorization === authVersion && status) shareAuth.value = status
      return
    }
    message.success(t('plugins.general_adapter.panel.edit.configurationUploadedItWill'))
    if (current()) {
      dialogOpen = false
      uploadModalVisible.value = false
      dialogVersion++
      stopSharePolling()
      uploadForm.config_name = ''
      uploadForm.description = ''
      shareRisks.value = []
      riskAcknowledged.value = false
    }
  } finally {
    if (dialog === dialogVersion) uploadLoading.value = false
  }
}
const unregisterLeave = props.panel.registerBeforeLeave?.(async () => {
  await closeUploadModal()
  return true
})
onUnmounted(() => {
  alive = false
  unregisterLeave?.()
  stopSharePolling()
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
    :ok-disabled="dialogLoading || shareAuthLoading"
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
    >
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

      <a-form-item name="description" :label="t('plugins.general_adapter.panel.edit.description')">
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

      <a-alert
        v-if="shareAuth.status === 'authorized'"
        type="success"
        show-icon
        class="share-auth-alert"
        :message="
          t('plugins.general_adapter.panel.edit.share.signedInAs', {
            name: shareAuth.displayName || shareAuth.username,
          })
        "
      >
        <template #description>
          <div class="share-auth-idle">
            <p>{{ t('plugins.general_adapter.panel.edit.share.signedInDesc') }}</p>
            <a-button size="small" :loading="shareAuthLoading" @click="handleStartShareAuth">{{
              t('plugins.general_adapter.panel.edit.share.switchAccount')
            }}</a-button>
          </div>
        </template>
      </a-alert>
      <a-alert
        v-else
        type="warning"
        show-icon
        class="share-auth-alert"
        :message="t('plugins.general_adapter.panel.edit.share.loginRequired')"
      >
        <template #description>
          <div v-if="shareAuth.status === 'pending'" class="share-auth-pending">
            <p>{{ t('plugins.general_adapter.panel.edit.share.pendingDesc') }}</p>
            <p class="share-user-code">{{ shareAuth.userCode }}</p>
            <a-space>
              <a-button size="small" @click="openShareVerificationPage">{{
                t('plugins.general_adapter.panel.edit.share.reopenBrowser')
              }}</a-button>
              <a-button size="small" @click="handleCancelShareAuth">{{
                t('plugins.general_adapter.panel.edit.share.cancelAuth')
              }}</a-button>
            </a-space>
          </div>
          <div v-else class="share-auth-idle">
            <p>
              {{
                shareAuth.message || t('plugins.general_adapter.panel.edit.share.loginRequiredDesc')
              }}
            </p>
            <a-button
              type="primary"
              size="small"
              :loading="shareAuthLoading"
              @click="handleStartShareAuth"
              >{{ t('plugins.general_adapter.panel.edit.share.startLogin') }}</a-button
            >
          </div>
        </template>
      </a-alert>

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
.share-auth-alert,
.share-risk-alert {
  margin-bottom: 12px;
}

[data-plugin-id='general_adapter'] .share-auth-pending p,
[data-plugin-id='general_adapter'] .share-auth-idle p {
  margin: 0 0 8px;
}

.share-user-code {
  font-family: var(--ant-font-family-code, monospace);
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 3px;
}

.share-risk-list {
  margin: 0 0 8px;
  padding-left: 18px;
}
</style>
