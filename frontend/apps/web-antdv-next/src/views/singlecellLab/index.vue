<script lang="ts" setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';

import { Page } from '@vben/common-ui';
import { useAccessStore } from '@vben/stores';

import { Button, Spin } from 'antdv-next';

import { connectSinglecellLab } from '#/api/singlecell-lab';

defineOptions({ name: 'SinglecellLab' });
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true });

const accessStore = useAccessStore();
const frame = ref<HTMLIFrameElement>();
const ready = ref(false);
const userId = ref<number>();
const connecting = ref(false);
const error = ref('');
let connection: Promise<void> | undefined;
let disposed = false;

function connect() {
  if (connection) return connection;
  if (!accessStore.accessToken) return Promise.resolve();

  connecting.value = true;
  error.value = '';
  const token = accessStore.accessToken;
  connection = connectSinglecellLab()
    .then((session) => {
      if (disposed || !accessStore.accessToken) return;
      // Refresh the shared cookie without remounting the user's open design form.
      userId.value = session.user_id;
      ready.value = true;
      frame.value?.contentWindow?.postMessage(
        { type: 'singlecell-lab:session-ready' },
        window.location.origin,
      );
    })
    .catch((err: any) => {
      if (disposed) return;
      error.value =
        err?.response?.status === 403
          ? '当前仅管理员可使用单细胞实验室功能。'
          : '单细胞实验室连接失败，请重新连接。';
    })
    .finally(() => {
      connecting.value = false;
      connection = undefined;
      if (!disposed && accessStore.accessToken && token !== accessStore.accessToken) {
        void connect();
      }
    });
  return connection;
}

function onMessage(event: MessageEvent) {
  if (
    event.origin === window.location.origin &&
    event.source === frame.value?.contentWindow &&
    event.data?.type === 'singlecell-lab:session-expired'
  ) {
    void connect();
  }
}

watch(
  () => accessStore.accessToken,
  (token) => {
    if (token) void connect();
    else {
      ready.value = false;
      userId.value = undefined;
    }
  },
  { immediate: true },
);
onMounted(() => window.addEventListener('message', onMessage));
watch(() => props.active, (active) => { if (active) void connect(); });
onBeforeUnmount(() => {
  disposed = true;
  window.removeEventListener('message', onMessage);
});
</script>

<template>
  <Page auto-content-height content-class="singlecell-lab-content">
    <section class="singlecell-lab-page" aria-label="单细胞实验室">
      <div v-if="error" class="connection-notice" role="alert">
        <span>{{ error }}</span>
        <Button :loading="connecting" @click="connect">重新连接</Button>
      </div>
      <iframe
        v-if="ready"
        :key="userId"
        ref="frame"
        class="lab-frame"
        src="/singlecell-lab/?embedded=1"
        title="单细胞实验室工作台"
      ></iframe>
      <div v-else-if="!error" class="connection-placeholder" role="status">
        <Spin v-if="connecting" />
        <span>{{ connecting ? '正在连接单细胞实验室…' : '请先登录 CWMDA。' }}</span>
      </div>
    </section>
  </Page>
</template>

<style scoped>
.singlecell-lab-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 560px;
  overflow: hidden;
  background: hsl(var(--background));
  border: 1px solid hsl(var(--border));
  border-radius: 8px;
}

.lab-frame {
  flex: 1;
  width: 100%;
  min-height: 560px;
  border: 0;
}

.connection-notice,
.connection-placeholder {
  display: flex;
  gap: 16px;
  align-items: center;
  padding: 24px;
}

.connection-notice {
  justify-content: space-between;
}

.connection-placeholder {
  justify-content: center;
  min-height: 240px;
  color: hsl(var(--muted-foreground));
}
</style>
