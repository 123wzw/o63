import dayjs from 'dayjs'

export function formatDateTime(date: string | Date, format = 'YYYY-MM-DD HH:mm:ss'): string {
  return dayjs(date).format(format)
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(2) + ' MB'
  return (bytes / (1024 * 1024 * 1024)).toFixed(2) + ' GB'
}

export function statusColor(status: string): string {
  const map: Record<string, string> = {
    online: '#67c23a',
    offline: '#f56c6c',
    maintenance: '#909399',
    upgrading: '#e6a23c',
    pending: '#909399',
    downloading: '#409eff',
    installing: '#e6a23c',
    success: '#67c23a',
    failed: '#f56c6c',
  }
  return map[status] || '#909399'
}

export function generateId(): string {
  return Math.random().toString(36).substring(2, 15) + Math.random().toString(36).substring(2, 15)
}
