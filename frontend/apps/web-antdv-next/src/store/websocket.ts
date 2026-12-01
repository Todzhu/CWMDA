// stores/websocket.ts
import { computed, ref, watch } from 'vue';

import { useAccessStore } from '@vben/stores';

import { defineStore } from 'pinia';
import { io, Socket } from 'socket.io-client';

const RECONNECT_COOLDOWN_MS = 10_000;

export const useWebSocketStore = defineStore('websocket', () => {
  const socket = ref<null | Socket>(null);
  const isConnected = ref(false);
  const isConnecting = ref(false);
  const eventCleanupFunctions = new Set<() => void>();
  let lastFailedAt = 0;

  // 连接配置常量
  const WS_URL = import.meta.env.VITE_GLOB_API_URL;
  const WS_PATH = '/ws/socket.io';

  // 连接配置参数
  const WS_CONFIG = {
    autoConnect: true,
    path: WS_PATH,
    reconnection: true,
    reconnectionAttempts: 3,
    reconnectionDelay: 1000,
    transports: ['websocket'],
  };

  /**
   * 建立 WebSocket 连接（防重入、防路由切换重连风暴、自动携带最新 Token）
   */
  const connect = (options?: { force?: boolean }): boolean => {
    const accessStore = useAccessStore();

    if (!accessStore.accessToken) {
      console.warn('用户未登录或登录已过期，无法建立 WebSocket 连接');
      return false;
    }

    if (isConnected.value || socket.value?.connected) {
      isConnected.value = true;
      isConnecting.value = false;
      return true;
    }

    if (isConnecting.value && !options?.force) {
      return true;
    }

    if (
      !options?.force &&
      lastFailedAt > 0 &&
      Date.now() - lastFailedAt < RECONNECT_COOLDOWN_MS
    ) {
      return false;
    }

    // 复用既有 socket 实例时，Socket.IO 的 auth 回调会自动读取最新 token
    if (socket.value) {
      isConnecting.value = true;
      socket.value.connect();
      return true;
    }

    try {
      isConnecting.value = true;
      socket.value = io(WS_URL, {
        ...WS_CONFIG,
        auth: (cb) => {
          const store = useAccessStore();
          cb({
            session_uuid: store.accessSessionUuid,
            token: store.accessToken,
          });
        },
      });

      registerCoreEvents();
      return true;
    } catch (error) {
      isConnecting.value = false;
      console.error('WebSocket 初始化失败:', error);
      return false;
    }
  };

  /**
   * 注册核心事件监听器（含 Manager 重连事件清理）
   */
  const registerCoreEvents = () => {
    const currentSocket = socket.value;
    if (!currentSocket) return;

    const onConnect = () => {
      isConnected.value = true;
      isConnecting.value = false;
      lastFailedAt = 0;
    };

    const onConnectError = (error: Error) => {
      console.error('WebSocket 连接错误:', error);
      isConnected.value = false;
      isConnecting.value = false;
      handleConnectionError();
    };

    const onDisconnect = (reason: string) => {
      console.warn('WebSocket 已断开:', reason);
      isConnected.value = false;
      isConnecting.value = false;
    };

    const onReconnectAttempt = (attempt: number) => {
      isConnecting.value = true;
      console.warn(
        `WebSocket 重连尝试 ${attempt}/${WS_CONFIG.reconnectionAttempts}`,
      );
    };

    const onReconnect = () => {
      isConnected.value = true;
      isConnecting.value = false;
      lastFailedAt = 0;
    };

    const onReconnectFailed = () => {
      console.error('WebSocket 重连失败，已达到最大重连次数');
      isConnected.value = false;
      isConnecting.value = false;
      lastFailedAt = Date.now();
    };

    currentSocket.on('connect', onConnect);
    currentSocket.on('connect_error', onConnectError);
    currentSocket.on('disconnect', onDisconnect);
    currentSocket.io.on('reconnect_attempt', onReconnectAttempt);
    currentSocket.io.on('reconnect', onReconnect);
    currentSocket.io.on('reconnect_failed', onReconnectFailed);

    eventCleanupFunctions.add(() => currentSocket.off('connect', onConnect));
    eventCleanupFunctions.add(() =>
      currentSocket.off('connect_error', onConnectError),
    );
    eventCleanupFunctions.add(() =>
      currentSocket.off('disconnect', onDisconnect),
    );
    eventCleanupFunctions.add(() =>
      currentSocket.io.off('reconnect_attempt', onReconnectAttempt),
    );
    eventCleanupFunctions.add(() =>
      currentSocket.io.off('reconnect', onReconnect),
    );
    eventCleanupFunctions.add(() =>
      currentSocket.io.off('reconnect_failed', onReconnectFailed),
    );
  };

  /**
   * 处理连接错误
   */
  const handleConnectionError = () => {
    const accessStore = useAccessStore();
    if (!accessStore.accessToken) {
      disconnect();
    }
  };

  /**
   * 发送消息
   */
  const emit = (event: string, data?: any): boolean => {
    if (!socket.value || !isConnected.value) {
      console.warn('WebSocket 未连接');
      return false;
    }

    try {
      socket.value.emit(event, data);
      return true;
    } catch (error) {
      console.error('发送消息失败:', error);
      return false;
    }
  };

  /**
   * 监听事件（返回清理函数并自动从注册表移除，防止长会话内存泄漏）
   */
  const on = (event: string, callback: (data: any) => void) => {
    const currentSocket = socket.value;
    if (!currentSocket) {
      console.warn('WebSocket 未初始化');
      return () => {};
    }

    currentSocket.on(event, callback);

    const cleanup = () => {
      currentSocket.off(event, callback);
      eventCleanupFunctions.delete(cleanup);
    };

    eventCleanupFunctions.add(cleanup);
    return cleanup;
  };

  /**
   * 移除事件监听
   */
  const off = (event: string, callback?: any) => {
    if (!socket.value) {
      console.warn('WebSocket 未初始化');
      return;
    }

    if (callback) {
      socket.value.off(event, callback);
    } else {
      socket.value.off(event);
    }
  };

  /**
   * 清理所有注册的事件监听
   */
  const cleanupEvents = () => {
    for (const cleanup of [...eventCleanupFunctions]) {
      cleanup();
    }
    eventCleanupFunctions.clear();
  };

  /**
   * 断开 WebSocket 连接
   */
  const disconnect = () => {
    if (socket.value) {
      cleanupEvents();
      socket.value.disconnect();
      socket.value = null;
    }
    isConnected.value = false;
    isConnecting.value = false;
    lastFailedAt = 0;
  };

  // 监听 Access Token 变化：登出时自动断开；Token 刷新时更新认证并按需重连
  watch(
    () => {
      const store = useAccessStore();
      return `${store.accessToken ?? ''}|${store.accessSessionUuid ?? ''}`;
    },
    (nextKey, prevKey) => {
      if (nextKey === prevKey) return;
      const store = useAccessStore();
      if (!store.accessToken) {
        disconnect();
        return;
      }
      if (socket.value) {
        // 令牌轮换后，重置失败冷却并重建已断开/旧凭据连接
        lastFailedAt = 0;
        if (!isConnected.value && !isConnecting.value) {
          connect({ force: true });
        } else if (isConnected.value) {
          socket.value.disconnect();
          isConnected.value = false;
          connect({ force: true });
        }
      }
    },
  );

  // 连接状态计算属性
  const connectionStatus = computed(() => {
    if (!socket.value) return 'disconnected';
    if (isConnected.value) return 'connected';
    return socket.value.connected ? 'connected' : 'connecting';
  });

  function $reset() {
    disconnect();
  }

  return {
    $reset,
    socket,
    isConnected,
    isConnecting,
    connectionStatus,
    connect,
    disconnect,
    emit,
    on,
    off,
    cleanupEvents,
  };
});
