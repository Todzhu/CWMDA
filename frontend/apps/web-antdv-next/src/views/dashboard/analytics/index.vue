<script lang="ts" setup>
import type { AnalysisTool, TaskStatusResponse } from '#/api/analysis-tools';
import type { StorageUsage } from '#/api/my-data';
import type { PlatformStatusSummary } from '#/api/platform';
import type { QuickNavItem } from './components/ResourcePanel.vue';
import type { WorkbenchStatItem } from './components/WorkbenchHero.vue';

import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';

import { preferences } from '@vben/preferences';
import { useUserStore } from '@vben/stores';

import { getAnalysisToolList, getTaskSummary } from '#/api/analysis-tools';
import { getStorageUsage } from '#/api/my-data';
import { getPlatformStatusSummary } from '#/api/platform';
import { getAnalysisToolsPath, getTaskCenterPath } from '#/utils/route-helpers';

import QuickToolsGrid from './components/QuickToolsGrid.vue';
import RecentTasksCard from './components/RecentTasksCard.vue';
import ResourcePanel from './components/ResourcePanel.vue';
import WorkbenchHero from './components/WorkbenchHero.vue';

const userStore = useUserStore();
const router = useRouter();

const recentTasks = ref<TaskStatusResponse[]>([]);
const recommendedTools = ref<AnalysisTool[]>([]);
const platformStatus = ref<null | PlatformStatusSummary>(null);
const storageUsage = ref<null | StorageUsage>(null);
const taskStats = ref({
  completed: 0,
  failed: 0,
  pending: 0,
  running: 0,
  total: 0,
});

const loadingTasks = ref(false);
const loadingTools = ref(false);
const loadingPlatform = ref(false);
const loadingStorage = ref(false);

const displayName = computed(
  () =>
    userStore.userInfo?.realName ||
    userStore.userInfo?.nickname ||
    userStore.userInfo?.username ||
    '用户',
);

const avatarSrc = computed(
  () => userStore.userInfo?.avatar || preferences.app.defaultAvatar,
);

const taskCenterPath = computed(() => getTaskCenterPath(router));
const analysisToolsPath = computed(() => getAnalysisToolsPath(router));

const quickNavItems = computed<QuickNavItem[]>(() => [
  { color: '#121212', icon: 'lucide:wrench', path: analysisToolsPath.value, title: '分析工具' },
  { color: '#121212', icon: 'lucide:cloud-upload', path: '/my-data', title: '我的数据' },
  { color: '#ea580c', icon: 'lucide:list-todo', path: taskCenterPath.value, title: '任务中心' },
  { color: '#121212', icon: 'lucide:file-plus-2', path: '/mock-report/create', title: '创建报告' },
  { color: '#121212', icon: 'lucide:file-clock', path: '/mock-report', title: '报告列表' },
  { color: '#121212', icon: 'lucide:user', path: '/profile', title: '个人中心' },
]);

const statItems = computed<WorkbenchStatItem[]>(() => [
  { color: '#121212', icon: 'lucide:database', title: '总任务', value: taskStats.value.total },
  { color: '#ea580c', icon: 'lucide:loader-circle', statusFilter: 'running', title: '运行中', value: taskStats.value.running },
  { color: '#15803d', icon: 'lucide:check-circle-2', statusFilter: 'completed', title: '已完成', value: taskStats.value.completed },
  { color: '#dc2626', icon: 'lucide:alert-triangle', statusFilter: 'failed', title: '失败', value: taskStats.value.failed },
]);

function navigateTo(path: string) {
  router.push(path).catch((error) => {
    console.error('Navigation failed:', error);
  });
}

function openTasks(status?: string) {
  router
    .push({
      path: taskCenterPath.value,
      query: status ? { status } : undefined,
    })
    .catch((error) => {
      console.error('Navigation failed:', error);
    });
}

function goToTool(tool: AnalysisTool) {
  navigateTo(`/analysis/tool/${tool.id}`);
}

function goToTask(task: TaskStatusResponse) {
  if (task.status === 'completed') {
    router
      .push({
        path: `/analysis/tool/${task.tool_id}`,
        query: { task_id: String(task.id) },
      })
      .catch((error) => {
        console.error('Navigation failed:', error);
      });
    return;
  }
  navigateTo(`/analysis/tasks/${task.id}`);
}

async function loadTasks() {
  loadingTasks.value = true;
  try {
    const summary = await getTaskSummary(5);
    recentTasks.value = summary.recent_tasks || [];
    taskStats.value = {
      completed: summary.completed || 0,
      failed: summary.failed || 0,
      pending: summary.pending || 0,
      running: summary.running || 0,
      total: summary.total || 0,
    };
  } catch (error) {
    console.error('Failed to load tasks:', error);
  } finally {
    loadingTasks.value = false;
  }
}

async function loadTools() {
  loadingTools.value = true;
  try {
    const res = await getAnalysisToolList({ page: 1, size: 6 });
    recommendedTools.value = res.items || [];
  } catch (error) {
    console.error('Failed to load tools:', error);
  } finally {
    loadingTools.value = false;
  }
}

async function loadPlatformStatus() {
  loadingPlatform.value = true;
  try {
    platformStatus.value = await getPlatformStatusSummary();
  } catch (error) {
    console.error('Failed to load platform status:', error);
  } finally {
    loadingPlatform.value = false;
  }
}

async function loadStorageUsage() {
  loadingStorage.value = true;
  try {
    storageUsage.value = await getStorageUsage();
  } catch (error) {
    console.error('Failed to load storage usage:', error);
  } finally {
    loadingStorage.value = false;
  }
}

onMounted(() => {
  void loadTasks();
  void loadTools();
  void loadPlatformStatus();
  void loadStorageUsage();
});
</script>

<template>
  <div class="dashboard-page">
    <WorkbenchHero
      :avatar-src="avatarSrc"
      :completed-count="taskStats.completed"
      :display-name="displayName"
      :failed-count="taskStats.failed"
      :last-login-time="userStore.userInfo?.last_login_time"
      :running-count="taskStats.running"
      :stat-items="statItems"
      :total-count="taskStats.total"
      @navigate="navigateTo"
      @open-tasks="openTasks"
      @open-tools="navigateTo(analysisToolsPath)"
    />

    <div class="dashboard-layout">
      <main class="main-column">
        <RecentTasksCard
          :loading="loadingTasks"
          :tasks="recentTasks"
          @select-task="goToTask"
          @view-all="navigateTo(taskCenterPath)"
        />
        <QuickToolsGrid
          :loading="loadingTools"
          :tools="recommendedTools"
          @open-catalog="navigateTo(analysisToolsPath)"
          @select-tool="goToTool"
        />
      </main>

      <ResourcePanel
        :loading-platform="loadingPlatform"
        :loading-storage="loadingStorage"
        :platform-status="platformStatus"
        :quick-nav-items="quickNavItems"
        :storage-usage="storageUsage"
        @navigate="navigateTo"
      />
    </div>
  </div>
</template>

<style scoped>
.dashboard-page {
  min-height: 100%;
  padding: 20px;
  background: var(--workbench-bg-layout);
}

.dashboard-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 400px;
  gap: 16px;
  margin-top: 16px;
}

.main-column {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

@media (max-width: 1180px) {
  .dashboard-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .dashboard-page {
    padding: 12px;
  }
}
</style>
