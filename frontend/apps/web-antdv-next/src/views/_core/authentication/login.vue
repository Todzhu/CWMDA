<script lang="ts" setup>
import { onMounted, onUnmounted, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';

import { useAccessStore } from '@vben/stores';

import { Button } from 'antdv-next';
import { Eye, EyeOff } from 'lucide-vue-next';

import { useAuthStore } from '#/store';

defineOptions({ name: 'Login' });

const REMEMBER_USERNAME_KEY = 'cwmda-login-remember-username';
const REMEMBER_ME_KEY = 'cwmda-login-remember-me';

const router = useRouter();
const authStore = useAuthStore();
const accessStore = useAccessStore();

const savedUsername = localStorage.getItem(REMEMBER_USERNAME_KEY) || '';
const savedRememberMe = localStorage.getItem(REMEMBER_ME_KEY);
const form = reactive({
  captcha: '',
  password: '',
  rememberMe: savedRememberMe === null ? true : savedRememberMe === 'true',
  username: savedUsername,
});

const errors = reactive({
  captcha: '',
  password: '',
  username: '',
});

const showPassword = ref(false);
const imageSrc = ref('');
const captchaEnabled = ref(false);
const captchaExpireSeconds = ref(0);
let refreshTimer: null | ReturnType<typeof setTimeout> = null;

const refreshCaptcha = async () => {
  try {
    const captcha = await authStore.captcha();
    captchaEnabled.value = captcha.is_enabled;
    captchaExpireSeconds.value = captcha.expire_seconds;
    imageSrc.value = `data:image/png;base64, ${captcha.image}`;

    if (refreshTimer) {
      clearTimeout(refreshTimer);
      refreshTimer = null;
    }

    if (captcha.is_enabled && captcha.expire_seconds > 0) {
      const refreshDelay = Math.max((captcha.expire_seconds - 3) * 1000, 1000);
      refreshTimer = setTimeout(() => {
        void refreshCaptcha();
      }, refreshDelay);
    }
  } catch (error) {
    console.error(error);
  }
};

function validateForm(): boolean {
  errors.username = form.username.trim() ? '' : '请输入账号';
  errors.password = form.password ? '' : '请输入密码';
  errors.captcha =
    captchaEnabled.value && !form.captcha.trim() ? '请输入图形验证码' : '';
  return !errors.username && !errors.password && !errors.captcha;
}

async function handleSubmit() {
  if (!validateForm()) return;

  localStorage.setItem(REMEMBER_ME_KEY, String(form.rememberMe));
  if (form.rememberMe) {
    localStorage.setItem(REMEMBER_USERNAME_KEY, form.username.trim());
  } else {
    localStorage.removeItem(REMEMBER_USERNAME_KEY);
  }

  const payload = captchaEnabled.value
    ? {
        captcha: form.captcha.trim(),
        password: form.password,
        remember_me: form.rememberMe,
        username: form.username.trim(),
        uuid: accessStore.captchaUuid,
      }
    : {
        password: form.password,
        remember_me: form.rememberMe,
        username: form.username.trim(),
      };

  try {
    await authStore.authLogin(payload);
  } catch {
    if (captchaEnabled.value) {
      form.captcha = '';
      void refreshCaptcha();
    }
  }
}

onMounted(() => {
  void refreshCaptcha();
});

onUnmounted(() => {
  if (refreshTimer) {
    clearTimeout(refreshTimer);
    refreshTimer = null;
  }
});
</script>

<template>
  <div class="login-panel">
    <div class="login-head">
      <h2>登录工作台</h2>
      <p>使用您的 CWMDA 内部账号继续</p>
    </div>

    <form class="login-form" novalidate @submit.prevent="handleSubmit">
      <div class="form-field">
        <label for="cwmda-login-username">账号</label>
        <input
          id="cwmda-login-username"
          v-model="form.username"
          autocomplete="username"
          class="swiss-input"
          :class="{ 'is-error': Boolean(errors.username) }"
          name="username"
          placeholder="请输入用户名"
          type="text"
          @input="errors.username = ''"
        />
        <p v-if="errors.username" class="field-error">{{ errors.username }}</p>
      </div>

      <div class="form-field">
        <label for="cwmda-login-password">密码</label>
        <div class="password-wrap">
          <input
            id="cwmda-login-password"
            v-model="form.password"
            autocomplete="current-password"
            class="swiss-input has-suffix"
            :class="{ 'is-error': Boolean(errors.password) }"
            name="password"
            placeholder="请输入密码"
            :type="showPassword ? 'text' : 'password'"
            @input="errors.password = ''"
          />
          <button
            type="button"
            class="password-toggle"
            :aria-label="showPassword ? '隐藏密码' : '显示密码'"
            @click="showPassword = !showPassword"
          >
            <EyeOff v-if="showPassword" :size="15" />
            <Eye v-else :size="15" />
          </button>
        </div>
        <p v-if="errors.password" class="field-error">{{ errors.password }}</p>
      </div>

      <div v-if="captchaEnabled" class="form-field">
        <label for="cwmda-login-captcha">
          <span>图形验证码</span>
          <span class="label-hint">点击图片刷新</span>
        </label>
        <div class="captcha-grid">
          <input
            id="cwmda-login-captcha"
            v-model="form.captcha"
            autocomplete="off"
            class="swiss-input"
            :class="{ 'is-error': Boolean(errors.captcha) }"
            placeholder="请输入右侧字符"
            type="text"
            @input="errors.captcha = ''"
          />
          <button
            type="button"
            aria-label="刷新图形验证码"
            class="captcha-btn"
            title="点击刷新验证码"
            @click="refreshCaptcha"
          >
            <img
              v-if="imageSrc"
              :src="imageSrc"
              alt="图形验证码"
              class="captcha-img"
            />
            <span v-else class="captcha-loading">加载中</span>
          </button>
        </div>
        <p v-if="errors.captcha" class="field-error">{{ errors.captcha }}</p>
      </div>

      <div class="login-meta-row">
        <label class="remember-check">
          <input v-model="form.rememberMe" type="checkbox" />
          <span>7 天内保持登录</span>
        </label>
        <button
          type="button"
          class="text-link"
          @click="router.push('/auth/forget-password')"
        >
          忘记密码？
        </button>
      </div>

      <Button
        block
        class="login-submit-btn"
        html-type="submit"
        :loading="authStore.loginLoading"
        type="primary"
      >
        登录
      </Button>
    </form>

    <div class="login-footnote">
      <span>仅限 CWMDA 内部授权人员登录使用</span>
      <button
        type="button"
        class="text-link"
        @click="router.push('/auth/register')"
      >
        注册账号
      </button>
    </div>
  </div>
</template>

<style scoped>
.login-panel {
  width: 100%;
}

.login-head {
  margin-bottom: 22px;
}

.login-head h2 {
  margin: 0 0 4px;
  font-size: 21px;
  font-weight: 700;
  line-height: 1.3;
  color: #121212;
  letter-spacing: -0.02em;
}

.login-head p {
  margin: 0;
  font-size: 12.5px;
  color: #787872;
}

.form-field {
  margin-bottom: 14px;
}

.form-field > label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 5px;
  font-size: 12px;
  font-weight: 600;
  color: #3a3a37;
}

.label-hint {
  font-size: 11px;
  font-weight: 400;
  color: #9e9e97;
}

.swiss-input {
  display: block;
  width: 100%;
  height: 38px;
  padding: 0 11px;
  font-size: 13.5px;
  color: #121212;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
  outline: none;
  transition:
    border-color 140ms ease,
    box-shadow 140ms ease;
}

.swiss-input::placeholder {
  color: #a1a19a;
}

.swiss-input:focus {
  border-color: #121212;
  box-shadow: 0 0 0 2px rgb(234 88 12 / 14%);
}

.swiss-input.is-error {
  border-color: #dc2626;
}

.swiss-input.has-suffix {
  padding-right: 36px;
}

.password-wrap {
  position: relative;
}

.password-toggle {
  position: absolute;
  top: 50%;
  right: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  color: #787872;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 2px;
  transform: translateY(-50%);
}

.password-toggle:hover {
  color: #121212;
  background: #f2f2ee;
}

.captcha-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 118px;
  gap: 10px;
  align-items: center;
}

.captcha-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 118px;
  height: 38px;
  padding: 0;
  overflow: hidden;
  cursor: pointer;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
  transition: border-color 140ms ease;
}

.captcha-btn:hover {
  border-color: #121212;
}

.captcha-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: fill;
}

.captcha-loading {
  font-size: 11.5px;
  color: #787872;
}

.field-error {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: #dc2626;
}

.login-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 4px 0 18px;
  font-size: 12.5px;
}

.remember-check {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  color: #52524e;
  cursor: pointer;
  user-select: none;
}

.remember-check input {
  width: 14px;
  height: 14px;
  accent-color: #ea580c;
  cursor: pointer;
}

.text-link {
  padding: 0;
  font-size: 12px;
  font-weight: 500;
  color: #ea580c;
  cursor: pointer;
  background: transparent;
  border: 0;
}

.text-link:hover {
  text-decoration: underline;
}

.login-submit-btn {
  height: 40px;
  font-size: 14px;
  font-weight: 600;
  border-radius: 2px;
}

.login-footnote {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  padding-top: 14px;
  margin-top: 16px;
  font-size: 11.5px;
  color: #787872;
  border-top: 1px solid #e5e5df;
}
</style>
