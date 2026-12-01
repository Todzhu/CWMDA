import { onBeforeUnmount, ref, watch } from 'vue';

import { message } from 'antdv-next';

import { getPipelineResultFileApi } from '#/api/sc-pipeline';

export function useFilePreview(defaultTitle = '报告预览') {
  const filePreviewOpen = ref(false);
  const filePreviewSrc = ref('');
  const filePreviewTitle = ref(defaultTitle);
  const filePreviewLoading = ref(false);
  let filePreviewController: AbortController | undefined;

  const clearFilePreview = () => {
    filePreviewController?.abort();
    filePreviewController = undefined;
    if (filePreviewSrc.value) URL.revokeObjectURL(filePreviewSrc.value);
    filePreviewSrc.value = '';
    filePreviewLoading.value = false;
  };

  watch(filePreviewOpen, (open) => {
    if (!open) clearFilePreview();
  });

  onBeforeUnmount(clearFilePreview);

  const showFilePreview = async (url: string, title = defaultTitle) => {
    clearFilePreview();
    const controller = new AbortController();
    filePreviewController = controller;
    filePreviewTitle.value = title;
    filePreviewLoading.value = true;
    filePreviewOpen.value = true;
    try {
      const blob = await getPipelineResultFileApi(url, controller.signal);
      if (filePreviewController !== controller) return;
      filePreviewSrc.value = URL.createObjectURL(blob);
    } catch (error: any) {
      if (!controller.signal.aborted) {
        message.error(error?.message || error?.msg || '文件预览失败');
        filePreviewOpen.value = false;
      }
    } finally {
      if (filePreviewController === controller) filePreviewLoading.value = false;
    }
  };

  return {
    clearFilePreview,
    filePreviewLoading,
    filePreviewOpen,
    filePreviewSrc,
    filePreviewTitle,
    showFilePreview,
  };
}
