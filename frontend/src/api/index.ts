import axios from 'axios'
import type {
  Gateway,
  ConfigTemplate,
  ConfigHistory,
  Firmware,
  DiffPatch,
  UpgradeTask,
  GatewayMetric,
  TopologyData,
  UpgradeDashboard,
} from '@/types'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('API Error:', error.response?.data || error.message)
    return Promise.reject(error)
  }
)

export const gatewayApi = {
  list: (params?: { status?: string; model?: string; search?: string; offset?: number; limit?: number }) =>
    api.get<Gateway[]>('/gateways', { params }),
  get: (id: string) => api.get<Gateway>(`/gateways/${id}`),
  create: (data: Partial<Gateway>) => api.post<Gateway>('/gateways', data),
  update: (id: string, data: Partial<Gateway>) => api.put<Gateway>(`/gateways/${id}`, data),
  delete: (id: string) => api.delete(`/gateways/${id}`),
  heartbeat: (id: string) => api.post(`/gateways/${id}/heartbeat`),
  count: (status?: string) => api.get('/gateways/count', { params: { status } }),
}

export const configApi = {
  listTemplates: () => api.get<ConfigTemplate[]>('/config/templates'),
  getTemplate: (id: string) => api.get<ConfigTemplate>(`/config/templates/${id}`),
  createTemplate: (data: Partial<ConfigTemplate>) => api.post<ConfigTemplate>('/config/templates', data),
  updateTemplate: (id: string, data: Partial<ConfigTemplate>) => api.put<ConfigTemplate>(`/config/templates/${id}`, data),
  deleteTemplate: (id: string) => api.delete(`/config/templates/${id}`),
  applyConfig: (gatewayId: string, templateId: string, variables: Record<string, unknown>) =>
    api.post<ConfigHistory>('/config/apply', { gateway_id: gatewayId, template_id: templateId, variables }),
  getHistory: (gatewayId: string, limit?: number) =>
    api.get<ConfigHistory[]>(`/config/history/${gatewayId}`, { params: { limit } }),
  rollback: (historyId: string) => api.post<ConfigHistory>(`/config/rollback/${historyId}`),
}

export const firmwareApi = {
  list: (params?: { model?: string; offset?: number; limit?: number }) =>
    api.get<Firmware[]>('/firmware', { params }),
  get: (id: string) => api.get<Firmware>(`/firmware/${id}`),
  upload: (formData: FormData) =>
    api.post<Firmware>('/firmware/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    }),
  delete: (id: string) => api.delete(`/firmware/${id}`),
  generateDiff: (sourceId: string, targetId: string) =>
    api.post<DiffPatch>('/firmware/diff', { source_firmware_id: sourceId, target_firmware_id: targetId }),
  listPatches: (model?: string) => api.get<DiffPatch[]>('/firmware/diff/patches', { params: { model } }),
  stats: () => api.get('/firmware/stats/summary'),
}

export const upgradeApi = {
  listTasks: (params?: { status?: string; gateway_id?: string; offset?: number; limit?: number }) =>
    api.get<UpgradeTask[]>('/upgrades/tasks', { params }),
  getTask: (id: string) => api.get<UpgradeTask>(`/upgrades/tasks/${id}`),
  createTask: (data: { gateway_id: string; target_firmware_id: string; use_diff?: boolean; scheduled_at?: string }) =>
    api.post<UpgradeTask>('/upgrades/tasks', data),
  cancelTask: (id: string) => api.post(`/upgrades/tasks/${id}/cancel`),
  retryTask: (id: string) => api.post(`/upgrades/tasks/${id}/retry`),
  dashboard: () => api.get<UpgradeDashboard>('/upgrades/stats/dashboard'),
}

export const topologyApi = {
  get: () => api.get<TopologyData>('/topology'),
  getMetrics: (gatewayId: string, hours?: number, limit?: number) =>
    api.get<GatewayMetric[]>(`/topology/metrics/${gatewayId}`, { params: { hours, limit } }),
  ingestMetric: (gatewayId: string, data: Partial<GatewayMetric>) =>
    api.post(`/topology/metrics/${gatewayId}`, data),
}

export const healthApi = {
  check: () => api.get('/health'),
}
