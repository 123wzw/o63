<template>
  <div class="gateways-view">
    <el-card shadow="hover">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span>网关设备管理</span>
          <div>
            <el-input v-model="searchText" placeholder="搜索网关..." style="width:240px;margin-right:12px" clearable @clear="loadData" @keyup.enter="loadData">
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-select v-model="filterStatus" placeholder="状态筛选" clearable style="width:140px;margin-right:12px" @change="loadData">
              <el-option label="在线" value="online" />
              <el-option label="离线" value="offline" />
              <el-option label="维护中" value="maintenance" />
              <el-option label="升级中" value="upgrading" />
            </el-select>
            <el-button type="primary" @click="showAddDialog = true">
              <el-icon><Plus /></el-icon> 新增网关
            </el-button>
          </div>
        </div>
      </template>

      <el-table :data="gateways" v-loading="loading" stripe>
        <el-table-column prop="name" label="名称" width="160" />
        <el-table-column prop="model" label="型号" width="120" />
        <el-table-column prop="serial_number" label="序列号" width="180" show-overflow-tooltip />
        <el-table-column prop="ip_address" label="IP地址" width="140" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small" effect="dark">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="firmware_version" label="固件版本" width="120" />
        <el-table-column prop="location" label="位置" width="140" show-overflow-tooltip />
        <el-table-column prop="last_heartbeat" label="最后心跳" width="180">
          <template #default="{ row }">
            {{ row.last_heartbeat ? formatTime(row.last_heartbeat) : '-' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="200">
          <template #default="{ row }">
            <el-button type="primary" text size="small" @click="editGateway(row)">编辑</el-button>
            <el-popconfirm title="确认删除此网关?" @confirm="handleDelete(row.id)">
              <template #reference>
                <el-button type="danger" text size="small">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="showAddDialog" :title="editingGateway ? '编辑网关' : '新增网关'" width="600px" @close="resetForm">
      <el-form :model="gatewayForm" label-width="100px" :rules="formRules" ref="formRef">
        <el-form-item label="网关ID" prop="id" v-if="!editingGateway">
          <el-input v-model="gatewayForm.id" placeholder="输入网关唯一标识" />
        </el-form-item>
        <el-form-item label="名称" prop="name">
          <el-input v-model="gatewayForm.name" placeholder="网关名称" />
        </el-form-item>
        <el-form-item label="型号" prop="model">
          <el-input v-model="gatewayForm.model" placeholder="如 GW-2000" />
        </el-form-item>
        <el-form-item label="序列号" prop="serial_number">
          <el-input v-model="gatewayForm.serial_number" placeholder="设备序列号" />
        </el-form-item>
        <el-form-item label="IP地址">
          <el-input v-model="gatewayForm.ip_address" placeholder="如 192.168.1.100" />
        </el-form-item>
        <el-form-item label="MAC地址">
          <el-input v-model="gatewayForm.mac_address" placeholder="如 AA:BB:CC:DD:EE:FF" />
        </el-form-item>
        <el-form-item label="固件版本">
          <el-input v-model="gatewayForm.firmware_version" placeholder="如 v1.0.0" />
        </el-form-item>
        <el-form-item label="位置">
          <el-input v-model="gatewayForm.location" placeholder="部署位置" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="gatewayForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAddDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSubmit">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useGatewayStore } from '@/stores/gateway'
import { storeToRefs } from 'pinia'
import type { Gateway } from '@/types'
import type { FormInstance, FormRules } from 'element-plus'
import dayjs from 'dayjs'

const store = useGatewayStore()
const { gateways, loading } = storeToRefs(store)
const searchText = ref('')
const filterStatus = ref('')
const showAddDialog = ref(false)
const editingGateway = ref<Gateway | null>(null)
const formRef = ref<FormInstance>()

const gatewayForm = ref<Partial<Gateway>>({
  id: '',
  name: '',
  model: '',
  serial_number: '',
  ip_address: '',
  mac_address: '',
  firmware_version: '',
  location: '',
  description: '',
})

const formRules: FormRules = {
  id: [{ required: true, message: '请输入网关ID', trigger: 'blur' }],
  name: [{ required: true, message: '请输入名称', trigger: 'blur' }],
  model: [{ required: true, message: '请输入型号', trigger: 'blur' }],
  serial_number: [{ required: true, message: '请输入序列号', trigger: 'blur' }],
}

function statusTagType(status: string) {
  const map: Record<string, string> = { online: 'success', offline: 'danger', maintenance: 'info', upgrading: 'warning' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { online: '在线', offline: '离线', maintenance: '维护中', upgrading: '升级中' }
  return map[status] || status
}

function formatTime(t: string) {
  return dayjs(t).format('YYYY-MM-DD HH:mm:ss')
}

function editGateway(gw: Gateway) {
  editingGateway.value = gw
  gatewayForm.value = { ...gw }
  showAddDialog.value = true
}

function resetForm() {
  editingGateway.value = null
  gatewayForm.value = {
    id: '', name: '', model: '', serial_number: '',
    ip_address: '', mac_address: '', firmware_version: '',
    location: '', description: '',
  }
}

async function handleSubmit() {
  if (!formRef.value) return
  await formRef.value.validate()
  if (editingGateway.value) {
    await store.updateGateway(editingGateway.value.id, gatewayForm.value)
  } else {
    await store.createGateway(gatewayForm.value)
  }
  showAddDialog.value = false
  resetForm()
}

async function handleDelete(id: string) {
  await store.deleteGateway(id)
}

async function loadData() {
  await store.fetchGateways({
    search: searchText.value || undefined,
    status: filterStatus.value || undefined,
  })
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
.gateways-view {
  max-width: 1400px;
}
</style>
