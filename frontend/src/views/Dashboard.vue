<template>
  <div class="dashboard">
    <el-row :gutter="20" class="stat-cards">
      <el-col :span="6" v-for="card in statCards" :key="card.label">
        <el-card shadow="hover" class="stat-card" :style="{ borderTop: `3px solid ${card.color}` }">
          <div class="stat-card-body">
            <div class="stat-info">
              <div class="stat-label">{{ card.label }}</div>
              <div class="stat-value" :style="{ color: card.color }">{{ card.value }}</div>
            </div>
            <el-icon :size="48" :style="{ color: card.color, opacity: 0.3 }">
              <component :is="card.icon" />
            </el-icon>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 20px;">
      <el-col :span="12">
        <el-card shadow="hover">
          <template #header>
            <span>网关状态分布</span>
          </template>
          <v-chart :option="statusPieOption" style="height: 320px" autoresize />
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card shadow="hover">
          <template #header>
            <span>升级任务概览</span>
          </template>
          <v-chart :option="upgradeBarOption" style="height: 320px" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 20px;">
      <el-col :span="24">
        <el-card shadow="hover">
          <template #header>
            <span>实时系统负载</span>
          </template>
          <v-chart :option="loadLineOption" style="height: 280px" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 20px;">
      <el-col :span="24">
        <el-card shadow="hover">
          <template #header>
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span>最近升级任务</span>
              <el-button type="primary" text @click="$router.push('/upgrades')">查看全部</el-button>
            </div>
          </template>
          <el-table :data="recentTasks" stripe>
            <el-table-column prop="id" label="任务ID" width="220" show-overflow-tooltip />
            <el-table-column prop="gateway_id" label="网关ID" width="180" show-overflow-tooltip />
            <el-table-column prop="status" label="状态" width="120">
              <template #default="{ row }">
                <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="progress" label="进度" width="180">
              <template #default="{ row }">
                <el-progress :percentage="row.progress" :status="row.status === 'failed' ? 'exception' : row.status === 'success' ? 'success' : undefined" :stroke-width="14" />
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="180">
              <template #default="{ row }">
                {{ formatTime(row.created_at) }}
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { PieChart, BarChart, LineChart } from 'echarts/charts'
import { TitleComponent, TooltipComponent, LegendComponent, GridComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { gatewayApi, upgradeApi } from '@/api'
import dayjs from 'dayjs'

use([PieChart, BarChart, LineChart, TitleComponent, TooltipComponent, LegendComponent, GridComponent, CanvasRenderer])

const onlineCount = ref(0)
const offlineCount = ref(0)
const maintenanceCount = ref(0)
const upgradingCount = ref(0)
const recentTasks = ref<any[]>([])
const upgradeStats = ref<any>({ total: 0, pending: 0, downloading: 0, installing: 0, success: 0, failed: 0, success_rate: 0 })

const statCards = computed(() => [
  { label: '在线网关', value: onlineCount.value, color: '#67c23a', icon: 'CircleCheck' },
  { label: '离线网关', value: offlineCount.value, color: '#f56c6c', icon: 'CircleClose' },
  { label: '升级中', value: upgradingCount.value, color: '#e6a23c', icon: 'Loading' },
  { label: '升级成功率', value: `${upgradeStats.value.success_rate}%`, color: '#409eff', icon: 'TrendCharts' },
])

const statusPieOption = computed(() => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
  legend: { bottom: 0 },
  series: [{
    type: 'pie',
    radius: ['40%', '70%'],
    avoidLabelOverlap: false,
    itemStyle: { borderRadius: 8, borderColor: '#fff', borderWidth: 2 },
    label: { show: true, formatter: '{b}\n{c}' },
    data: [
      { value: onlineCount.value, name: '在线', itemStyle: { color: '#67c23a' } },
      { value: offlineCount.value, name: '离线', itemStyle: { color: '#f56c6c' } },
      { value: maintenanceCount.value, name: '维护', itemStyle: { color: '#909399' } },
      { value: upgradingCount.value, name: '升级中', itemStyle: { color: '#e6a23c' } },
    ],
  }],
}))

const upgradeBarOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: ['待执行', '下载中', '安装中', '成功', '失败'] },
  yAxis: { type: 'value' },
  series: [{
    type: 'bar',
    barWidth: '50%',
    data: [
      { value: upgradeStats.value.pending, itemStyle: { color: '#909399' } },
      { value: upgradeStats.value.downloading, itemStyle: { color: '#409eff' } },
      { value: upgradeStats.value.installing, itemStyle: { color: '#e6a23c' } },
      { value: upgradeStats.value.success, itemStyle: { color: '#67c23a' } },
      { value: upgradeStats.value.failed, itemStyle: { color: '#f56c6c' } },
    ],
  }],
}))

const loadLineOption = ref({
  tooltip: { trigger: 'axis' },
  legend: { data: ['CPU使用率', '内存使用率', '磁盘使用率'] },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: { type: 'category', boundaryGap: false, data: [] as string[] },
  yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
  series: [
    { name: 'CPU使用率', type: 'line', smooth: true, data: [] as number[], itemStyle: { color: '#409eff' } },
    { name: '内存使用率', type: 'line', smooth: true, data: [] as number[], itemStyle: { color: '#67c23a' } },
    { name: '磁盘使用率', type: 'line', smooth: true, data: [] as number[], itemStyle: { color: '#e6a23c' } },
  ],
})

let timer: ReturnType<typeof setInterval> | null = null

function statusTagType(status: string) {
  const map: Record<string, string> = { success: 'success', failed: 'danger', pending: 'info', downloading: '', installing: 'warning' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { pending: '待执行', downloading: '下载中', installing: '安装中', success: '成功', failed: '失败', rolled_back: '已回滚' }
  return map[status] || status
}

function formatTime(t: string) {
  return dayjs(t).format('YYYY-MM-DD HH:mm:ss')
}

async function loadData() {
  try {
    const [gwRes, statsRes, taskRes] = await Promise.all([
      gatewayApi.list(),
      upgradeApi.dashboard(),
      upgradeApi.listTasks({ limit: 5 }),
    ])
    const gateways = gwRes.data
    onlineCount.value = gateways.filter((g: any) => g.status === 'online').length
    offlineCount.value = gateways.filter((g: any) => g.status === 'offline').length
    maintenanceCount.value = gateways.filter((g: any) => g.status === 'maintenance').length
    upgradingCount.value = gateways.filter((g: any) => g.status === 'upgrading').length
    upgradeStats.value = statsRes.data
    recentTasks.value = taskRes.data
  } catch (e) {
    console.error(e)
  }
}

function simulateLoadData() {
  const now = dayjs().format('HH:mm:ss')
  const opt = loadLineOption.value
  opt.xAxis.data.push(now)
  opt.series[0].data.push(Math.round(Math.random() * 40 + 20))
  opt.series[1].data.push(Math.round(Math.random() * 30 + 40))
  opt.series[2].data.push(Math.round(Math.random() * 20 + 25))
  if (opt.xAxis.data.length > 20) {
    opt.xAxis.data.shift()
    opt.series.forEach((s: any) => s.data.shift())
  }
}

onMounted(() => {
  loadData()
  timer = setInterval(() => {
    loadData()
    simulateLoadData()
  }, 5000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.dashboard {
  max-width: 1400px;
}

.stat-card {
  border-radius: 8px;
}

.stat-card-body {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.stat-value {
  font-size: 32px;
  font-weight: 700;
}
</style>
