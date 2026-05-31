import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/Dashboard.vue'),
        meta: { title: '总览看板', icon: 'Monitor' },
      },
      {
        path: 'topology',
        name: 'Topology',
        component: () => import('@/views/Topology.vue'),
        meta: { title: '拓扑可视化', icon: 'Connection' },
      },
      {
        path: 'gateways',
        name: 'Gateways',
        component: () => import('@/views/Gateways.vue'),
        meta: { title: '网关管理', icon: 'Cpu' },
      },
      {
        path: 'config',
        name: 'Config',
        component: () => import('@/views/ConfigManage.vue'),
        meta: { title: '配置管理', icon: 'Setting' },
      },
      {
        path: 'firmware',
        name: 'Firmware',
        component: () => import('@/views/Firmware.vue'),
        meta: { title: '固件管理', icon: 'Upload' },
      },
      {
        path: 'upgrades',
        name: 'Upgrades',
        component: () => import('@/views/UpgradeMonitor.vue'),
        meta: { title: '升级监控', icon: 'Promotion' },
      },
      {
        path: 'config-history',
        name: 'ConfigHistory',
        component: () => import('@/views/ConfigHistory.vue'),
        meta: { title: '配置回滚', icon: 'Clock' },
      },
      {
        path: 'canary',
        name: 'Canary',
        component: () => import('@/views/CanaryRelease.vue'),
        meta: { title: '灰度发布', icon: 'Guide' },
      },
      {
        path: 'cache-diagnostic',
        name: 'CacheDiagnostic',
        component: () => import('@/views/CacheDiagnostic.vue'),
        meta: { title: '缓存诊断', icon: 'DataAnalysis' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
