import { ref } from 'vue';

import { message } from 'antdv-next';

import { preparePipelineResultsDownloadApi } from '#/api/sc-pipeline';

export function useReportDownload() {
  const reportDownloadLoading = ref(false);
  const downloadReportResults = async (
    pipelineId?: number | string,
    _params?: Record<string, unknown>,
  ) => {
    if (!pipelineId) {
      message.warning('未找到分析项目 ID，无法下载报告');
      return;
    }

    reportDownloadLoading.value = true;
    message.loading({
      content: '正在打包分析结果...',
      key: 'sc-report-download',
    });
    const link = document.createElement('a');
    try {
      const { download_url: downloadUrl } = await preparePipelineResultsDownloadApi(pipelineId);
      if (!/^\/api\/v1\/sc-pipeline\/\d+\/downloads\/[\w-]+$/.test(downloadUrl)) {
        throw new Error('无效的下载地址');
      }
      link.href = downloadUrl;
      link.download = `${pipelineId}.zip`;
      document.body.append(link);
      link.click();
      message.success({ content: '报告下载已开始', key: 'sc-report-download' });
    } catch (error: any) {
      message.error({
        content: error?.message || error?.msg || '报告下载失败',
        key: 'sc-report-download',
      });
    } finally {
      link.remove();
      reportDownloadLoading.value = false;
    }
  };

  return {
    downloadReportResults,
    reportDownloadLoading,
  };
}
