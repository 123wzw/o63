<template>
  <div class="config-history-page">
    <el-card class="gateway-selector">
      <template #header>
        <div class="card-header">
          <span>选择网关</span>
          <el-select
            v-model="selectedGatewayId"
            placeholder="请选择网关"
            filterable
            style="width: 300px"
            @change="loadHistory"
          >
            <el-option
              v-for="gw in gateways"
              :key="gw.id"
              :label="`${gw.name} (${gw.model})`"
              :value="gw.id"
            />
          </el-select>
        </div>
      </template>
    </el-card>

    <el-row :gutter="20" v-if="selectedGatewayId">
      <el-col :span="8">
        <el-card class="history-list">
          <template #header>
            <div class="card-header">
              <span>配置历史版本</span>
              <el-tag type="info">共 {{ historyList.length }} 条</el-tag>
            </div>
          </template>
          <el-timeline>
            <el-timeline-item
              v-for="(item, index) in historyList"
              :key="item.id"
              :timestamp="formatTime(item.applied_at)"
              :type="index === 0 ? 'success' : 'primary'"
            >
              <div
                class="history-item"
                :class="{ active: selectedHistory?.id === item.id }"
                @click="selectHistory(item, index)"
              >
                <div class="history-header">
                  <span class="version-tag">v{{ historyList.length - index }}</span>
                  <span class="applied-by">{{ item.applied_by || '系统' }}</span>
                </div>
                <div class="history-changes" v-if="item.changes_count !== undefined">
                  <el-tag size="small" :type="item.changes_count > 0 ? 'warning' : 'info'">
                    {{ item.changes_count }} 处变更
                  </el-tag>
                </div>
                <div class="history-actions">
                  <el-button
                    v-if="index > 0"
                    type="danger"
                    size="small"
                    @click.stop="rollbackTo(item)"
                  >
                    回滚到此版本
                  </el-button>
                  <el-button
                    size="small"
                    @click.stop="compareWithPrevious(item, index)"
                  >
                    对比差异
                  </el-button>
                </div>
              </div>
            </el-timeline-item>
          </el-timeline>
        </el-card>
      </el-col>

      <el-col :span="16">
        <el-card class="diff-viewer" v-if="diffData">
          <template #header>
            <div class="card-header">
              <span>配置差异对比</span>
              <el-radio-group v-model="diffMode" size="small">
                <el-radio-button value="html">HTML 视图</el-radio-button>
                <el-radio-button value="text">文本视图</el-radio-button>
              </el-radio-group>
            </div>
          </template>

          <div v-if="diffMode === 'html'" class="diff-html" v-html="diffData.diff_html" />
          <div v-else class="diff-text">
            <el-row :gutter="10">
              <el-col :span="12">
                <div class="diff-label">旧版本 (回滚后)</div>
                <pre class="diff-content">{{ diffData.old_content }}</pre>
              </el-col>
              <el-col :span="12">
                <div class="diff-label">当前版本</div>
                <pre class="diff-content">{{ diffData.new_content }}</pre>
              </el-col>
            </el-row>
          </div>
        </el-card>

        <el-card v-else class="empty-state">
          <el-empty description="请选择一个历史版本查看详情或对比差异" />
        </el-card>
      </el-col>
    </el-row>

    <el-dialog
      v-model="rollbackDialogVisible"
      title="确认回滚配置"
      width="500px"
      :close-on-click-modal="false"
    >
      <el-alert
        title="此操作将覆盖当前配置"
        type="warning"
        :closable="false"
        show-icon
      />
      <div class="rollback-info">
        <p><strong>目标版本：</strong> v{{ targetRollbackVersion }}</p>
        <p><strong>应用时间：</strong> {{ formatTime(targetRollbackItem?.applied_at) }}</p>
        <p><strong>操作人：</strong> {{ targetRollbackItem?.applied_by || '系统' }}</p>
      </div>
      <template #footer>
        <el-button @click="rollbackDialogVisible = false">取消</el-button>
        <el-button type="danger" :loading="rollingBack" @click="confirmRollback">
          确认回滚
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import type { Gateway, ConfigHistory, ConfigDiff } from '@/types'
import { api } from '@/utils/api'

const gateways = ref<Gateway[]>([])
const selectedGatewayId = ref<string>('')
const historyList = ref<(ConfigHistory & { changes_count?: number })[]>([])
const selectedHistory = ref<ConfigHistory | null>(null)
const diffData = ref<ConfigDiff | null>(null)
const diffMode = ref<'html' | 'text'>('html')

const rollbackDialogVisible = ref(false)
const targetRollbackItem = ref<ConfigHistory | null>(null)
const targetRollbackVersion = ref(0)
const rollingBack = ref(false)

onMounted(async () => {
  const res = await api.get<Gateway[]>('/api/gateways')
  gateways.value = res.data
  if (res.data.length > 0) {
    selectedGatewayId.value = res.data[0].id
    await loadHistory()
  }
})

const loadHistory = async () => {
  if (!selectedGatewayId.value) return

  const res = await api.get(`/api/advanced/config/history/${selectedGatewayId.value}/diff`, {
    params: { limit: 20 },
  })

  const histories = res.data.histories || []
  const diffs = res.data.diffs || []

  historyList.value = histories.map((h: any, i: number) => ({
    ...h,
    changes_count: diffs[i]?.changes_count || 0,
  }))

  diffData.value = null
  selectedHistory.value = null
}

const selectHistory = (item: ConfigHistory, index: number) => {
  selectedHistory.value = item
}

const compareWithPrevious = async (item: ConfigHistory, index: number) => {
  if (index >= historyList.value.length - 1) {
    ElMessage.info('已是最早版本，无对比对象')
    return
  }

  const prevItem = historyList.value[index + 1]
  const res = await api.get<ConfigDiff>(`/api/advanced/config/diff/${item.id}`, {
    params: { compare_with: prevItem.id },
  })
  diffData.value = res.data
}

const rollbackTo = (item: ConfigHistory) => {
  targetRollbackItem.value = item
  targetRollbackVersion.value = historyList.value.findIndex(h => h.id === item.id) + 1
  rollbackDialogVisible.value = true
}

const confirmRollback = async () => {
  if (!targetRollbackItem.value) return

  rollingBack.value = true
  try {
    await api.post(`/api/config/rollback/${targetRollbackItem.value.id}`)
    ElMessage.success('配置回滚成功')
    rollbackDialogVisible.value = false
    await loadHistory()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail?.message || '回滚失败')
  } finally {
    rollingBack.value = false
  }
}

const formatTime = (time: string) => {
  return new Date(time).toLocaleString('zh-CN')
}
</script>

<style scoped>
.config-history-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.gateway-selector {
  margin-bottom: 20px;
}

.history-list {
  max-height: calc(100vh - 250px);
  overflow-y: auto;
}

.history-item {
  padding: 12px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.history-item:hover {
  background: #f5f7fa;
}

.history-item.active {
  background: #ecf5ff;
  border: 1px solid #409eff;
}

.history-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.version-tag {
  font-weight: bold;
  color: #409eff;
}

.applied-by {
  color: #909399;
  font-size: 12px;
}

.history-changes {
  margin-bottom: 8px;
}

.history-actions {
  display: flex;
  gap: 8px;
  opacity: 0;
  transition: opacity 0.2s;
}

.history-item:hover .history-actions {
  opacity: 1;
}

.diff-viewer {
  min-height: 400px;
}

.diff-html {
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 12px;
}

.diff-html :deep(table) {
  width: 100%;
  border-collapse: collapse;
}

.diff-html :deep(td) {
  padding: 2px 8px;
  border: 1px solid #ebeef5;
  font-family: 'Consolas', 'Monaco', monospace;
}

.diff-html :deep(.diff_add) {
  background: #e6ffed;
}

.diff-html :deep(.diff_sub) {
  background: #ffeef0;
}

.diff-text {
  margin-top: 20px;
}

.diff-label {
  font-weight: bold;
  margin-bottom: 8px;
  color: #606266;
}

.diff-content {
  background: #f5f7fa;
  padding: 12px;
  border-radius: 4px;
  max-height: 400px;
  overflow-y: auto;
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
}

.empty-state {
  min-height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.rollback-info {
  margin: 20px 0;
  padding: 16px;
  background: #f5f7fa;
  border-radius: 4px;
}

.rollback-info p {
  margin: 8px 0;
}
</style>
