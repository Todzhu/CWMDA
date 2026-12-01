<script lang="ts" setup>
import { computed } from 'vue';

import { useAntdDesignTokens } from '@vben/hooks';
import { preferences } from '@vben/preferences';

import { App, ConfigProvider, theme } from 'antdv-next';

import { antdLocale } from '#/locales';

defineOptions({ name: 'App' });

const { tokens } = useAntdDesignTokens();

const SWISS_FONT_SANS =
  "'Geist', 'PingFang SC', 'HarmonyOS Sans SC', 'Hiragino Sans GB', 'Microsoft YaHei', system-ui, sans-serif";
const SWISS_FONT_MONO =
  "'Geist Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace";

const tokenTheme = computed(() => {
  const algorithm = [theme.defaultAlgorithm];

  // antd 紧凑模式算法
  if (preferences.app.compact) {
    algorithm.push(theme.compactAlgorithm);
  }

  return {
    algorithm,
    components: {
      Button: {
        borderRadius: 3,
        borderRadiusLG: 3,
        borderRadiusSM: 2,
        defaultBorderColor: '#121212',
        defaultColor: '#121212',
        fontWeight: 600,
        primaryShadow: 'none',
      },
      Card: {
        borderRadiusLG: 3,
        colorBorderSecondary: '#C8C8C2',
        headerBg: '#F7F7F5',
      },
      Input: {
        activeBorderColor: '#121212',
        activeShadow: 'inset 2px 0 0 #EA580C',
        borderRadius: 3,
        hoverBorderColor: '#121212',
      },
      Modal: {
        borderRadiusLG: 3,
        headerBg: '#F7F7F5',
      },
      Progress: {
        defaultColor: '#EA580C',
        remainingColor: '#EAEAE7',
      },
      Radio: {
        borderRadius: 2,
        buttonSolidCheckedBg: '#121212',
        buttonSolidCheckedHoverBg: '#272725',
      },
      Select: {
        activeBorderColor: '#121212',
        borderRadius: 3,
        hoverBorderColor: '#121212',
      },
      Table: {
        borderColor: '#DFDFD9',
        borderRadius: 3,
        headerBg: '#F7F7F5',
        headerBorderRadius: 0,
        headerColor: '#7A7A76',
        headerSplitColor: '#C8C8C2',
        rowHoverBg: '#FAFAF7',
      },
      Tabs: {
        inkBarColor: '#EA580C',
        itemActiveColor: '#EA580C',
        itemHoverColor: '#121212',
        itemSelectedColor: '#EA580C',
      },
      Tag: {
        borderRadiusSM: 2,
        defaultBg: '#F5F5F3',
        defaultColor: '#52524E',
      },
    },
    token: {
      ...tokens,
      borderRadius: 3,
      borderRadiusLG: 3,
      borderRadiusSM: 2,
      borderRadiusXS: 2,
      colorBgBase: '#FFFFFF',
      colorBgContainer: '#FFFFFF',
      colorBgElevated: '#FFFFFF',
      colorBgLayout: '#EAEAE7',
      colorBorder: '#C8C8C2',
      colorBorderSecondary: '#DFDFD9',
      colorError: '#DC2626',
      colorErrorActive: '#B91C1C',
      colorErrorBg: '#FEF2F2',
      colorErrorBgHover: '#FEE2E2',
      colorErrorBorder: '#FECACA',
      colorErrorBorderHover: '#FCA5A5',
      colorErrorHover: '#EF4444',
      colorErrorText: '#DC2626',
      colorErrorTextActive: '#B91C1C',
      colorErrorTextHover: '#EF4444',
      colorInfo: '#0369A1',
      colorInfoActive: '#075985',
      colorInfoBg: '#F0F9FF',
      colorInfoBgHover: '#E0F2FE',
      colorInfoBorder: '#BAE6FD',
      colorInfoBorderHover: '#7DD3FC',
      colorInfoHover: '#0284C7',
      colorInfoText: '#0369A1',
      colorInfoTextActive: '#075985',
      colorInfoTextHover: '#0284C7',
      colorLink: '#EA580C',
      colorLinkActive: '#9A3412',
      colorLinkHover: '#C2410C',
      colorPrimary: '#EA580C',
      colorPrimaryActive: '#9A3412',
      colorPrimaryHover: '#C2410C',
      colorSuccess: '#15803D',
      colorSuccessActive: '#166534',
      colorSuccessBg: '#ECFDF5',
      colorSuccessBgHover: '#DCFCE7',
      colorSuccessBorder: '#BBF7D0',
      colorSuccessBorderHover: '#86EFAC',
      colorSuccessHover: '#16A34A',
      colorSuccessText: '#15803D',
      colorSuccessTextActive: '#166534',
      colorSuccessTextHover: '#16A34A',
      colorText: '#121212',
      colorTextBase: '#121212',
      colorTextSecondary: '#4A4A48',
      colorTextTertiary: '#7A7A76',
      colorWarning: '#B45309',
      colorWarningActive: '#92400E',
      colorWarningBg: '#FFFBEB',
      colorWarningBgHover: '#FEF3C7',
      colorWarningBorder: '#FDE68A',
      colorWarningBorderHover: '#FCD34D',
      colorWarningHover: '#D97706',
      colorWarningText: '#B45309',
      colorWarningTextActive: '#92400E',
      colorWarningTextHover: '#D97706',
      fontFamily: SWISS_FONT_SANS,
      fontFamilyCode: SWISS_FONT_MONO,
    },
  };
});
</script>

<template>
  <ConfigProvider
    :locale="antdLocale"
    :tag="{ variant: 'outlined' }"
    :theme="tokenTheme"
  >
    <App>
      <RouterView />
    </App>
  </ConfigProvider>
</template>
