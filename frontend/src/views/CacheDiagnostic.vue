<template>
  <div class="cache-diagnostic-page">
    <el-row :gutter="20" class="overview-row">
      <el-col :span="6">
        <el-card class="stat-card">
          <div class="stat-icon healthy">
            <el-icon><CircleCheck /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ overview.healthy_gateways || 0 }}</div>
            <div class="stat-label">健康网关</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <div class="stat-icon warning">
            <el-icon><Warning /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ overview.warning_gateways || 0 }}</div>
            <div class="stat-label">命中率警告</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <div class="stat-icon critical">
            <el-icon><CircleClose /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ overview.critical_gateways || 0 }}</div>
            <div class="stat-label">严重异常</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <div class="stat-icon info">
            <el-icon><TrendCharts /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ overview.overall_hit_rate || 0 }}%</div>
            <div class="stat-label">整体命中率</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :span="16">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>网关缓存状态</span>
              <el-button type="primary" size="small" :loading="collectingAll" @click="collectAll">
                <el-icon><Refresh /></el-icon>
                全部采集
              </el-button>
            </div>
          </template>

          <el-table :data="overview.gateways || []" v-loading="loading" stripe>
            <el-table-column prop="gateway_name" label="网关名称" width="150" />
            <el-table-column prop="gateway_status" label="在线状态" width="100">
              <template #default="{ row }">
                <el-tag
                  :type="row.gateway_status === 'online' ? 'success' : 'info'"
                  size="small"
                >
                  {{ row.gateway_status === 'online' ? '在线' : '离线' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="缓存状态" width="100">
              <template #default="{ row }">
                <el-tag :type="getStatusTagType(row.status)" size="small">
                  {{ row.status === 'healthy' ? '健康' : row.status === 'warning' ? '警告' : '严重' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="命中率" width="150">
              <template #default="{ row }">
                <el-progress
                  :percentage="row.hit_rate"
                  :color="getHitRateColor(row.hit_rate)"
                  :stroke-width="10"
                />
              </template>
            </el-table-column>
            <el-table-column label="缓存使用" width="180">
              <template #default="{ row }">
                <div class="cache-usage">
                  {{ formatSize(row.cache_used) }} / {{ formatSize(row.cache_size) }}
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="error_count" label="错误数" width="80" align="center">
              <template #default="{ row }">
                <span :class="row.error_count > 0 ? 'text-danger' : ''">
                  {{ row.error_count || 0 }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="sampled_at" label="采样时间" width="180">
              <template #default="{ row }">{{ formatTime(row.sampled_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button size="small" @click="viewDetail(row)">
                  详情
                </el-button>
                <el-button
                  size="small"
                  type="primary"
                  :loading="collectingGateway === row.gateway_id"
                  @click="collectSingle(row.gateway_id)"
                >
                  采集
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card v-if="selectedGateway" class="detail-card">
          <template #header>
            <div class="card-header">
              <span>{{ selectedGateway.gateway_name }} - 缓存详情</span>
              <el-select v-model="detailPeriod" size="small" @change="loadSummary">
                <el-option :label="1" :value="1">最近1小时</el-option>
                <el-option :label="6" :value="6">最近6小时</el-option>
                <el-option :label="24" :value="24">最近24小时</el-option>
              </el-select>
            </div>
          </template>

          <el-row :gutter="10" class="detail-stats">
            <el-col :span="12">
              <div class="mini-stat">
                <div class="mini-stat-value">{{ cacheSummary.avg_hit_rate || 0 }}%</div>
                <div class="mini-stat-label">平均命中率</div>
              </div>
            </el-col>
            <el-col :span="12">
              <div class="mini-stat">
                <el-tag :type="getTrendType(cacheSummary.trend)" size="small">
                  {{ getTrendText(cacheSummary.trend) }}
                </el-tag>
                <div class="mini-stat-label">趋势</div>
              </div>
            </el-col>
          </el-row>

          <div class="chart-container">
            <v-chart :option="chartOption" autoresize style="height: 200px" />
          </div>

          <el-divider />

          <div class="detail-metrics">
            <div class="metric-row">
              <span class="metric-label">总命中数</span>
              <span class="metric-value">{{ cacheSummary.total_hits || 0 }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-label">总未命中</span>
              <span class="metric-value">{{ cacheSummary.total_misses || 0 }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-label">总错误数</span>
              <span class="metric-value text-danger">{{ cacheSummary.total_errors || 0 }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-label">最低命中率</span>
              <span class="metric-value">{{ cacheSummary.min_hit_rate || 0 }}%</span>
            </div>
            <div class="metric-row">
              <span class="metric-label">最高命中率</span>
              <span class="metric-value">{{ cacheSummary.max_hit_rate || 0 }}%</span>
            </div>
          </div>

          <el-divider v-if="latestDiagnostic?.top_error_keys" />

          <div v-if="latestDiagnostic?.top_error_keys" class="error-keys">
            <h4>异常缓存键 Top 5</h4>
            <el-table :data="topErrorKeysList" size="small">
              <el-table-column prop="key" label="缓存键" />
              <el-table-column prop="count" label="错误次数" width="100" align="center" />
            </el-table>
          </div>
        </el-card>

        <el-card v-else class="empty-detail">
          <el-empty description="请选择一个网关查看详情" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  CircleCheck,
  CircleClose,
  Warning,
  TrendCharts,
  Refresh,
} from '@element-plus/icons-vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import {
  TitleComponent,
  TooltipComponent,
  GridComponent,
} from 'echarts/components'
import VChart from 'vue-echarts'
import type { EChartsOption } from 'echarts'
import type { CacheOverview, CacheSummary, CacheDiagnostic } from '@/types'
import { api } from '@/utils/api'

use([CanvasRenderer, LineChart, TitleComponent, TooltipComponent, GridComponent])

const overview = reactive<CacheOverview>({
  total_gateways: 0,
  healthy_gateways: 0,
  warning_gateways: 0,
  critical_gateways: 0,
  avg_hit_rate: 0,
  total_hits: 0,
  total_misses: 0,
  overall_hit_rate: 0,
  gateways: [],
})

const loading = ref(false)
const collectingAll = ref(false)
const collectingGateway = ref<string>('')

const selectedGateway = ref<any>(null)
const detailPeriod = ref(24)
const cacheSummary = reactive<CacheSummary>({
  gateway_id: '',
  gateway_name: '',
  period_hours: 24,
  samples_count: 0,
  avg_hit_rate: 0,
  min_hit_rate: 0,
  max_hit_rate: 0,
  total_hits: 0,
  total_misses: 0,
  total_errors: 0,
  trend: 'stable',
  hit_rate_history: [],
})

const chartOption = computed<EChartsOption>(() => ({
  tooltip: {
    trigger: 'axis',
    formatter: (params: any) => {
      const data = params[0]
      return `${data.axisValue}<br/>命中率: ${data.value}%`
    },
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '3%',
    top: '10%',
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: cacheSummary.hit_rate_history.map((h) =>
      new Date(h.time).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    ),
  },
  yAxis: {
    type: 'value',
    max: 100,
    min: 0,
    axisLabel: {
      formatter: '{value}%',
    },
  },
  series: [
    {
      name: '命中率',
      type: 'line',
      smooth: true,
      data: cacheSummary.hit_rate_history.map((h) => h.hit_rate),
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(103, 194, 58, 0.4)' },
            { offset: 1, color: 'rgba(103, 194, 58, 0.05)' },
          ],
        },
      },
      lineStyle: {
        color: '#67c23a',
        width: 2,
      },
    },
  ],
}))

const latestDiagnostic = computed<CacheDiagnostic | undefined>(() => {
  return cacheSummary.latest
})

const topErrorKeysList = computed(() => {
  if (!latestDiagnostic.value?.top_error_keys) return []
  return Object.entries(latestDiagnostic.value.top_error_keys)
    .map(([key, count]) => ({ key, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 5)
})

onMounted(() => {
  loadOverview()
})

const loadOverview = async () => {
  loading.value = true
  try {
    const res = await api.get<CacheOverview>('/api/cache/overview')
    Object.assign(overview, res.data)
  } finally {
    loading.value = false
  }
}

const viewDetail = (row: any) => {
  selectedGateway.value = row
  loadSummary()
}

const loadSummary = async () => {
  if (!selectedGateway.value) return

  try {
    const res = await api.get<CacheSummary>(
      `/api/cache/diagnostics/summary/${selectedGateway.value.gateway_id}`,
      { params: { hours: detailPeriod.value } }
    )
    Object.assign(cacheSummary, res.data)
  } catch (e) {
    ElMessage.error('加载详情失败')
  }
}

const collectSingle = async (gatewayId: string) => {
  collectingGateway.value = gatewayId
  try {
    await api.post(`/api/cache/diagnostics/collect/${gatewayId}`)
    ElMessage.success('采集命令已发送')
    setTimeout(loadOverview, 3000)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '采集失败')
  } finally {
    collectingGateway.value = ''
  }
}

const collectAll = async () => {
  collectingAll.value = true
  try {
    await api.post('/api/cache/diagnostics/collect-all')
    ElMessage.success('批量采集命令已发送')
    setTimeout(loadOverview, 5000)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '采集失败')
  } finally {
    collectingAll.value = false
  }
}

const getStatusTagType = (status: string) => {
  const map: Record<string, string> = {
    healthy: 'success',
    warning: 'warning',
    critical: 'danger',
  }
  return map[status] || 'info'
}

const getHitRateColor = (rate: number) => {
  if (rate >= 80) return '#67c23a'
  if (rate >= 50) return '#e6a23c'
  return '#f56c6c'
}

const getTrendType = (trend: string) => {
  const map: Record<string, string> = {
    improving: 'success',
    stable: 'info',
    declining: 'warning',
  }
  return map[trend] || 'info'
}

const getTrendText = (trend: string) => {
  const map: Record<string, string> = {
    improving: '上升',
    stable: '稳定',
    declining: '下降',
  }
  return map[trend] || trend
}

const formatSize = (bytes: number) => {
  if (!bytes) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i]
}

const formatTime = (time: string) => {
  return new Date(time).toLocaleString('zh-CN')
}
</script>

<style scoped>
.cache-diagnostic-page {
  padding: 20px;
}

.overview-row {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 10px;
}

.stat-icon {
  width: 60px;
  height: 60px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 28px;
  margin-right: 16px;
}

.stat-icon.healthy {
  background: rgba(103, 194, 58, 0.1);
  color: #67c23a;
}

.stat-icon.warning {
  background: rgba(230, 162, 60, 0.1);
  color: #e6a23c;
}

.stat-icon.critical {
  background: rgba(245, 108, 108, 0.1);
  color: #f56c6c;
}

.stat-icon.info {
  background: rgba(64, 158, 255, 0.1);
  color: #409eff;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.text-danger {
  color: #f56c6c;
  font-weight: bold;
}

.cache-usage {
  font-size: 12px;
  color: #606266;
}

.detail-card {
  min-height: 500px;
}

.empty-detail {
  min-height: 500px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.detail-stats {
  margin-bottom: 20px;
}

.mini-stat {
  text-align: center;
  padding: 12px;
  background: #f5f7fa;
  border-radius: 8px;
}

.mini-stat-value {
  font-size: 20px;
  font-weight: bold;
  color: #303133;
  margin-bottom: 4px;
}

.mini-stat-label {
  font-size: 12px;
  color: #909399;
}

.chart-container {
  margin: 20px 0;
}

.detail-metrics {
  padding: 0 10px;
}

.metric-row {
  display: flex;
  justify-content: space-between;
  padding: 8px 0;
  border-bottom: 1px solid #ebeef5;
}

.metric-label {
  color: #606266;
}

.metric-value {
  font-weight: bold;
  color: #303133;
}

.error-keys h4 {
  margin: 0 0 12px 0;
  color: #303133;
}
</style>
