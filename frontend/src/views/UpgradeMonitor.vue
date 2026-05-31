<template>
  <div class="upgrade-monitor">
    <el-row :gutter="20" class="stat-row">
      <el-col :span="4" v-for="card in statCards" :key="card.label">
        <el-card shadow="hover" class="mini-stat" :body-style="{ padding: '16px' }">
          <div class="mini-stat-value" :style="{ color: card.color }">{{ card.value }}</div>
          <div class="mini-stat-label">{{ card.label }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="hover" style="margin-top: 20px;">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span>OTA升级任务监控看板</span>
          <div>
            <el-select v-model="filterStatus" placeholder="状态筛选" clearable style="width:140px;margin-right:12px" @change="loadTasks">
              <el-option label="待执行" value="pending" />
              <el-option label="下载中" value="downloading" />
              <el-option label="安装中" value="installing" />
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
            </el-select>
            <el-button type="primary" size="small" @click="showCreateDialog = true">
              <el-icon><Plus /></el-icon> 创建升级任务
            </el-button>
            <el-button size="small" @click="loadTasks">
              <el-icon><Refresh /></el-icon> 刷新
            </el-button>
          </div>
        </div>
      </template>

      <el-table :data="tasks" stripe>
        <el-table-column prop="id" label="任务ID" width="220" show-overflow-tooltip />
        <el-table-column prop="gateway_id" label="网关ID" width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small" effect="dark">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="progress" label="进度" width="220">
          <template #default="{ row }">
            <el-progress
              :percentage="row.progress"
              :status="row.status === 'failed' ? 'exception' : row.status === 'success' ? 'success' : row.status === 'downloading' ? undefined : undefined"
              :stroke-width="18"
              :text-inside="true"
            />
          </template>
        </el-table-column>
        <el-table-column prop="diff_patch_id" label="差分升级" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.diff_patch_id" type="success" size="small">是</el-tag>
            <el-tag v-else type="info" size="small">否</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="error_message" label="错误信息" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="row.error_message" style="color: #f56c6c">{{ row.error_message }}</span>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'pending' || row.status === 'downloading'"
              type="warning" text size="small"
              @click="handleCancel(row.id)"
            >取消</el-button>
            <el-button
              v-if="row.status === 'failed'"
              type="primary" text size="small"
              @click="handleRetry(row.id)"
            >重试</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-row :gutter="20" style="margin-top: 20px;">
      <el-col :span="12">
        <el-card shadow="hover">
          <template #header><span>升级趋势</span></template>
          <v-chart :option="trendOption" style="height: 300px" autoresize />
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card shadow="hover">
          <template #header><span>实时进度监控 (SSE)</span></template>
          <div class="live-feed">
            <div v-for="(evt, idx) in liveEvents" :key="idx" class="live-event" :class="evt.status">
              <span class="evt-time">{{ evt.timestamp }}</span>
              <el-tag :type="statusTagType(evt.status)" size="small">{{ statusLabel(evt.status) }}</el-tag>
              <span class="evt-gw">网关: {{ evt.gateway_id?.slice(0, 8) }}...</span>
              <span class="evt-progress">进度: {{ evt.progress }}%</span>
            </div>
            <el-empty v-if="liveEvents.length === 0" description="等待实时数据..." :image-size="60" />
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="showCreateDialog" title="创建升级任务" width="550px">
      <el-form :model="createForm" label-width="120px">
        <el-form-item label="目标网关">
          <el-select v-model="createForm.gateway_id" placeholder="选择网关" filterable style="width:100%">
            <el-option v-for="gw in gateways" :key="gw.id" :label="`${gw.name} (${gw.model})`" :value="gw.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标固件">
          <el-select v-model="createForm.target_firmware_id" placeholder="选择固件版本" style="width:100%">
            <el-option v-for="fw in firmwareList" :key="fw.id" :label="`${fw.model} - ${fw.version}`" :value="fw.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="使用差分升级">
          <el-switch v-model="createForm.use_diff" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreateTask" :loading="creating">创建任务</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { TooltipComponent, GridComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { useUpgradeStore } from '@/stores/upgrade'
import { useGatewayStore } from '@/stores/gateway'
import { storeToRefs } from 'pinia'
import { firmwareApi } from '@/api'
import type { Firmware } from '@/types'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'

use([LineChart, TooltipComponent, GridComponent, CanvasRenderer])

const upgradeStore = useUpgradeStore()
const gatewayStore = useGatewayStore()
const { tasks, dashboard } = storeToRefs(upgradeStore)
const { gateways } = storeToRefs(gatewayStore)
const firmwareList = ref<Firmware[]>([])

const filterStatus = ref('')
const showCreateDialog = ref(false)
const creating = ref(false)
const liveEvents = ref<any[]>([])

const createForm = ref({
  gateway_id: '',
  target_firmware_id: '',
  use_diff: true,
})

const statCards = computed(() => [
  { label: '总任务', value: dashboard.value?.total || 0, color: '#409eff' },
  { label: '待执行', value: dashboard.value?.pending || 0, color: '#909399' },
  { label: '进行中', value: (dashboard.value?.downloading || 0) + (dashboard.value?.installing || 0), color: '#e6a23c' },
  { label: '成功', value: dashboard.value?.success || 0, color: '#67c23a' },
  { label: '失败', value: dashboard.value?.failed || 0, color: '#f56c6c' },
  { label: '成功率', value: `${dashboard.value?.success_rate || 0}%`, color: '#409eff' },
])

const trendOption = ref({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: { type: 'category', data: [] as string[] },
  yAxis: { type: 'value' },
  series: [
    { name: '成功', type: 'line', smooth: true, data: [] as number[], areaStyle: { opacity: 0.2 }, itemStyle: { color: '#67c23a' } },
    { name: '失败', type: 'line', smooth: true, data: [] as number[], areaStyle: { opacity: 0.2 }, itemStyle: { color: '#f56c6c' } },
  ],
})

let sse: EventSource | null = null
let refreshTimer: ReturnType<typeof setInterval> | null = null

function statusTagType(status: string) {
  const map: Record<string, string> = { success: 'success', failed: 'danger', pending: 'info', downloading: '', installing: 'warning', rolled_back: 'warning' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { pending: '待执行', downloading: '下载中', installing: '安装中', success: '成功', failed: '失败', rolled_back: '已回滚' }
  return map[status] || status
}

function formatTime(t: string) {
  return dayjs(t).format('YYYY-MM-DD HH:mm:ss')
}

async function loadTasks() {
  await upgradeStore.fetchTasks({ status: filterStatus.value || undefined })
  await upgradeStore.fetchDashboard()
}

async function handleCreateTask() {
  if (!createForm.value.gateway_id || !createForm.value.target_firmware_id) {
    ElMessage.warning('请选择网关和固件')
    return
  }
  creating.value = true
  try {
    await upgradeStore.createTask(createForm.value)
    ElMessage.success('升级任务已创建')
    showCreateDialog.value = false
    await loadTasks()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  } finally {
    creating.value = false
  }
}

async function handleCancel(id: string) {
  await ElMessageBox.confirm('确认取消此升级任务?', '提示')
  await upgradeStore.cancelTask(id)
  ElMessage.success('任务已取消')
  await loadTasks()
}

async function handleRetry(id: string) {
  await upgradeStore.retryTask(id)
  ElMessage.success('任务已重试')
  await loadTasks()
}

function connectSSE() {
  try {
    sse = new EventSource('/api/sse/upgrades')
    sse.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (Array.isArray(data)) {
          data.forEach((item: any) => {
            liveEvents.value.unshift({
              ...item,
              timestamp: dayjs().format('HH:mm:ss'),
            })
          })
          if (liveEvents.value.length > 50) {
            liveEvents.value = liveEvents.value.slice(0, 50)
          }
        }
      } catch (e) { /* ignore parse errors */ }
    }
  } catch (e) {
    console.warn('SSE connection failed:', e)
  }
}

function simulateTrend() {
  const opt = trendOption.value
  const now = dayjs().format('HH:mm')
  opt.xAxis.data.push(now)
  opt.series[0].data.push(Math.floor(Math.random() * 5 + 1))
  opt.series[1].data.push(Math.floor(Math.random() * 2))
  if (opt.xAxis.data.length > 24) {
    opt.xAxis.data.shift()
    opt.series.forEach((s: any) => s.data.shift())
  }
}

onMounted(async () => {
  await gatewayStore.fetchGateways()
  const { data } = await firmwareApi.list()
  firmwareList.value = data
  await loadTasks()
  connectSSE()
  refreshTimer = setInterval(() => {
    loadTasks()
    simulateTrend()
  }, 10000)
})

onUnmounted(() => {
  if (sse) sse.close()
  if (refreshTimer) clearInterval(refreshTimer)
})
</script>

<style scoped>
.upgrade-monitor {
  max-width: 1400px;
}

.stat-row .mini-stat {
  text-align: center;
}

.mini-stat-value {
  font-size: 28px;
  font-weight: 700;
}

.mini-stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 4px;
}

.live-feed {
  max-height: 300px;
  overflow-y: auto;
}

.live-event {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-radius: 6px;
  margin-bottom: 6px;
  background: #f5f7fa;
  font-size: 13px;
}

.live-event.success {
  border-left: 3px solid #67c23a;
}

.live-event.failed {
  border-left: 3px solid #f56c6c;
}

.evt-time {
  color: #909399;
  font-family: monospace;
  font-size: 12px;
}

.evt-gw {
  color: #606266;
}

.evt-progress {
  color: #409eff;
  font-weight: 600;
}
</style>
