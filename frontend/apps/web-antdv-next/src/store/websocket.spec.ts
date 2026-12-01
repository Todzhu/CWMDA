import { createPinia, setActivePinia } from 'pinia';
import { reactive } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const accessStoreState = reactive<{
  accessSessionUuid: null | string;
  accessToken: null | string;
}>({
  accessSessionUuid: 'sess-1',
  accessToken: 'token-v1',
});

function createFakeSocket() {
  const listeners = new Map<string, Set<(...args: any[]) => void>>();
  const ioListeners = new Map<string, Set<(...args: any[]) => void>>();

  const makeBus = (map: Map<string, Set<(...args: any[]) => void>>) => ({
    on: vi.fn((event: string, cb: (...args: any[]) => void) => {
      if (!map.has(event)) map.set(event, new Set());
      map.get(event)!.add(cb);
    }),
    off: vi.fn((event: string, cb?: (...args: any[]) => void) => {
      if (!cb) {
        map.delete(event);
        return;
      }
      map.get(event)?.delete(cb);
    }),
    trigger(event: string, ...args: any[]) {
      for (const cb of [...(map.get(event) ?? [])]) cb(...args);
    },
    listenerCount(event: string) {
      return map.get(event)?.size ?? 0;
    },
  });

  const socketBus = makeBus(listeners);
  const ioBus = makeBus(ioListeners);

  return {
    connected: false,
    connect: vi.fn(),
    disconnect: vi.fn(),
    emit: vi.fn(),
    on: socketBus.on,
    off: socketBus.off,
    trigger: socketBus.trigger,
    listenerCount: socketBus.listenerCount,
    io: {
      on: ioBus.on,
      off: ioBus.off,
      trigger: ioBus.trigger,
      listenerCount: ioBus.listenerCount,
    },
  };
}

const ioMock = vi.hoisted(() => vi.fn());
vi.mock('socket.io-client', () => ({ io: ioMock }));
vi.mock('@vben/stores', () => ({
  useAccessStore: () => accessStoreState,
}));

import { useWebSocketStore } from './websocket';

describe('useWebSocketStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    accessStoreState.accessToken = 'token-v1';
    accessStoreState.accessSessionUuid = 'sess-1';
    ioMock.mockReset();
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('uses dynamic auth callback, prevents reconnect storms while connecting, and enforces failure cooldown', () => {
    const fakeSocket = createFakeSocket();
    let capturedAuth: any;
    ioMock.mockImplementation((_url: string, opts: any) => {
      capturedAuth = opts.auth;
      return fakeSocket;
    });

    const store = useWebSocketStore();
    expect(store.connect()).toBe(true);
    expect(ioMock).toHaveBeenCalledTimes(1);

    // Second connect() while already connecting must NOT trigger extra socket.connect()
    expect(store.connect()).toBe(true);
    expect(fakeSocket.connect).not.toHaveBeenCalled();

    // Dynamic auth callback always reads current token
    const authCb = vi.fn();
    accessStoreState.accessToken = 'token-v2';
    accessStoreState.accessSessionUuid = 'sess-2';
    capturedAuth(authCb);
    expect(authCb).toHaveBeenCalledWith({
      session_uuid: 'sess-2',
      token: 'token-v2',
    });

    // After reconnect_failed, route changes within cooldown must not storm reconnect
    fakeSocket.io.trigger('reconnect_failed');
    expect(store.isConnected).toBe(false);
    expect(store.connect()).toBe(false);
    expect(fakeSocket.connect).not.toHaveBeenCalled();
  });

  it('cleans up both socket and manager listeners on disconnect and removes manual on() cleanups', () => {
    const fakeSocket = createFakeSocket();
    ioMock.mockReturnValue(fakeSocket);

    const store = useWebSocketStore();
    store.connect();

    const handler = vi.fn();
    const stop = store.on('task_notification', handler);
    expect(fakeSocket.listenerCount('task_notification')).toBe(1);
    stop();
    expect(fakeSocket.listenerCount('task_notification')).toBe(0);

    expect(fakeSocket.io.listenerCount('reconnect_attempt')).toBe(1);
    expect(fakeSocket.io.listenerCount('reconnect')).toBe(1);
    expect(fakeSocket.io.listenerCount('reconnect_failed')).toBe(1);

    store.disconnect();
    expect(fakeSocket.disconnect).toHaveBeenCalledTimes(1);
    expect(fakeSocket.listenerCount('connect')).toBe(0);
    expect(fakeSocket.io.listenerCount('reconnect_attempt')).toBe(0);
    expect(fakeSocket.io.listenerCount('reconnect')).toBe(0);
    expect(fakeSocket.io.listenerCount('reconnect_failed')).toBe(0);
  });
});
