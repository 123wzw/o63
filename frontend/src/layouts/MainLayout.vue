<template>
  <el-container class="main-layout">
    <el-aside :width="isCollapsed ? '64px' : '220px'" class="sidebar">
      <div class="logo">
        <el-icon :size="28"><Monitor /></el-icon>
        <span v-show="!isCollapsed" class="logo-text">网关管理平台</span>
      </div>
      <el-menu
        :default-active="currentRoute"
        :collapse="isCollapsed"
        router
        class="sidebar-menu"
        background-color="#1d1e2c"
        text-color="#a0a3bd"
        active-text-color="#409eff"
      >
        <el-menu-item index="/dashboard">
          <el-icon><Monitor /></el-icon>
          <template #title>总览看板</template>
        </el-menu-item>
        <el-menu-item index="/topology">
          <el-icon><Connection /></el-icon>
          <template #title>拓扑可视化</template>
        </el-menu-item>
        <el-menu-item index="/gateways">
          <el-icon><Cpu /></el-icon>
          <template #title>网关管理</template>
        </el-menu-item>
        <el-menu-item index="/config">
          <el-icon><Setting /></el-icon>
          <template #title>配置管理</template>
        </el-menu-item>
        <el-menu-item index="/firmware">
          <el-icon><Upload /></el-icon>
          <template #title>固件管理</template>
        </el-menu-item>
        <el-menu-item index="/upgrades">
          <el-icon><Promotion /></el-icon>
          <template #title>升级监控</template>
        </el-menu-item>
        <el-menu-item index="/config-history">
          <el-icon><Clock /></el-icon>
          <template #title>配置回滚</template>
        </el-menu-item>
        <el-menu-item index="/canary">
          <el-icon><Guide /></el-icon>
          <template #title>灰度发布</template>
        </el-menu-item>
        <el-menu-item index="/cache-diagnostic">
          <el-icon><DataAnalysis /></el-icon>
          <template #title>缓存诊断</template>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <el-icon class="collapse-btn" @click="isCollapsed = !isCollapsed">
          <Fold v-if="!isCollapsed" />
          <Expand v-else />
        </el-icon>
        <div class="header-right">
          <el-badge :value="3" :max="99" class="notification-badge">
            <el-icon :size="20"><Bell /></el-icon>
          </el-badge>
          <el-dropdown>
            <span class="user-info">
              <el-icon><UserFilled /></el-icon>
              管理员
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item>系统设置</el-dropdown-item>
                <el-dropdown-item divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>
      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  Clock,
  Guide,
  DataAnalysis,
} from '@element-plus/icons-vue'

const route = useRoute()
const isCollapsed = ref(false)
const currentRoute = computed(() => route.path)
</script>

<style scoped>
.main-layout {
  height: 100vh;
}

.sidebar {
  background-color: #1d1e2c;
  transition: width 0.3s;
  overflow: hidden;
}

.logo {
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #fff;
  font-size: 16px;
  font-weight: 600;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.logo-text {
  white-space: nowrap;
  overflow: hidden;
}

.sidebar-menu {
  border-right: none;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border-bottom: 1px solid #e8e8e8;
  padding: 0 20px;
  height: 60px;
}

.collapse-btn {
  cursor: pointer;
  font-size: 20px;
  color: #606266;
}

.collapse-btn:hover {
  color: #409eff;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 20px;
}

.notification-badge {
  cursor: pointer;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  color: #606266;
  font-size: 14px;
}

.main-content {
  background: #f0f2f5;
  padding: 20px;
  overflow-y: auto;
}
</style>
