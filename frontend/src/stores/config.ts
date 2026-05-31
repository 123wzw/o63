import { defineStore } from 'pinia'
import { ref } from 'vue'
import { configApi } from '@/api'
import type { ConfigTemplate, ConfigHistory } from '@/types'

export const useConfigStore = defineStore('config', () => {
  const templates = ref<ConfigTemplate[]>([])
  const histories = ref<ConfigHistory[]>([])
  const loading = ref(false)

  async function fetchTemplates() {
    loading.value = true
    try {
      const { data } = await configApi.listTemplates()
      templates.value = data
    } finally {
      loading.value = false
    }
  }

  async function createTemplate(tmpl: Partial<ConfigTemplate>) {
    const { data } = await configApi.createTemplate(tmpl)
    templates.value.unshift(data)
    return data
  }

  async function updateTemplate(id: string, tmpl: Partial<ConfigTemplate>) {
    const { data } = await configApi.updateTemplate(id, tmpl)
    const idx = templates.value.findIndex((t) => t.id === id)
    if (idx !== -1) templates.value[idx] = data
    return data
  }

  async function deleteTemplate(id: string) {
    await configApi.deleteTemplate(id)
    templates.value = templates.value.filter((t) => t.id !== id)
  }

  async function applyConfig(gatewayId: string, templateId: string, variables: Record<string, unknown>) {
    const { data } = await configApi.applyConfig(gatewayId, templateId, variables)
    return data
  }

  async function fetchHistory(gatewayId: string, limit?: number) {
    const { data } = await configApi.getHistory(gatewayId, limit)
    histories.value = data
    return data
  }

  async function rollback(historyId: string) {
    const { data } = await configApi.rollback(historyId)
    return data
  }

  return {
    templates,
    histories,
    loading,
    fetchTemplates,
    createTemplate,
    updateTemplate,
    deleteTemplate,
    applyConfig,
    fetchHistory,
    rollback,
  }
})
