<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationRegister, z } from '@vben/common-ui';
import { $t } from '@vben/locales';

import { message } from 'antdv-next';

import { registerApi, sendRegisterEmailCaptchaApi } from '#/api/core/auth';

defineOptions({ name: 'Register' });

const CODE_LENGTH = 6;
const CWMDA_EMAIL_PATTERN = /^[^@\s]+@cwmda\.com$/i;

const router = useRouter();
const loading = ref(false);
const emailValue = ref('');

function normalizeEmail(email: string) {
  return email.trim().toLowerCase();
}

function isCwmdaEmail(email: string) {
  return CWMDA_EMAIL_PATTERN.test(normalizeEmail(email));
}

async function handleSendEmailCaptcha() {
  const email = normalizeEmail(emailValue.value);
  if (!isCwmdaEmail(email)) {
    message.error('请输入 @cwmda.com 企业邮箱地址');
    return;
  }
  await sendRegisterEmailCaptchaApi({ email });
  message.success('验证码已发送，请查收邮箱');
}

const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      component: 'VbenInput',
      componentProps: {
        placeholder: '请输入 @cwmda.com 邮箱',
      },
      fieldName: 'email',
      label: '邮箱',
      rules: z
        .string()
        .min(1, { message: '请输入邮箱地址' })
        .email({ message: '请输入有效的邮箱地址' })
        .refine((value) => isCwmdaEmail(value), {
          message: '仅允许使用 @cwmda.com 邮箱注册',
        }),
    },
    {
      component: 'VbenPinInput',
      componentProps: {
        codeLength: CODE_LENGTH,
        createText: (countdown: number) => {
          return countdown > 0
            ? $t('authentication.sendText', [countdown])
            : $t('authentication.sendCode');
        },
        handleSendCode: handleSendEmailCaptcha,
        placeholder: $t('authentication.code'),
      },
      dependencies: {
        trigger(values) {
          emailValue.value = values.email || '';
        },
        triggerFields: ['email'],
      },
      fieldName: 'captcha',
      label: $t('authentication.code'),
      rules: z.string().length(CODE_LENGTH, {
        message: $t('authentication.codeTip', [CODE_LENGTH]),
      }),
    },
    {
      component: 'VbenInputPassword',
      componentProps: {
        passwordStrength: true,
        placeholder: $t('authentication.password'),
      },
      fieldName: 'password',
      label: $t('authentication.password'),
      renderComponentContent() {
        return {
          strengthText: () => $t('authentication.passwordStrength'),
        };
      },
      rules: z.string().min(1, { message: $t('authentication.passwordTip') }),
    },
    {
      component: 'VbenInputPassword',
      componentProps: {
        placeholder: $t('authentication.confirmPassword'),
      },
      dependencies: {
        rules(values) {
          const { password } = values;
          return z
            .string({ required_error: $t('authentication.passwordTip') })
            .min(1, { message: $t('authentication.passwordTip') })
            .refine((value) => value === password, {
              message: $t('authentication.confirmPasswordTip'),
            });
        },
        triggerFields: ['password'],
      },
      fieldName: 'confirmPassword',
      label: $t('authentication.confirmPassword'),
    },
  ];
});

async function handleSubmit(value: Recordable<any>) {
  const email = normalizeEmail(value.email);
  loading.value = true;
  try {
    await registerApi({
      email,
      password: value.password,
      confirm_password: value.confirmPassword,
      captcha: value.captcha,
    });
    message.success('注册成功，请登录');
    await router.push('/auth/login');
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthenticationRegister
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleSubmit"
  />
</template>
