<template>
  <div class="topology-view">
    <el-card shadow="hover">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div class="header-left">
            <span>网关拓扑可视化</span>
            <el-tag type="info" size="small" style="margin-left: 12px;">
              节点数: {{ displayNodes.length }} / {{ totalNodeCount }}
            </el-tag>
            <el-tag v-if="isSampling" type="warning" size="small" style="margin-left: 8px;">
              已启用采样显示
            </el-tag>
          </div>
          <div class="header-right">
            <el-radio-group v-model="layoutMode" size="small">
              <el-radio-button value="force" :disabled="nodeCount > 200">力导向 (<=200)</el-radio-button>
              <el-radio-button value="grid">网格 (高性能)</el-radio-button>
              <el-radio-button value="circular">环形</el-radio-button>
            </el-radio-group>
            <el-input
              v-model="searchText"
              placeholder="搜索节点..."
              style="width: 180px; margin-left: 12px;"
              size="small"
              clearable
            >
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-button type="primary" size="small" style="margin-left:12px" @click="refreshTopology" :loading="loading">
              <el-icon><Refresh /></el-icon> 刷新
            </el-button>
          </div>
        </div>
      </template>

      <div v-if="nodeCount > 500" class="performance-warning">
        <el-alert
          type="warning"
          :closable="false"
          show-icon
          title="大量节点警告"
          description="当前节点数量较多，已自动启用采样显示模式。可通过搜索筛选特定节点。"
        />
      </div>

      <div ref="chartContainer" class="chart-container">
        <v-chart
          ref="chartRef"
          :option="topologyOption"
          style="height: 600px; width: 100%;"
          :autoresize="true"
          @click="handleNodeClick"
          :loading="loading"
        />
      </div>
    </el-card>

    <el-drawer v-model="drawerVisible" :title="`网关详情 - ${selectedGateway?.name || ''}`" size="450px">
      <template v-if="selectedGateway">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="网关ID">{{ selectedGateway.id }}</el-descriptions-item>
          <el-descriptions-item label="型号">{{ selectedGateway.model }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusTagType(selectedGateway.status)" size="small">{{ statusLabel(selectedGateway.status) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="IP地址">{{ selectedGateway.ip_address || '-' }}</el-descriptions-item>
          <el-descriptions-item label="固件版本">{{ selectedGateway.firmware_version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="位置">{{ selectedGateway.location || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div style="margin-top: 20px;">
          <h4 style="margin-bottom: 10px; font-size: 14px;">监控指标 (最近30分钟)</h4>
          <v-chart :option="metricOption" style="height: 200px" :autoresize="true" />
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, watch, shallowRef } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { GraphChart, LineChart } from 'echarts/charts'
import { TooltipComponent, LegendComponent, GridComponent, TitleComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'
import { topologyApi } from '@/api'
import type { TopologyData, TopologyNode } from '@/types'

use([GraphChart, LineChart, TooltipComponent, LegendComponent, GridComponent, TitleComponent, CanvasRenderer])

const MAX_FORCE_NODES = 200
const MAX_DISPLAY_NODES = 500
const PERFORMANCE_THRESHOLD = 500

const layoutMode = ref('grid')
const searchText = ref('')
const loading = ref(false)
const drawerVisible = ref(false)
const chartRef = ref()
const chartContainer = ref()

const fullTopologyData = shallowRef<TopologyData>({ nodes: [], links: [] })
const selectedGateway = ref<TopologyNode | null>(null)
const selectedMetrics = ref<any[]>([])
const nodeMap = new Map<string, TopologyNode>()

const statusColors: Record<string, string> = {
  online: '#67c23a',
  offline: '#f56c6c',
  maintenance: '#909399',
  upgrading: '#e6a23c',
}

const totalNodeCount = computed(() => fullTopologyData.value.nodes.length + 1)
const nodeCount = computed(() => fullTopologyData.value.nodes.length)

const isSampling = computed(() => nodeCount.value > PERFORMANCE_THRESHOLD)

const filteredNodes = computed(() => {
  if (!searchText.value) return fullTopologyData.value.nodes
  const search = searchText.value.toLowerCase()
  return fullTopologyData.value.nodes.filter((n) =>
    n.name.toLowerCase().includes(search) ||
    n.id.toLowerCase().includes(search) ||
    n.model.toLowerCase().includes(search)
  )
})

const displayNodes = computed(() => {
  let nodes = filteredNodes.value
  if (nodes.length > MAX_DISPLAY_NODES) {
    const sampled: TopologyNode[] = []
    const step = Math.ceil(nodes.length / MAX_DISPLAY_NODES)
    for (let i = 0; i < nodes.length; i += step) {
      sampled.push(nodes[i])
    }
    return sampled
  }
  return nodes
})

const displayLinks = computed(() => {
  const displayIds = new Set(displayNodes.value.map((n) => n.id))
  return fullTopologyData.value.links.filter((l) =>
    displayIds.has(l.target) && displayIds.has(l.source)
  )
})

function calculateGridPositions(nodes: TopologyNode[]) {
  const count = nodes.length
  const cols = Math.ceil(Math.sqrt(count * 1.5))
  const rows = Math.ceil(count / cols)
  const spacingX = 800 / Math.max(cols, 1)
  const spacingY = 500 / Math.max(rows, 1)

  return nodes.map((node, index) => {
    const col = index % cols
    const row = Math.floor(index / cols)
    return {
      ...node,
      x: 50 + col * spacingX + Math.random() * 20 - 10,
      y: 50 + row * spacingY + Math.random() * 20 - 10,
    }
  })
}

function calculateCircularPositions(nodes: TopologyNode[]) {
  const count = nodes.length
  const centerX = 400
  const centerY = 300
  const radius = Math.min(350, Math.max(100, count * 3))

  return nodes.map((node, index) => {
    const angle = (index / count) * Math.PI * 2 - Math.PI / 2
    return {
      ...node,
      x: centerX + Math.cos(angle) * radius,
      y: centerY + Math.sin(angle) * radius,
    }
  })
}

const topologyOption = computed<EChartsOption>(() => {
  const useForceLayout = layoutMode.value === 'force' && nodeCount.value <= MAX_FORCE_NODES

  const chartNodes = [
    {
      id: 'platform',
      name: '管理平台',
      symbolSize: 50,
      x: 400,
      y: 300,
      itemStyle: { color: '#409eff', borderColor: '#fff', borderWidth: 2 },
      label: { show: true, fontSize: 12, fontWeight: 'bold', color: '#303133' },
      category: 0,
      value: null,
    },
  ]

  let positionedNodes: (TopologyNode & { x?: number; y?: number })[] = displayNodes.value

  if (layoutMode.value === 'grid') {
    positionedNodes = calculateGridPositions(displayNodes.value)
  } else if (layoutMode.value === 'circular') {
    positionedNodes = calculateCircularPositions(displayNodes.value)
  }

  const colorMap = statusColors
  positionedNodes.forEach((n, idx) => {
    const isFiltered = searchText.value ? filteredNodes.value.indexOf(n) !== -1 : true
    chartNodes.push({
      id: n.id,
      name: n.name,
      symbolSize: Math.max(20, 35 - Math.floor(idx / 50)),
      x: (n as any).x,
      y: (n as any).y,
      itemStyle: {
        color: colorMap[n.status] || '#909399',
        opacity: isFiltered ? 1 : 0.3,
        borderColor: '#fff',
        borderWidth: 1,
      },
      label: {
        show: displayNodes.value.length < 100,
        fontSize: 9,
        color: '#606266',
      },
      category: 1,
      value: n,
    } as any)
  })

  const links = displayLinks.value.map((l) => ({
    source: l.source,
    target: l.target,
    lineStyle: {
      color: '#dcdfe6',
      width: 0.8,
      curveness: 0,
      opacity: 0.6,
    },
  }))

  const baseOption: EChartsOption = {
    animation: false,
    animationDurationUpdate: 0,
    tooltip: {
      trigger: 'item',
      formatter: (params: any) => {
        if (params.dataType === 'node' && params.data.value) {
          const v = params.data.value as TopologyNode
          return `<div style="padding: 8px;">
            <div style="font-weight: bold; margin-bottom: 4px;">${v.name}</div>
            <div>型号: ${v.model}</div>
            <div>状态: <span style="color: ${colorMap[v.status]}">${v.status}</span></div>
            <div>IP: ${v.ip_address || '-'}</div>
            <div>固件: ${v.firmware_version || '-'}</div>
          </div>`
        }
        return params.name || ''
      },
    },
    legend: {
      data: ['管理平台', '边缘网关'],
      bottom: 5,
      itemHeight: 12,
      textStyle: { fontSize: 12 },
    },
    series: [{
      type: 'graph',
      layout: useForceLayout ? 'force' : 'none',
      data: chartNodes,
      links,
      categories: [
        { name: '管理平台' },
        { name: '边缘网关' },
      ],
      roam: true,
      draggable: displayNodes.value.length < 200,
      label: { position: 'bottom' },
      force: useForceLayout
        ? { repulsion: 150, edgeLength: [80, 150], gravity: 0.05, layoutAnimation: false }
        : undefined,
      emphasis: {
        focus: 'adjacency',
        lineStyle: { width: 2, opacity: 1 },
        itemStyle: { borderWidth: 3 },
      },
      progressive: 200,
      progressiveThreshold: 500,
      large: true,
      largeThreshold: 300,
    }],
  }

  return baseOption
})

const metricOption = computed<EChartsOption>(() => ({
  animation: false,
  tooltip: { trigger: 'axis' },
  legend: { data: ['CPU', '内存'], bottom: 0, itemHeight: 10 },
  grid: { top: 10, right: 10, bottom: 25, left: 40 },
  xAxis: {
    type: 'category',
    data: selectedMetrics.value.map((m: any) => m.timestamp?.slice(11, 19) || ''),
    axisLabel: { fontSize: 10, interval: 'auto' },
  },
  yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%', fontSize: 10 } },
  series: [
    {
      name: 'CPU',
      type: 'line',
      smooth: true,
      symbol: 'none',
      data: selectedMetrics.value.map((m: any) => m.cpu_usage),
      itemStyle: { color: '#409eff' },
      lineStyle: { width: 2 },
    },
    {
      name: '内存',
      type: 'line',
      smooth: true,
      symbol: 'none',
      data: selectedMetrics.value.map((m: any) => m.memory_usage),
      itemStyle: { color: '#67c23a' },
      lineStyle: { width: 2 },
    },
  ],
}))

function statusTagType(status: string) {
  const map: Record<string, string> = { online: 'success', offline: 'danger', maintenance: 'info', upgrading: 'warning' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { online: '在线', offline: '离线', maintenance: '维护中', upgrading: '升级中' }
  return map[status] || status
}

function handleNodeClick(params: any) {
  if (params.dataType === 'node' && params.data?.value) {
    selectedGateway.value = params.data.value
    drawerVisible.value = true
    loadMetrics(params.data.value.id)
  }
}

async function loadMetrics(gatewayId: string) {
  try {
    const { data } = await topologyApi.getMetrics(gatewayId, 1, 60)
    selectedMetrics.value = data.reverse()
  } catch (e) {
    console.error('Failed to load metrics:', e)
  }
}

async function refreshTopology() {
  loading.value = true
  try {
    const { data } = await topologyApi.get()
    fullTopologyData.value = data

    nodeMap.clear()
    data.nodes.forEach((n: TopologyNode) => nodeMap.set(n.id, n))

    if (nodeCount.value > MAX_FORCE_NODES && layoutMode.value === 'force') {
      layoutMode.value = 'grid'
    }
  } catch (e) {
    console.error('Failed to refresh topology:', e)
  } finally {
    loading.value = false
  }
}

watch(searchText, () => {
  if (chartRef.value?.getInstance()) {
    const chart = chartRef.value.getInstance()
    chart.dispatchAction({ type: 'hideTip' })
  }
})

onMounted(() => {
  refreshTopology()
})

onBeforeUnmount(() => {
  if (chartRef.value?.getInstance()) {
    chartRef.value.getInstance().dispose()
  }
  fullTopologyData.value = { nodes: [], links: [] }
  selectedMetrics.value = []
  nodeMap.clear()
})
</script>

<style scoped>
.topology-view {
  max-width: 1400px;
}

.header-left {
  display: flex;
  align-items: center;
}

.header-right {
  display: flex;
  align-items: center;
}

.chart-container {
  position: relative;
  width: 100%;
}

.performance-warning {
  margin-bottom: 12px;
}
</style>
