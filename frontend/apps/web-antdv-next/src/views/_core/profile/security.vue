<script setup lang="ts">
import type {
  SysUpdatePasswordParams,
  SysUpdateUserEmailParams,
} from '#/api';

import { computed } from 'vue';

import { useVbenModal, VbenButton } from '@vben/common-ui';
import { useUserStore } from '@vben/stores';

import { useVbenForm } from '#/adapter/form';
import {
  updateSysUserEmailApi,
  updateSysUserPasswordApi,
} from '#/api';
import { useAuthStore } from '#/store';

import { emailSchema, passwordSchema } from './data';

const authStore = useAuthStore();
const userStore = useUserStore();

const securityOptions = computed(() => [
  {
    class: 'icon-[ic--outline-email] mt-1.5',
    title: '安全邮箱',
    description: '邮箱可用于登录、身份验证、密码找回、通知接收',
    type: 'email',
    status: !!userStore.userInfo?.email,
    statusString: userStore.userInfo?.email ? '已绑定' : '未绑定',
  },
  {
    class: 'icon-[mdi--password-outline] mt-1.5',
    title: '登录密码',
    description: '为了您的账号安全，建议定期修改密码',
    type: 'password',
    status: true,
    statusString: '已设置',
  },
]);

const [emailForm, emailFormApi] = useVbenForm({
  layout: 'vertical',
  showDefaultActions: false,
  schema: emailSchema,
});

const [emailModal, emailModalApi] = useVbenModal({
  destroyOnClose: true,
  async onConfirm() {
    const { valid } = await emailFormApi.validate();
    if (valid) {
      emailModalApi.lock();
      const data = await emailFormApi.getValues<SysUpdateUserEmailParams>();
      try {
        await updateSysUserEmailApi(data);
        await emailModalApi.close();
        await authStore.fetchUserInfo();
      } finally {
        emailModalApi.unlock();
      }
    }
  },
  onOpenChange(isOpen) {
    if (isOpen) {
      const data = emailModalApi.getData();
      emailFormApi.resetForm();
      if (data) {
        emailFormApi.setValues(data);
      }
    }
  },
});

const [passwordForm, passwordFormApi] = useVbenForm({
  layout: 'vertical',
  showDefaultActions: false,
  schema: passwordSchema,
});

const [passwordModal, passwordModalApi] = useVbenModal({
  destroyOnClose: true,
  async onConfirm() {
    const { valid } = await passwordFormApi.validate();
    if (valid) {
      passwordModalApi.lock();
      const data = await passwordFormApi.getValues<SysUpdatePasswordParams>();
      try {
        await updateSysUserPasswordApi(data);
        await passwordModalApi.close();
        await authStore.logout(false);
      } finally {
        passwordModalApi.unlock();
      }
    }
  },
  onOpenChange(isOpen) {
    if (isOpen) {
      const data = passwordModalApi.getData();
      passwordFormApi.resetForm();
      if (data) {
        passwordFormApi.setValues(data);
      }
    }
  },
});

const openModal = (type: string) => {
  if (type === 'email') {
    emailModalApi.setData(null).open();
  }
  if (type === 'password') {
    passwordModalApi.setData(null).open();
  }
};
</script>

<template>
  <div class="-ml-4">
    <div
      v-for="(item, index) in securityOptions"
      :key="index"
      class="flex items-center justify-between px-4 py-3"
    >
      <div class="flex items-center gap-4">
        <a-avatar size="large">
          <template #icon>
            <span :class="item.class"></span>
          </template>
        </a-avatar>
        <div>
          <div>
            {{ item.title }}
            <span
              class="ml-2 text-xs"
              :class="item.status ? 'text-green-500' : 'text-orange-500'"
            >
              {{ item.statusString }}
            </span>
          </div>
          <div class="text-sm text-gray-500">{{ item.description }}</div>
        </div>
      </div>
      <VbenButton
        :variant="item.status ? 'outline' : 'default'"
        @click="openModal(item.type)"
      >
        {{ item.status ? '修改' : '绑定' }}
      </VbenButton>
    </div>
  </div>
  <emailModal title="绑定邮箱">
    <emailForm />
  </emailModal>
  <passwordModal title="重置密码">
    <passwordForm />
  </passwordModal>
</template>
