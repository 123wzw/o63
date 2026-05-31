<template>
  <div class="firmware-view">
    <el-row :gutter="20">
      <el-col :span="16">
        <el-card shadow="hover">
          <template #header>
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span>固件版本管理</span>
              <el-upload
                :show-file-list="false"
                :before-upload="handleUpload"
                accept=".bin,.fw,.img"
              >
                <el-button type="primary" size="small">
                  <el-icon><Upload /></el-icon> 上传固件
                </el-button>
              </el-upload>
            </div>
          </template>
          <el-table :data="firmwareList" stripe>
            <el-table-column prop="version" label="版本号" width="120" />
            <el-table-column prop="model" label="适用型号" width="120" />
            <el-table-column prop="file_size" label="文件大小" width="120">
              <template #default="{ row }">
                {{ formatSize(row.file_size) }}
              </template>
            </el-table-column>
            <el-table-column prop="checksum_md5" label="MD5" width="240" show-overflow-tooltip />
            <el-table-column prop="is_latest" label="最新版" width="80">
              <template #default="{ row }">
                <el-tag v-if="row.is_latest" type="success" size="small">是</el-tag>
                <el-tag v-else type="info" size="small">否</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="description" label="描述" show-overflow-tooltip />
            <el-table-column prop="created_at" label="上传时间" width="180">
              <template #default="{ row }">
                {{ formatTime(row.created_at) }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="80" fixed="right">
              <template #default="{ row }">
                <el-popconfirm title="确认删除此固件?" @confirm="handleDelete(row.id)">
                  <template #reference>
                    <el-button type="danger" text size="small">删除</el-button>
                  </template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card shadow="hover" style="margin-bottom:20px">
          <template #header>
            <span>差分包生成</span>
          </template>
          <el-form label-width="100px">
            <el-form-item label="源固件版本">
              <el-select v-model="diffForm.source_firmware_id" placeholder="选择源版本" style="width:100%">
                <el-option v-for="fw in firmwareList" :key="fw.id" :label="`${fw.model} - ${fw.version}`" :value="fw.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="目标固件版本">
              <el-select v-model="diffForm.target_firmware_id" placeholder="选择目标版本" style="width:100%">
                <el-option v-for="fw in firmwareList" :key="fw.id" :label="`${fw.model} - ${fw.version}`" :value="fw.id" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="handleGenerateDiff" :loading="generatingDiff" style="width:100%">
                生成差分包
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>

        <el-card shadow="hover">
          <template #header>
            <span>差分包列表</span>
          </template>
          <el-table :data="patches" stripe size="small">
            <el-table-column prop="source_version" label="源版本" width="80" />
            <el-table-column prop="target_version" label="目标版本" width="80" />
            <el-table-column prop="patch_size" label="包大小" width="80">
              <template #default="{ row }">
                {{ formatSize(row.patch_size) }}
              </template>
            </el-table-column>
            <el-table-column prop="model" label="型号" width="80" />
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="uploadDialogVisible" title="上传固件" width="500px">
      <el-form :model="uploadForm" label-width="100px">
        <el-form-item label="版本号">
          <el-input v-model="uploadForm.version" placeholder="如 v2.0.0" />
        </el-form-item>
        <el-form-item label="适用型号">
          <el-input v-model="uploadForm.model" placeholder="如 GW-2000" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="uploadForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="固件文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            accept=".bin,.fw,.img"
            :on-change="handleFileChange"
          >
            <el-button type="primary" text>选择文件</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitUpload" :loading="uploading">上传</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { firmwareApi } from '@/api'
import type { Firmware, DiffPatch } from '@/types'
import type { UploadFile } from 'element-plus'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'

const firmwareList = ref<Firmware[]>([])
const patches = ref<DiffPatch[]>([])
const uploadDialogVisible = ref(false)
const uploading = ref(false)
const generatingDiff = ref(false)
const uploadRef = ref()
const selectedFile = ref<File | null>(null)

const uploadForm = ref({ version: '', model: '', description: '' })
const diffForm = ref({ source_firmware_id: '', target_firmware_id: '' })

function formatSize(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(2) + ' MB'
}

function formatTime(t: string) {
  return dayjs(t).format('YYYY-MM-DD HH:mm:ss')
}

function handleUpload() {
  uploadDialogVisible.value = true
  return false
}

function handleFileChange(file: UploadFile) {
  selectedFile.value = file.raw || null
}

async function submitUpload() {
  if (!selectedFile.value || !uploadForm.value.version || !uploadForm.value.model) {
    ElMessage.warning('请填写完整信息')
    return
  }
  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', selectedFile.value)
    formData.append('version', uploadForm.value.version)
    formData.append('model', uploadForm.value.model)
    if (uploadForm.value.description) {
      formData.append('description', uploadForm.value.description)
    }
    await firmwareApi.upload(formData)
    ElMessage.success('固件上传成功')
    uploadDialogVisible.value = false
    await loadData()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '上传失败')
  } finally {
    uploading.value = false
  }
}

async function handleGenerateDiff() {
  if (!diffForm.value.source_firmware_id || !diffForm.value.target_firmware_id) {
    ElMessage.warning('请选择源版本和目标版本')
    return
  }
  generatingDiff.value = true
  try {
    await firmwareApi.generateDiff(diffForm.value.source_firmware_id, diffForm.value.target_firmware_id)
    ElMessage.success('差分包生成成功')
    await loadPatches()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '差分包生成失败')
  } finally {
    generatingDiff.value = false
  }
}

async function handleDelete(id: string) {
  await firmwareApi.delete(id)
  ElMessage.success('固件已删除')
  await loadData()
}

async function loadData() {
  const { data } = await firmwareApi.list()
  firmwareList.value = data
}

async function loadPatches() {
  const { data } = await firmwareApi.listPatches()
  patches.value = data
}

onMounted(() => {
  loadData()
  loadPatches()
})
</script>

<style scoped>
.firmware-view {
  max-width: 1400px;
}
</style>
