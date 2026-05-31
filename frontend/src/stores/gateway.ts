import { defineStore } from 'pinia'
import { ref } from 'vue'
import { gatewayApi } from '@/api'
import type { Gateway } from '@/types'

export const useGatewayStore = defineStore('gateway', () => {
  const gateways = ref<Gateway[]>([])
  const loading = ref(false)
  const total = ref(0)

  async function fetchGateways(params?: { status?: string; model?: string; search?: string }) {
    loading.value = true
    try {
      const { data } = await gatewayApi.list(params)
      gateways.value = data
      total.value = data.length
    } finally {
      loading.value = false
    }
  }

  async function createGateway(gw: Partial<Gateway>) {
    const { data } = await gatewayApi.create(gw)
    gateways.value.unshift(data)
    return data
  }

  async function updateGateway(id: string, gw: Partial<Gateway>) {
    const { data } = await gatewayApi.update(id, gw)
    const idx = gateways.value.findIndex((g) => g.id === id)
    if (idx !== -1) gateways.value[idx] = data
    return data
  }

  async function deleteGateway(id: string) {
    await gatewayApi.delete(id)
    gateways.value = gateways.value.filter((g) => g.id !== id)
  }

  return { gateways, loading, total, fetchGateways, createGateway, updateGateway, deleteGateway }
})
