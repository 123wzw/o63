<template>
  <div class="config-view">
    <el-row :gutter="20" class="status-row">
      <el-col :span="24">
        <el-card shadow="hover" :body-style="{ padding: '12px 16px' }">
          <div class="mqtt-status-bar">
            <span class="status-label">MQTT 状态:</span>
            <el-tag :type="mqttConnected ? 'success' : 'danger'" :effect="mqttConnected ? 'light' : 'dark'" size="small">
              {{ mqttConnected ? '已连接' : '未连接' }}
            </el-tag>
            <span v-if="mqttConnected" class="status-detail">
              <el-icon size="12"><CircleCheck /></el-icon>
              {{ mqttStatus.broker_host }}:{{ mqttStatus.broker_port }}
            </span>
            <span v-else class="status-detail warning">
              <el-icon size="12"><Warning /></el-icon>
              配置下发将被保存到数据库并在恢复连接后重试
            </span>
            <span v-if="mqttStatus.pending_queue_size > 0" class="queue-info">
              待发送队列: {{ mqttStatus.pending_queue_size }}
            </span>
            <el-button type="primary" text size="small" @click="checkMqttStatus" :loading="checkingStatus">
              刷新状态
            </el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 16px;">
      <el-col :span="14">
        <el-card shadow="hover">
          <template #header>
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span>配置模板</span>
              <el-button type="primary" size="small" @click="openTemplateDialog()">
                <el-icon><Plus /></el-icon> 新增模板
              </el-button>
            </div>
          </template>
          <el-table :data="templates" v-loading="loading" stripe>
            <el-table-column prop="name" label="模板名称" width="160" />
            <el-table-column prop="model_compatibility" label="适用型号" width="120">
              <template #default="{ row }">
                {{ row.model_compatibility || '通用' }}
              </template>
            </el-table-column>
            <el-table-column prop="version" label="版本" width="80" />
            <el-table-column prop="description" label="描述" show-overflow-tooltip />
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" text size="small" @click="openTemplateDialog(row)">编辑</el-button>
                <el-button
                  type="success"
                  text
                  size="small"
                  @click="openApplyDialog(row)"
                  :disabled="!mqttConnected && mqttStatus.pending_queue_size >= 1000"
                >
                  下发
                </el-button>
                <el-popconfirm title="确认删除?" @confirm="handleDeleteTemplate(row.id)">
                  <template #reference>
                    <el-button type="danger" text size="small">删除</el-button>
                  </template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="10">
        <el-card shadow="hover">
          <template #header>
            <span>配置预览</span>
          </template>
          <div v-if="previewContent" class="config-preview">
            <pre>{{ previewContent }}</pre>
          </div>
          <el-empty v-else description="选择模板查看预览" />
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="templateDialogVisible" :title="editingTemplate ? '编辑模板' : '新增模板'" width="750px">
      <el-form :model="templateForm" label-width="120px">
        <el-form-item label="模板ID" v-if="!editingTemplate">
          <el-input v-model="templateForm.id" placeholder="唯一标识" />
        </el-form-item>
        <el-form-item label="模板名称">
          <el-input v-model="templateForm.name" placeholder="模板名称" />
        </el-form-item>
        <el-form-item label="适用型号">
          <el-input v-model="templateForm.model_compatibility" placeholder="留空表示通用" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="templateForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="模板内容">
          <el-input v-model="templateForm.template_content" type="textarea" :rows="12" placeholder="Jinja2模板内容，如 {{ gateway_id }}" />
        </el-form-item>
        <el-form-item label="变量Schema">
          <el-input v-model="templateForm.variables_schema" type="textarea" :rows="4" placeholder='JSON Schema 定义模板变量，如 {"type":"object","properties":{...}}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="templateDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleTemplateSubmit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="applyDialogVisible" title="配置下发" width="650px" :close-on-click-modal="!applying">
      <el-form label-width="100px">
        <el-form-item label="模板">
          <el-input :model-value="applyTemplate?.name" disabled />
        </el-form-item>
        <el-form-item label="目标网关">
          <el-select v-model="applyGatewayId" placeholder="选择网关" filterable style="width: 100%">
            <el-option v-for="gw in gateways" :key="gw.id" :label="`${gw.name} (${gw.model})`" :value="gw.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="模板变量">
          <el-input v-model="applyVariables" type="textarea" :rows="6" placeholder='输入JSON变量，如 {"gateway_id":"gw001","mqtt_broker_host":"192.168.1.1"}' />
        </el-form-item>

        <el-form-item v-if="applyStatus !== 'idle'" label="下发状态">
          <div class="apply-status">
            <div class="status-step" :class="{ active: applyStatus !== 'idle' }">
              <el-icon :size="20"><Check v-if="applyStatus !== 'idle'" /><Loading v-else /></el-icon>
              <span>保存到数据库</span>
            </div>
            <div class="status-step" :class="{ active: applyStatus === 'sending' || applyStatus === 'sent' || applyStatus === 'queued', success: applyStatus === 'sent', warning: applyStatus === 'queued', error: applyStatus === 'failed' }">
              <el-icon :size="20">
                <Check v-if="applyStatus === 'sent'" />
                <Warning v-else-if="applyStatus === 'queued'" />
                <CircleClose v-else-if="applyStatus === 'failed'" />
                <Loading v-else-if="applyStatus === 'sending'" />
                <Timer v-else />
              </el-icon>
              <span>MQTT下发</span>
            </div>
            <div class="status-step" :class="{ success: applyStatus === 'sent' }">
              <el-icon :size="20"><Check v-if="applyStatus === 'sent'" /><Timer v-else /></el-icon>
              <span>网关确认</span>
            </div>
          </div>

          <el-alert
            v-if="applyStatus === 'queued'"
            type="warning"
            title="MQTT未连接"
            description="配置已保存到数据库，将在MQTT连接恢复后自动下发"
            :closable="false"
            style="margin-top: 12px;"
            show-icon
          />
          <el-alert
            v-if="applyStatus === 'failed'"
            type="error"
            :title="applyError || '下发失败'"
            description="请检查MQTT broker连接状态后重试"
            :closable="false"
            style="margin-top: 12px;"
            show-icon
          />
          <el-alert
            v-if="applyStatus === 'sent'"
            type="success"
            title="下发成功"
            description="配置已发送到网关"
            :closable="false"
            style="margin-top: 12px;"
            show-icon
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyDialogVisible = false" :disabled="applyStatus === 'sending'">
          {{ applyStatus !== 'idle' ? '关闭' : '取消' }}
        </el-button>
        <el-button
          v-if="applyStatus === 'failed' || applyStatus === 'queued'"
          type="primary"
          @click="handleApply"
          :loading="applying"
        >
          重试下发
        </el-button>
        <el-button
          v-else-if="applyStatus === 'idle'"
          type="primary"
          @click="handleApply"
          :loading="applying"
        >
          下发配置
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useConfigStore } from '@/stores/config'
import { useGatewayStore } from '@/stores/gateway'
import { storeToRefs } from 'pinia'
import type { ConfigTemplate } from '@/types'
import { ElMessage } from 'element-plus'
import axios from 'axios'

const configStore = useConfigStore()
const gatewayStore = useGatewayStore()
const { templates, loading } = storeToRefs(configStore)
const { gateways } = storeToRefs(gatewayStore)

const templateDialogVisible = ref(false)
const applyDialogVisible = ref(false)
const editingTemplate = ref<ConfigTemplate | null>(null)
const previewContent = ref('')
const applyTemplate = ref<ConfigTemplate | null>(null)
const applyGatewayId = ref('')
const applyVariables = ref('{}')
const applying = ref(false)
const checkingStatus = ref(false)

const mqttConnected = ref(true)
const mqttStatus = ref<any>({
  connected: true,
  pending_queue_size: 0,
  broker_host: '-',
  broker_port: '-',
})

const applyStatus = ref<'idle' | 'saving' | 'sending' | 'sent' | 'queued' | 'failed'>('idle')
const applyError = ref('')

let statusPollTimer: ReturnType<typeof setInterval> | null = null

const templateForm = ref<Partial<ConfigTemplate>>({
  id: '',
  name: '',
  description: '',
  template_content: '',
  variables_schema: '',
  model_compatibility: '',
})

async function checkMqttStatus() {
  checkingStatus.value = true
  try {
    const { data } = await axios.get('/api/config/mqtt/status')
    mqttStatus.value = data
    mqttConnected.value = data.connected
  } catch (e) {
    mqttConnected.value = false
    mqttStatus.value = { connected: false, pending_queue_size: 0, broker_host: '-', broker_port: '-' }
  } finally {
    checkingStatus.value = false
  }
}

function openTemplateDialog(tmpl?: ConfigTemplate) {
  if (tmpl) {
    editingTemplate.value = tmpl
    templateForm.value = { ...tmpl }
    previewContent.value = tmpl.template_content
  } else {
    editingTemplate.value = null
    templateForm.value = { id: '', name: '', description: '', template_content: '', variables_schema: '', model_compatibility: '' }
    previewContent.value = ''
  }
  templateDialogVisible.value = true
}

function openApplyDialog(tmpl: ConfigTemplate) {
  applyTemplate.value = tmpl
  applyGatewayId.value = ''
  applyVariables.value = '{}'
  applyStatus.value = 'idle'
  applyError.value = ''
  applyDialogVisible.value = true
}

async function handleTemplateSubmit() {
  try {
    if (editingTemplate.value) {
      await configStore.updateTemplate(editingTemplate.value.id, templateForm.value)
      ElMessage.success('模板已更新')
    } else {
      await configStore.createTemplate(templateForm.value)
      ElMessage.success('模板已创建')
    }
    templateDialogVisible.value = false
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '操作失败')
  }
}

async function handleDeleteTemplate(id: string) {
  await configStore.deleteTemplate(id)
  ElMessage.success('模板已删除')
}

async function handleApply() {
  if (!applyGatewayId.value) {
    ElMessage.warning('请选择目标网关')
    return
  }

  applyStatus.value = 'sending'
  applyError.value = ''

  try {
    const vars = JSON.parse(applyVariables.value)
    applying.value = true

    try {
      const { data } = await axios.post('/api/config/apply', {
        gateway_id: applyGatewayId.value,
        template_id: applyTemplate.value!.id,
        variables: vars,
      })

      const publishStatus = data.publish_status
      if (publishStatus.success) {
        applyStatus.value = 'sent'
        ElMessage.success('配置下发成功')
      } else if (publishStatus.queued) {
        applyStatus.value = 'queued'
        ElMessage.warning('配置已保存并排队，MQTT连接后将自动下发')
      } else {
        applyStatus.value = 'failed'
        applyError.value = publishStatus.reason || 'MQTT下发失败'
        ElMessage.error('配置保存成功但MQTT下发失败')
      }
    } catch (e: any) {
      if (e.response?.status === 503) {
        applyStatus.value = 'failed'
        applyError.value = e.response?.data?.detail?.message || 'MQTT服务不可用'
        ElMessage.warning('配置已保存，但MQTT下发失败')
      } else {
        applyStatus.value = 'failed'
        applyError.value = e.response?.data?.detail || '下发失败'
        throw e
      }
    }
  } catch (e: any) {
    if (applyStatus.value !== 'failed') {
      ElMessage.error(e.response?.data?.detail || '下发失败')
    }
  } finally {
    applying.value = false
  }
}

onMounted(async () => {
  await configStore.fetchTemplates()
  await gatewayStore.fetchGateways()
  await checkMqttStatus()

  statusPollTimer = setInterval(() => {
    checkMqttStatus()
  }, 15000)
})

onUnmounted(() => {
  if (statusPollTimer) {
    clearInterval(statusPollTimer)
  }
})
</script>

<style scoped>
.config-view {
  max-width: 1400px;
}

.status-row {
  margin-bottom: 4px;
}

.mqtt-status-bar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.status-label {
  font-weight: 500;
  color: #606266;
}

.status-detail {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: #909399;
}

.status-detail.warning {
  color: #e6a23c;
}

.queue-info {
  margin-left: auto;
  font-size: 13px;
  color: #e6a23c;
}

.config-preview {
  background: #1e1e2e;
  color: #cdd6f4;
  border-radius: 6px;
  padding: 16px;
  overflow-x: auto;
  max-height: 500px;
}

.config-preview pre {
  font-family: 'Fira Code', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  margin: 0;
}

.apply-status {
  display: flex;
  align-items: center;
  justify-content: space-around;
  padding: 16px 8px;
  background: #f5f7fa;
  border-radius: 8px;
}

.status-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #c0c4cc;
  opacity: 0.5;
  transition: all 0.3s;
}

.status-step.active {
  opacity: 1;
  color: #409eff;
}

.status-step.success {
  opacity: 1;
  color: #67c23a;
}

.status-step.warning {
  opacity: 1;
  color: #e6a23c;
}

.status-step.error {
  opacity: 1;
  color: #f56c6c;
}

.status-step span {
  font-size: 12px;
}
</style>
