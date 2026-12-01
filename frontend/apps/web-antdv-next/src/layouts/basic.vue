<script lang="ts" setup>
import type { UserMessage } from '#/api/message';
import type { NotificationItem } from '@vben/layouts';

import { computed, defineAsyncComponent, onMounted, onUnmounted, provide, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationLoginExpiredModal, useVbenModal } from '@vben/common-ui';
import { useWatermark } from '@vben/hooks';
import {
  BasicLayout,
  IFRAME_COMPONENTS_KEY,
  LockScreen,
  Notification,
  UserDropdown,
} from '@vben/layouts';
import { preferences } from '@vben/preferences';
import { useAccessStore, useUserStore } from '@vben/stores';
import { Modal, notification as antdNotification } from 'antdv-next';

import { $t } from '#/locales';
import { getMessageTarget } from '#/utils/route-helpers';
import { useAuthStore, useWebSocketStore } from '#/store';
import LoginForm from '#/views/_core/authentication/login.vue';
import {
  clearAllMessages,
  getMessageList,
  markAllAsRead,
  markAsRead,
} from '#/api/message';

provide(IFRAME_COMPONENTS_KEY, {
  '/singlecell-lab/?embedded=1': defineAsyncComponent(
    () => import('#/views/singlecellLab/index.vue'),
  ),
});

const notifications = ref<NotificationItem[]>([]);
const allMessages = ref<NotificationItem[]>([]);
const allMessagesTotal = ref(0);
const allMessagesPage = ref(1);
const allMessagesLoading = ref(false);

const router = useRouter();
const userStore = useUserStore();
const authStore = useAuthStore();
const accessStore = useAccessStore();
const wsStore = useWebSocketStore();
const { destroyWatermark, updateWatermark } = useWatermark();
const showDot = computed(() =>
  notifications.value.some((item) => !item.isRead),
);

const menus = computed(() => [
  {
    handler: () => {
      router.push({ name: 'Profile' });
    },
    icon: 'lucide:user',
    text: $t('page.auth.profile'),
  },
]);

const avatar = computed(() => {
  return userStore.userInfo?.avatar ?? preferences.app.defaultAvatar;
});

function buildBadgeSvg(bg: string, label: string) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><rect width="64" height="64" rx="32" fill="${bg}"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="#ffffff" font-family="sans-serif" font-size="28" font-weight="600">${label}</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

// 获取消息类型对应的本地 SVG 图标（避免依赖外部头像服务）
function getMsgTypeAvatar(msgType?: string) {
  if (msgType === 'task_completed') {
    return buildBadgeSvg('#15803d', '✓');
  } else if (msgType === 'task_failed') {
    return buildBadgeSvg('#dc2626', '✕');
  }
  return buildBadgeSvg('#ea580c', 'i');
}

// 格式化日期
function formatDate(dateStr: string) {
  const date = new Date(dateStr);
  const now = new Date();
  const diff = now.getTime() - date.getTime();
  const minutes = Math.floor(diff / (1000 * 60));
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const days = Math.floor(diff / (1000 * 60 * 60 * 24));

  if (minutes < 1) return '刚刚';
  if (minutes < 60) return `${minutes}分钟前`;
  if (hours < 24) return `${hours}小时前`;
  if (days < 7) return `${days}天前`;
  return date.toLocaleDateString();
}

// 转换消息格式
function transformMessage(msg: UserMessage): NotificationItem {
  return {
    id: msg.id,
    avatar: getMsgTypeAvatar(msg.msg_type),
    date: formatDate(msg.created_time),
    isRead: msg.is_read,
    message: msg.content,
    title: msg.title,
    relatedId: msg.related_id,
    relatedType: msg.related_type,
    msgType: msg.msg_type,
  };
}

// 加载消息列表（顶部通知栏）
async function loadMessages() {
  try {
    const res = await getMessageList({ page: 1, size: 20 });
    notifications.value = res.items.map(transformMessage);
  } catch {
    // 加载失败时保持空列表
  }
}

// 加载全部消息（弹框用）
async function loadAllMessages(page = 1) {
  allMessagesLoading.value = true;
  try {
    const res = await getMessageList({ page, size: 50 });
    if (page === 1) {
      allMessages.value = res.items.map(transformMessage);
    } else {
      allMessages.value.push(...res.items.map(transformMessage));
    }
    allMessagesTotal.value = res.total;
    allMessagesPage.value = page;
  } catch {
    // 加载失败
  } finally {
    allMessagesLoading.value = false;
  }
}

// 消息弹框
const [MessageModal, messageModalApi] = useVbenModal({
  onOpenChange(isOpen) {
    if (isOpen) {
      loadAllMessages(1);
    }
  },
  onConfirm() {
    messageModalApi.close();
  },
});

async function handleLogout() {
  await authStore.logout(false);
}

async function handleNoticeClear() {
  try {
    await clearAllMessages();
    notifications.value = [];
    allMessages.value = [];
  } catch {
    // 清空失败
  }
}

function remove(id: number | string) {
  notifications.value = notifications.value.filter((item) => item.id !== id);
  if (typeof id === 'number' || /^\d+$/.test(String(id))) {
    void markAsRead(Number(id)).catch(() => {});
  }
}

async function handleMakeAll() {
  try {
    await markAllAsRead();
    notifications.value.forEach((item) => (item.isRead = true));
    allMessages.value.forEach((item) => (item.isRead = true));
  } catch {
    // 标记失败
  }
}

// 点击消息处理
async function handleNoticeRead(item: NotificationItem) {
  // 标记已读
  if (item.id && !item.isRead) {
    try {
      await markAsRead(Number(item.id));
      item.isRead = true;
      // 同步更新顶部通知栏
      const notify = notifications.value.find((n) => n.id === item.id);
      if (notify) notify.isRead = true;
    } catch {
      // 标记失败
    }
  }
  const target = getMessageTarget(item);
  if (target && router.hasRoute(target.name)) {
    messageModalApi.close();
    await router.push(target);
    return;
  }
  Modal.info({ title: item.title, content: item.message });
}

// 查看全部消息
function handleViewAll() {
  messageModalApi.open();
}

let stopTaskNoticeListener: (() => void) | undefined;

function handleTaskNotification(payload: any) {
  const text = String(payload?.msg || '您有一条新的任务进度通知');
  const isFailed = payload?.status === 'failed' || payload?.status === 'error';
  antdNotification[isFailed ? 'error' : 'info']({
    title: isFailed ? '任务执行异常' : '任务状态更新',
    description: text,
    duration: 4,
  });
  void loadMessages();
}

const stopSocketWatch = watch(
  () => wsStore.socket,
  (sock) => {
    stopTaskNoticeListener?.();
    stopTaskNoticeListener = undefined;
    if (sock) {
      stopTaskNoticeListener = wsStore.on('task_notification', handleTaskNotification);
    }
  },
  { immediate: true },
);

// 页面加载时获取消息
onMounted(() => {
  loadMessages();
  if (accessStore.accessToken && !wsStore.isConnected) {
    wsStore.connect();
  }
});

onUnmounted(() => {
  stopSocketWatch();
  stopTaskNoticeListener?.();
});

watch(
  () => ({
    enable: preferences.app.watermark,
    content: preferences.app.watermarkContent,
  }),
  async ({ enable, content }) => {
    if (enable) {
      await updateWatermark({
        content:
          content ||
          `${userStore.userInfo?.username} - ${userStore.userInfo?.realName}`,
      });
    } else {
      destroyWatermark();
    }
  },
  {
    immediate: true,
  },
);
</script>

<template>
  <BasicLayout @clear-preferences-and-logout="handleLogout">
    <template #logo-text>
      <span class="cwmda-header-brand-divider" aria-hidden="true"></span>
      <span class="cwmda-header-brand-subtitle">多组学工作台</span>
    </template>
    <template #user-dropdown>
      <UserDropdown
        :avatar
        :menus
        :text="userStore.userInfo?.realName || userStore.userInfo?.nickname || userStore.userInfo?.username"
        :description="userStore.userInfo?.email || userStore.userInfo?.username || ''"
        @logout="handleLogout"
      />
    </template>
    <template #notification>
      <Notification
        :dot="showDot"
        :notifications="notifications"
        @clear="handleNoticeClear"
        @remove="(item) => item.id && remove(item.id)"
        @make-all="handleMakeAll"
        @read="handleNoticeRead"
        @view-all="handleViewAll"
      />
    </template>
    <template #extra>
      <AuthenticationLoginExpiredModal
        v-model:open="accessStore.loginExpired"
        :avatar
      >
        <LoginForm />
      </AuthenticationLoginExpiredModal>
    </template>
    <template #lock-screen>
      <LockScreen :avatar @to-login="handleLogout" />
    </template>
  </BasicLayout>

  <!-- 全部消息弹框 -->
  <MessageModal title="全部消息" :fullscreen-button="false" class="w-[600px]">
    <div class="max-h-[500px] overflow-y-auto">
      <div v-if="allMessages.length === 0 && !allMessagesLoading" class="py-10 text-center text-gray-400">
        暂无消息
      </div>
      <ul v-else class="divide-y divide-gray-100">
        <li
          v-for="item in allMessages"
          :key="item.id"
          class="flex cursor-pointer items-start gap-3 px-4 py-3 transition hover:bg-[#fafaf7]"
          :class="{ 'bg-[#fff1e8]/70': !item.isRead }"
          @click="handleNoticeRead(item)"
        >
          <img :src="item.avatar" class="h-9 w-9 rounded-[2px]" />
          <div class="flex-1">
            <div class="flex items-center gap-2">
              <span class="font-medium" :class="{ 'text-primary': !item.isRead }">{{ item.title }}</span>
              <span 
                v-if="!item.isRead" 
                class="rounded-[2px] bg-[#ea580c] px-1.5 py-0.5 text-xs font-semibold text-white"
              >未读</span>
              <span 
                v-else 
                class="rounded-[2px] border border-[#c8c8c2] bg-[#f7f7f5] px-1.5 py-0.5 text-xs text-[#7a7a76]"
              >已读</span>
            </div>
            <p class="mt-1 text-sm text-gray-500 line-clamp-2">{{ item.message }}</p>
            <p class="mt-1 text-xs text-gray-400">{{ item.date }}</p>
          </div>
        </li>
      </ul>
      <div v-if="allMessagesLoading" class="py-4 text-center text-gray-400">
        加载中...
      </div>
      <div v-if="allMessages.length > 0 && allMessages.length < allMessagesTotal" class="py-3 text-center">
        <button 
          class="text-primary text-sm hover:underline" 
          :disabled="allMessagesLoading"
          @click="loadAllMessages(allMessagesPage + 1)"
        >
          加载更多
        </button>
      </div>
    </div>
  </MessageModal>
</template>
