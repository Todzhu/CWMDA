<script lang="ts" setup>
/**
 * 极简动态表达谱等高线背景（Canvas 2D 原生轻量实现）
 * - 7 条柔和流动的等高线（其中 1 条国际信号橙主线 + 6 条碳灰结构线）
 * - 自动适配 DPR、切后台自动暂停、遵循 prefers-reduced-motion
 */
import { onBeforeUnmount, onMounted, ref } from 'vue';

const canvasRef = ref<HTMLCanvasElement | null>(null);

let rafId: null | number = null;
let resizeTimer: null | ReturnType<typeof setTimeout> = null;
let width = 0;
let height = 0;
let reducedMotion = false;
let isHidden = false;

function drawContours(nowMs: number, ctx: CanvasRenderingContext2D) {
  ctx.clearRect(0, 0, width, height);
  const sec = reducedMotion ? 0 : nowMs * 0.00045;

  for (let k = 0; k < 7; k++) {
    ctx.beginPath();
    const baseY = height * (0.24 + k * 0.095);
    for (let x = 0; x <= width + 24; x += 24) {
      const y =
        baseY +
        Math.sin(x * 0.0038 + sec + k * 0.72) * 28 +
        Math.cos(x * 0.0076 - sec * 0.68 + k * 0.35) * 13;
      if (x === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    }
    const isSignalLine = k === 2;
    ctx.strokeStyle = isSignalLine
      ? 'rgba(234, 88, 12, 0.24)'
      : 'rgba(18, 18, 18, 0.065)';
    ctx.lineWidth = isSignalLine ? 1.4 : 1;
    ctx.stroke();
  }
}

function setupCanvas() {
  const canvas = canvasRef.value;
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  width = Math.max(1, Math.floor(rect.width));
  height = Math.max(1, Math.floor(rect.height));
  const dpr = Math.min(window.devicePixelRatio || 1, 2);

  canvas.width = Math.floor(width * dpr);
  canvas.height = Math.floor(height * dpr);

  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawContours(performance.now(), ctx);
}

function startLoop() {
  if (reducedMotion || isHidden || rafId !== null) return;
  const ctx = canvasRef.value?.getContext('2d');
  if (!ctx) return;

  const tick = (now: number) => {
    if (isHidden) {
      rafId = null;
      return;
    }
    drawContours(now, ctx);
    rafId = window.requestAnimationFrame(tick);
  };
  rafId = window.requestAnimationFrame(tick);
}

function stopLoop() {
  if (rafId !== null) {
    window.cancelAnimationFrame(rafId);
    rafId = null;
  }
}

function handleResize() {
  if (resizeTimer) clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    setupCanvas();
  }, 120);
}

function handleVisibilityChange() {
  isHidden = document.hidden;
  if (isHidden) {
    stopLoop();
  } else {
    startLoop();
  }
}

onMounted(() => {
  reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  setupCanvas();
  startLoop();
  window.addEventListener('resize', handleResize);
  document.addEventListener('visibilitychange', handleVisibilityChange);
});

onBeforeUnmount(() => {
  stopLoop();
  if (resizeTimer) clearTimeout(resizeTimer);
  window.removeEventListener('resize', handleResize);
  document.removeEventListener('visibilitychange', handleVisibilityChange);
});
</script>

<template>
  <canvas
    ref="canvasRef"
    aria-hidden="true"
    class="swiss-login-backdrop"
  ></canvas>
</template>

<style scoped>
.swiss-login-backdrop {
  position: absolute;
  inset: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
</style>
