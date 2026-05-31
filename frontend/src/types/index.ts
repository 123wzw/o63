export interface Gateway {
  id: string
  name: string
  model: string
  serial_number: string
  ip_address: string | null
  mac_address: string | null
  firmware_version: string | null
  status: 'online' | 'offline' | 'maintenance' | 'upgrading'
  location: string | null
  description: string | null
  last_heartbeat: string | null
  created_at: string
  updated_at: string
}

export interface ConfigTemplate {
  id: string
  name: string
  description: string | null
  template_content: string
  variables_schema: string | null
  model_compatibility: string | null
  version: number
  created_at: string
  updated_at: string
}

export interface ConfigHistory {
  id: string
  gateway_id: string
  template_id: string | null
  config_content: string
  variables_used: string | null
  applied_by: string | null
  applied_at: string
  rollback_content: string | null
}

export interface Firmware {
  id: string
  version: string
  model: string
  file_size: number
  checksum_md5: string
  checksum_sha256: string
  description: string | null
  is_latest: boolean
  created_at: string
}

export interface DiffPatch {
  id: string
  source_version: string
  target_version: string
  model: string
  patch_file_path: string
  patch_size: number
  checksum_md5: string
  created_at: string
}

export interface UpgradeTask {
  id: string
  gateway_id: string
  target_firmware_id: string
  diff_patch_id: string | null
  status: 'pending' | 'downloading' | 'installing' | 'success' | 'failed' | 'rolled_back'
  progress: number
  error_message: string | null
  scheduled_at: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
}

export interface GatewayMetric {
  gateway_id: string
  cpu_usage: number | null
  memory_usage: number | null
  disk_usage: number | null
  network_rx_bytes: number | null
  network_tx_bytes: number | null
  temperature: number | null
  timestamp: string
}

export interface TopologyNode {
  id: string
  name: string
  model: string
  status: string
  ip_address: string | null
  firmware_version: string | null
  location: string | null
}

export interface TopologyLink {
  source: string
  target: string
  link_type: string
}

export interface TopologyData {
  nodes: TopologyNode[]
  links: TopologyLink[]
}

export interface UpgradeDashboard {
  total: number
  pending: number
  downloading: number
  installing: number
  success: number
  failed: number
  success_rate: number
}

export interface ConfigDiff {
  history_id: string
  gateway_id: string
  old_content: string
  new_content: string
  diff_html?: string
}

export interface UpgradeBatch {
  id: string
  name: string
  description?: string
  target_firmware_id: string
  target_firmware_version?: string
  filter_location?: string
  filter_model?: string
  filter_status?: string
  batch_size: number
  success_threshold: number
  current_batch: number
  status: 'created' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
  created_by?: string
  total_gateways: number
  success_count: number
  failed_count: number
  success_rate: number
  started_at?: string
  completed_at?: string
  created_at: string
}

export interface UpgradeBatchCreate {
  name: string
  description?: string
  target_firmware_id: string
  filter_location?: string
  filter_model?: string
  filter_status?: string
  batch_size: number
  success_threshold: number
}

export interface CacheDiagnostic {
  id: string
  gateway_id: string
  cache_size: number
  cache_used: number
  hit_count: number
  miss_count: number
  eviction_count: number
  error_count: number
  hit_rate: number
  top_error_keys?: Record<string, number>
  sampled_at: string
}

export interface CacheSummary {
  gateway_id: string
  gateway_name: string
  period_hours: number
  samples_count: number
  avg_hit_rate: number
  min_hit_rate: number
  max_hit_rate: number
  total_hits: number
  total_misses: number
  total_errors: number
  trend: 'improving' | 'stable' | 'declining'
  hit_rate_history: Array<{ time: string; hit_rate: number }>
  latest?: CacheDiagnostic
}

export interface CacheOverview {
  total_gateways: number
  healthy_gateways: number
  warning_gateways: number
  critical_gateways: number
  avg_hit_rate: number
  total_hits: number
  total_misses: number
  overall_hit_rate: number
  gateways: Array<{
    gateway_id: string
    gateway_name: string
    gateway_status: string
    hit_rate: number
    cache_size: number
    cache_used: number
    error_count: number
    sampled_at: string
    status: 'healthy' | 'warning' | 'critical'
  }>
}
