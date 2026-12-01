<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationForgetPassword, z } from '@vben/common-ui';
import { $t } from '@vben/locales';

import { message } from 'antdv-next';

import {
  resetPasswordByEmailApi,
  sendPasswordResetEmailCaptchaApi,
} from '#/api/core/auth';

defineOptions({ name: 'ForgetPassword' });

const loading = ref(false);
const sendingCode = ref(false);
const step = ref<1 | 2>(1);
const emailValue = ref('');
const initialCountdown = ref(0);
const router = useRouter();
const CODE_LENGTH = 6;

const normalizeEmail = (value: string) => value.trim().toLowerCase();

async function sendResetCaptcha(email: string) {
  sendingCode.value = true;
  try {
    const result = await sendPasswordResetEmailCaptchaApi({ email });
    initialCountdown.value = result.cooldown_seconds || 60;
    message.success('如果该邮箱已绑定账户，验证码将发送至邮箱');
  } finally {
    sendingCode.value = false;
  }
}

async function resendCaptcha() {
  await sendResetCaptcha(emailValue.value);
}

function changeEmail() {
  step.value = 1;
  emailValue.value = '';
  initialCountdown.value = 0;
}

const formSchema = computed((): VbenFormSchema[] => {
  if (step.value === 1) {
    return [
      {
        component: 'VbenInput',
        componentProps: {
          autocomplete: 'email',
          placeholder: 'example@example.com',
        },
        fieldName: 'email',
        label: $t('authentication.email'),
        rules: z
          .string()
          .min(1, { message: $t('authentication.emailTip') })
          .email($t('authentication.emailValidErrorTip')),
      },
    ];
  }

  return [
    {
      component: 'VbenInput',
      componentProps: {
        autocomplete: 'email',
        disabled: true,
      },
      defaultValue: emailValue.value,
      fieldName: 'email',
      label: $t('authentication.email'),
    },
    {
      component: 'VbenPinInput',
      componentProps: {
        codeLength: CODE_LENGTH,
        createText: (countdown: number) =>
          countdown > 0
            ? $t('authentication.sendText', [countdown])
            : $t('authentication.sendCode'),
        handleSendCode: resendCaptcha,
        initialCountdown: initialCountdown.value,
        loading: sendingCode.value,
        maxTime: 60,
        placeholder: $t('authentication.code'),
      },
      fieldName: 'captcha',
      label: $t('authentication.code'),
      rules: z.string().regex(/^\d{6}$/, {
        message: $t('authentication.codeTip', [CODE_LENGTH]),
      }),
    },
    {
      component: 'VbenInputPassword',
      componentProps: {
        autocomplete: 'new-password',
        passwordStrength: true,
        placeholder: '请输入新密码',
      },
      fieldName: 'newPassword',
      label: '新密码',
      renderComponentContent() {
        return {
          strengthText: () => '密码需为 6–32 位，并同时包含字母和数字',
        };
      },
      rules: z
        .string()
        .min(6, { message: '密码长度不能少于 6 个字符' })
        .max(32, { message: '密码长度不能超过 32 个字符' })
        .regex(/[a-z]/i, { message: '密码必须包含字母' })
        .regex(/\d/, { message: '密码必须包含数字' }),
    },
    {
      component: 'VbenInputPassword',
      componentProps: {
        autocomplete: 'new-password',
        placeholder: $t('authentication.confirmPassword'),
      },
      dependencies: {
        rules(values) {
          return z
            .string()
            .min(1, { message: '请再次输入新密码' })
            .refine((value) => value === values.newPassword, {
              message: $t('authentication.confirmPasswordTip'),
            });
        },
        triggerFields: ['newPassword'],
      },
      fieldName: 'confirmPassword',
      label: $t('authentication.confirmPassword'),
    },
  ];
});

async function handleSubmit(value: Recordable<any>) {
  if (step.value === 1) {
    const email = normalizeEmail(String(value.email || ''));
    loading.value = true;
    try {
      await sendResetCaptcha(email);
      emailValue.value = email;
      step.value = 2;
    } finally {
      loading.value = false;
    }
    return;
  }

  loading.value = true;
  try {
    await resetPasswordByEmailApi({
      email: emailValue.value,
      captcha: String(value.captcha || ''),
      new_password: String(value.newPassword || ''),
      confirm_password: String(value.confirmPassword || ''),
    });
    message.success('密码重置成功，请使用新密码登录');
    await router.push('/auth/login');
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthenticationForgetPassword
    :form-schema="formSchema"
    :loading="loading"
    :submit-button-text="step === 1 ? '发送验证码' : '重置密码'"
    @submit="handleSubmit"
  >
    <template #title>
      <div class="reset-title">
        <span>重置密码</span>
        <span class="reset-step">步骤 {{ step }}/2</span>
      </div>
    </template>
    <template #subTitle>
      <span v-if="step === 1">输入账户绑定邮箱，我们将发送一次性验证码。</span>
      <span v-else>
        验证码已发送至 {{ emailValue }}。
        <button class="change-email" type="button" @click="changeEmail">
          更换邮箱
        </button>
      </span>
    </template>
  </AuthenticationForgetPassword>
</template>

<style scoped>
.reset-title {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.reset-step {
  flex: none;
  padding: 3px 8px;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.5;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 999px;
}

.change-email {
  padding: 0;
  color: #2563eb;
  cursor: pointer;
  background: transparent;
  border: 0;
}

.change-email:hover,
.change-email:focus-visible {
  text-decoration: underline;
}
</style>
