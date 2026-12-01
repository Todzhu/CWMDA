<script lang="ts" setup>
import { computed } from 'vue';

import { preferences } from '@vben/preferences';

import SwissLoginBackdrop from './components/SwissLoginBackdrop.vue';

const appName = computed(() => preferences.app.name || 'CWMDA');
const logo = computed(() => preferences.logo.source);

const capabilityPills = [
  '单细胞分析流程',
  '云端分析工具',
  '多组学报告生成',
  '项目与数据管理',
];
</script>

<template>
  <div class="editorial-login-shell">
    <SwissLoginBackdrop />

    <header class="editorial-nav">
      <div class="editorial-brand">
        <img v-if="logo" :alt="appName" :src="logo" class="editorial-logo" />
        <template v-else>
          <span class="editorial-brand-dot" aria-hidden="true"></span>
          <span class="editorial-brand-name">{{ appName }}</span>
        </template>
      </div>
      <div class="editorial-nav-meta">
        <span class="status-dot" aria-hidden="true"></span>
        内部授权访问
      </div>
    </header>

    <main class="editorial-stage">
      <section class="editorial-copy">
        <div class="editorial-eyebrow">{{ appName }} 内部工作台</div>
        <h1>
          多组学生信<br />
          数据分析平台
        </h1>
        <p>
          统一承接公司内部单细胞流程分析、云端生信工具调用与多组学交付报告生成，让项目数据处理、任务追踪与成果归档高效协同。
        </p>
        <div class="editorial-pills">
          <span
            v-for="pill in capabilityPills"
            :key="pill"
            class="editorial-pill"
          >
            {{ pill }}
          </span>
        </div>
      </section>

      <section class="editorial-card">
        <RouterView v-slot="{ Component, route }">
          <Transition appear mode="out-in" name="slide-right">
            <KeepAlive :include="['Login']">
              <component :is="Component" :key="route.fullPath" />
            </KeepAlive>
          </Transition>
        </RouterView>
      </section>
    </main>

    <footer class="editorial-footer">
      <span>{{ appName }} · 多组学生信数据分析平台</span>
    </footer>
  </div>
</template>

<style scoped>
.editorial-login-shell {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 100dvh;
  overflow: hidden;
  color: var(--swiss-ink, #121212);
  background-color: var(--swiss-canvas, #eaeae7);
}

.editorial-nav {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 48px;
}

.editorial-brand {
  display: inline-flex;
  gap: 12px;
  align-items: center;
}

.editorial-logo {
  width: auto;
  height: 44px;
  object-fit: contain;
}

.editorial-brand-dot {
  width: 10px;
  height: 10px;
  background: var(--swiss-signal, #ea580c);
  border-radius: 1px;
}

.editorial-brand-name {
  font-size: 14px;
  font-weight: 700;
  color: #3e3a39;
  letter-spacing: 0.06em;
}

.editorial-nav-meta {
  display: inline-flex;
  gap: 7px;
  align-items: center;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 500;
  color: #52524e;
  background: rgb(255 255 255 / 72%);
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.status-dot {
  width: 6px;
  height: 6px;
  background: #16a34a;
  border-radius: 50%;
}

.editorial-stage {
  position: relative;
  z-index: 2;
  display: grid;
  flex: 1;
  grid-template-columns: minmax(0, 1.15fr) 416px;
  gap: 64px;
  align-items: center;
  width: 100%;
  max-width: 1180px;
  padding: 16px 48px 40px;
  margin: 0 auto;
}

.editorial-copy {
  max-width: 540px;
}

.editorial-eyebrow {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 18px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--swiss-signal, #ea580c);
}

.editorial-eyebrow::before {
  width: 20px;
  height: 1.5px;
  content: '';
  background: var(--swiss-signal, #ea580c);
}

.editorial-copy h1 {
  margin: 0 0 18px;
  font-size: 44px;
  font-weight: 700;
  line-height: 1.18;
  color: var(--swiss-ink, #121212);
  letter-spacing: -0.03em;
}

.editorial-copy p {
  margin: 0 0 28px;
  font-size: 15px;
  line-height: 1.78;
  color: #52524e;
}

.editorial-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.editorial-pill {
  padding: 5px 12px;
  font-size: 12px;
  font-weight: 500;
  color: #3a3a37;
  background: rgb(255 255 255 / 78%);
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.editorial-card {
  width: 100%;
  padding: 30px 30px 26px;
  background: rgb(255 255 255 / 96%);
  border: 1px solid #c8c8c2;
  border-top: 3px solid var(--swiss-signal, #ea580c);
  border-radius: 3px;
  box-shadow: 0 22px 50px rgb(18 18 18 / 8%);
  backdrop-filter: blur(10px);
}

.editorial-footer {
  position: relative;
  z-index: 2;
  padding: 14px 24px;
  font-size: 12px;
  color: #787872;
  text-align: center;
}

@media (max-width: 960px) {
  .editorial-nav {
    padding: 16px 20px;
  }

  .editorial-stage {
    grid-template-columns: 1fr;
    gap: 28px;
    max-width: 480px;
    padding: 12px 20px 28px;
  }

  .editorial-copy h1 {
    font-size: 32px;
  }

  .editorial-card {
    padding: 24px 20px;
  }
}
</style>
