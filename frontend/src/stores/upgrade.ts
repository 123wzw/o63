import { defineStore } from 'pinia'
import { ref } from 'vue'
import { upgradeApi } from '@/api'
import type { UpgradeTask, UpgradeDashboard } from '@/types'

export const useUpgradeStore = defineStore('upgrade', () => {
  const tasks = ref<UpgradeTask[]>([])
  const dashboard = ref<UpgradeDashboard | null>(null)
  const loading = ref(false)

  async function fetchTasks(params?: { status?: string; gateway_id?: string }) {
    loading.value = true
    try {
      const { data } = await upgradeApi.listTasks(params)
      tasks.value = data
    } finally {
      loading.value = false
    }
  }

  async function fetchDashboard() {
    const { data } = await upgradeApi.dashboard()
    dashboard.value = data
    return data
  }

  async function createTask(payload: { gateway_id: string; target_firmware_id: string; use_diff?: boolean }) {
    const { data } = await upgradeApi.createTask(payload)
    tasks.value.unshift(data)
    return data
  }

  async function cancelTask(id: string) {
    await upgradeApi.cancelTask(id)
    const task = tasks.value.find((t) => t.id === id)
    if (task) task.status = 'failed'
  }

  async function retryTask(id: string) {
    await upgradeApi.retryTask(id)
    const task = tasks.value.find((t) => t.id === id)
    if (task) {
      task.status = 'pending'
      task.progress = 0
    }
  }

  function updateTaskProgress(taskId: string, progress: number, status: string) {
    const task = tasks.value.find((t) => t.id === taskId)
    if (task) {
      task.progress = progress
      task.status = status as UpgradeTask['status']
    }
  }

  return { tasks, dashboard, loading, fetchTasks, fetchDashboard, createTask, cancelTask, retryTask, updateTaskProgress }
})
