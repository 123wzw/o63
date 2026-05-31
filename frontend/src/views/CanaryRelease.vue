<template>
  <div class="canary-release-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>灰度发布管理</span>
          <el-button type="primary" @click="createDialogVisible = true">
            <el-icon><Plus /></el-icon>
            创建发布批次
          </el-button>
        </div>
      </template>

      <el-table :data="batches" v-loading="loading" stripe>
        <el-table-column prop="name" label="批次名称" width="180">
          <template #default="{ row }">
            <div class="batch-name">
              <span>{{ row.name }}</span>
              <el-tag :type="getStatusType(row.status)" size="small" style="margin-left: 8px">
                {{ getStatusText(row.status) }}
              </el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="target_firmware_version" label="目标版本" width="120" />
        <el-table-column prop="total_gateways" label="设备总数" width="100" align="center" />
        <el-table-column label="进度" width="200">
          <template #default="{ row }">
            <el-progress
              :percentage="row.success_rate"
              :color="getProgressColor(row.success_rate, row.success_threshold)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="success_count" label="成功" width="80" align="center">
          <template #default="{ row }">
            <span class="text-success">{{ row.success_count }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="failed_count" label="失败" width="80" align="center">
          <template #default="{ row }">
            <span class="text-danger" v-if="row.failed_count > 0">{{ row.failed_count }}</span>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="batch_size" label="每批大小" width="100" align="center" />
        <el-table-column prop="success_threshold" label="成功率阈值" width="100">
          <template #default="{ row }">{{ row.success_threshold }}%</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="viewDetail(row)">详情</el-button>
            <el-button
              v-if="row.status === 'created'"
              type="success"
              size="small"
              @click="startBatch(row)"
            >
              启动
            </el-button>
            <el-button
              v-if="row.status === 'running'"
              type="warning"
              size="small"
              @click="pauseBatch(row)"
            >
              暂停
            </el-button>
            <el-button
              v-if="row.status === 'paused'"
              type="success"
              size="small"
              @click="resumeBatch(row)"
            >
              继续
            </el-button>
            <el-button
              v-if="['created', 'running', 'paused'].includes(row.status)"
              type="danger"
              size="small"
              @click="cancelBatch(row)"
            >
              取消
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="createDialogVisible"
      title="创建灰度发布批次"
      width="700px"
      :close-on-click-modal="false"
    >
      <el-form :model="batchForm" label-width="120px">
        <el-form-item label="批次名称" required>
          <el-input v-model="batchForm.name" placeholder="请输入批次名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="batchForm.description"
            type="textarea"
            :rows="2"
            placeholder="请输入描述"
          />
        </el-form-item>
        <el-form-item label="目标固件" required>
          <el-select v-model="batchForm.target_firmware_id" placeholder="请选择固件" style="width: 100%">
            <el-option
              v-for="fw in firmwares"
              :key="fw.id"
              :label="`${fw.model} - v${fw.version}`"
              :value="fw.id"
            />
          </el-select>
        </el-form-item>
        <el-divider content-position="left">筛选条件</el-divider>
        <el-form-item label="设备型号">
          <el-select v-model="batchForm.filter_model" placeholder="全部型号" clearable style="width: 100%">
            <el-option
              v-for="model in filterOptions.models"
              :key="model"
              :label="model"
              :value="model"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="区域">
          <el-select v-model="batchForm.filter_location" placeholder="全部区域" clearable style="width: 100%">
            <el-option
              v-for="loc in filterOptions.locations"
              :key="loc"
              :label="loc"
              :value="loc"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="在线状态">
          <el-select v-model="batchForm.filter_status" placeholder="全部状态" clearable style="width: 100%">
            <el-option
              v-for="status in filterOptions.statuses"
              :key="status"
              :label="status === 'online' ? '在线' : status === 'offline' ? '离线' : '维护中'"
              :value="status"
            />
          </el-select>
        </el-form-item>
        <el-divider content-position="left">发布策略</el-divider>
        <el-form-item label="每批设备数">
          <el-input-number v-model="batchForm.batch_size" :min="1" :max="100" />
        </el-form-item>
        <el-form-item label="成功率阈值">
          <el-slider
            v-model="batchForm.success_threshold"
            :min="50"
            :max="100"
            :step="5"
            show-input
          />
          <div class="tip">
            当批次成功率低于此值时，将暂停下一批发布
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createBatch">创建批次</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="detailDialogVisible"
      title="批次详情"
      width="900px"
    >
      <el-descriptions v-if="selectedBatch" :column="3" border>
        <el-descriptions-item label="批次名称">{{ selectedBatch.name }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="getStatusType(selectedBatch.status)">
            {{ getStatusText(selectedBatch.status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="目标版本">{{ selectedBatch.target_firmware_version }}</el-descriptions-item>
        <el-descriptions-item label="设备总数" :span="2">{{ selectedBatch.total_gateways }}</el-descriptions-item>
        <el-descriptions-item label="成功率">
          <span :class="selectedBatch.success_rate >= selectedBatch.success_threshold ? 'text-success' : 'text-warning'">
            {{ selectedBatch.success_rate }}%
          </span>
        </el-descriptions-item>
        <el-descriptions-item label="成功数" class="text-success">{{ selectedBatch.success_count }}</el-descriptions-item>
        <el-descriptions-item label="失败数" class="text-danger">{{ selectedBatch.failed_count }}</el-descriptions-item>
        <el-descriptions-item label="当前批次">第 {{ selectedBatch.current_batch }} 批</el-descriptions-item>
      </el-descriptions>

      <el-tabs v-model="detailTab" style="margin-top: 20px">
        <el-tab-pane label="升级任务" name="tasks">
          <el-table :data="batchTasks" size="small">
            <el-table-column prop="gateway_id" label="网关ID" width="200" />
            <el-table-column prop="gateway_name" label="网关名称" width="150" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="getTaskStatusType(row.status)" size="small">
                  {{ row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="进度" width="150">
              <template #default="{ row }">
                <el-progress :percentage="row.progress" :stroke-width="10" />
              </template>
            </el-table-column>
            <el-table-column prop="completed_at" label="完成时间" width="180" />
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="失败日志" name="failures">
          <el-table :data="batchFailures" size="small">
            <el-table-column prop="gateway_name" label="网关名称" width="150" />
            <el-table-column prop="error_message" label="错误信息" show-overflow-tooltip />
            <el-table-column prop="failed_at" label="失败时间" width="180" />
          </el-table>
          <el-empty v-if="batchFailures.length === 0" description="暂无失败记录" />
        </el-tab-pane>
      </el-tabs>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import type { UpgradeBatch, UpgradeBatchCreate, Firmware } from '@/types'
import { api } from '@/utils/api'

const batches = ref<UpgradeBatch[]>([])
const firmwares = ref<Firmware[]>([])
const filterOptions = reactive({
  models: [] as string[],
  locations: [] as string[],
  statuses: [] as string[],
})
const loading = ref(false)
const creating = ref(false)

const createDialogVisible = ref(false)
const batchForm = reactive<UpgradeBatchCreate>({
  name: '',
  description: '',
  target_firmware_id: '',
  filter_model: '',
  filter_location: '',
  filter_status: '',
  batch_size: 10,
  success_threshold: 95,
})

const detailDialogVisible = ref(false)
const detailTab = ref('tasks')
const selectedBatch = ref<UpgradeBatch | null>(null)
const batchTasks = ref<any[]>([])
const batchFailures = ref<any[]>([])

onMounted(async () => {
  await Promise.all([
    loadBatches(),
    loadFirmwares(),
    loadFilterOptions(),
  ])
})

const loadBatches = async () => {
  loading.value = true
  try {
    const res = await api.get<UpgradeBatch[]>('/api/advanced/upgrade/batches')
    batches.value = res.data
  } finally {
    loading.value = false
  }
}

const loadFirmwares = async () => {
  const res = await api.get<Firmware[]>('/api/firmwares')
  firmwares.value = res.data
}

const loadFilterOptions = async () => {
  const res = await api.get('/api/advanced/gateways/filters/options')
  Object.assign(filterOptions, res.data)
}

const createBatch = async () => {
  if (!batchForm.name || !batchForm.target_firmware_id) {
    ElMessage.warning('请填写必填项')
    return
  }

  creating.value = true
  try {
    await api.post('/api/advanced/upgrade/batches', batchForm)
    ElMessage.success('批次创建成功')
    createDialogVisible.value = false
    await loadBatches()
    Object.assign(batchForm, {
      name: '',
      description: '',
      target_firmware_id: '',
      filter_model: '',
      filter_location: '',
      filter_status: '',
      batch_size: 10,
      success_threshold: 95,
    })
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  } finally {
    creating.value = false
  }
}

const startBatch = async (batch: UpgradeBatch) => {
  await ElMessageBox.confirm(`确认启动批次 "${batch.name}"？`, '确认启动', {
    type: 'warning',
  })
  await api.post(`/api/advanced/upgrade/batches/${batch.id}/start`)
  ElMessage.success('批次已启动')
  await loadBatches()
}

const pauseBatch = async (batch: UpgradeBatch) => {
  await api.post(`/api/advanced/upgrade/batches/${batch.id}/pause`)
  ElMessage.success('批次已暂停')
  await loadBatches()
}

const resumeBatch = async (batch: UpgradeBatch) => {
  await api.post(`/api/advanced/upgrade/batches/${batch.id}/resume`)
  ElMessage.success('批次已恢复')
  await loadBatches()
}

const cancelBatch = async (batch: UpgradeBatch) => {
  await ElMessageBox.confirm(`确认取消批次 "${batch.name}"？`, '确认取消', {
    type: 'warning',
  })
  await api.post(`/api/advanced/upgrade/batches/${batch.id}/cancel`)
  ElMessage.success('批次已取消')
  await loadBatches()
}

const viewDetail = async (batch: UpgradeBatch) => {
  selectedBatch.value = batch
  detailDialogVisible.value = true

  try {
    const [tasksRes, failuresRes] = await Promise.all([
      api.get(`/api/advanced/upgrade/batches/${batch.id}/tasks`),
      api.get(`/api/advanced/upgrade/batches/${batch.id}/failures`),
    ])
    batchTasks.value = tasksRes.data.tasks || []
    batchFailures.value = failuresRes.data.failures || []
  } catch (e) {
    batchTasks.value = []
    batchFailures.value = []
  }
}

const getStatusType = (status: string) => {
  const map: Record<string, string> = {
    created: 'info',
    running: 'primary',
    paused: 'warning',
    completed: 'success',
    failed: 'danger',
    cancelled: 'info',
  }
  return map[status] || 'info'
}

const getStatusText = (status: string) => {
  const map: Record<string, string> = {
    created: '待启动',
    running: '进行中',
    paused: '已暂停',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
  }
  return map[status] || status
}

const getTaskStatusType = (status: string) => {
  const map: Record<string, string> = {
    pending: 'info',
    downloading: 'primary',
    installing: 'warning',
    success: 'success',
    failed: 'danger',
    rolled_back: 'info',
  }
  return map[status] || 'info'
}

const getProgressColor = (rate: number, threshold: number) => {
  if (rate >= threshold) return '#67c23a'
  if (rate >= threshold * 0.8) return '#e6a23c'
  return '#f56c6c'
}

const formatTime = (time: string) => {
  return new Date(time).toLocaleString('zh-CN')
}
</script>

<style scoped>
.canary-release-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.batch-name {
  display: flex;
  align-items: center;
}

.text-success {
  color: #67c23a;
  font-weight: bold;
}

.text-warning {
  color: #e6a23c;
  font-weight: bold;
}

.text-danger {
  color: #f56c6c;
  font-weight: bold;
}

.tip {
  color: #909399;
  font-size: 12px;
  margin-top: 8px;
}
</style>
