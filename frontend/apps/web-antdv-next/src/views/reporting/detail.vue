<script lang="ts" setup>
import type { ReportJobItem } from '#/api/reporting';

import {
  computed,
  onActivated,
  onBeforeUnmount,
  onDeactivated,
  onMounted,
  ref,
  watch,
} from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';
import { useTabs } from '@vben/hooks';

import {
  Alert,
  Button,
  Empty,
  message,
  Modal,
  Spin,
  Tag,
  Tooltip,
} from 'antdv-next';
import dayjs from 'dayjs';
import {
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  FileText,
  Maximize2,
  Minimize2,
  RefreshCw,
  RotateCcw,
  Trash2,
} from 'lucide-vue-next';

import {
  cancelReportJobApi,
  deleteReportJobApi,
  downloadReportPdfResponseApi,
  getReportFileUrl,
  getReportHtmlApi,
  getReportJobApi,
  retryReportJobApi,
} from '#/api/reporting';
import { triggerBlobDownload } from '#/shared';

const route = useRoute();
const router = useRouter();
const { setTabTitle } = useTabs();
const loading = ref(true);
const previewLoading = ref(false);
const previewError = ref('');
const previewUrl = ref('');
const rawReportHtml = ref('');
const retrying = ref(false);
const cancelling = ref(false);
const deleting = ref(false);
const detailsExpanded = ref(true);
const isFullscreen = ref(false);
const job = ref<null | ReportJobItem>(null);
let timer: null | ReturnType<typeof setInterval> = null;

const jobId = computed(() => Number(route.params.id));
const reportUrl = computed(
  () => job.value?.report_url || getReportFileUrl(jobId.value),
);
const reportBaseUrl = computed(() => {
  const url = reportUrl.value;
  const index = url.lastIndexOf('/');
  return index === -1 ? url : `${url.slice(0, index + 1)}`;
});

const statusColorMap: Record<string, string> = {
  pending: 'default',
  running: 'processing',
  cancelling: 'warning',
  cancelled: 'default',
  completed: 'success',
  failed: 'error',
};

const statusLabelMap: Record<string, string> = {
  pending: '等待中',
  running: '生成中',
  cancelling: '取消中',
  cancelled: '已取消',
  completed: '已完成',
  failed: '失败',
};

const projectTypeLabelMap: Record<string, string> = {
  proteomics: '蛋白组学',
  ptm: '修饰组学',
  metabolism: '代谢组学',
  rnaseq: '转录组学',
  single_cell_qc: '单细胞质控',
};

const stageLabelMap: Record<string, string> = {
  pending: '等待执行',
  validating: '校验原始数据',
  fastp: 'fastp 质控',
  aggregating: '汇总统计',
  rendering_html: '生成在线报告',
  rendering_pdf: '生成 PDF',
  cancelling: '正在安全停止',
  cancelled: '已取消',
  completed: '已完成',
  failed: '失败',
};

const sampleStatusLabelMap: Record<string, string> = {
  pending: '等待中',
  running: '运行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
};

function formatDateTime(value?: null | string): string {
  if (!value) return '-';
  const parsed = dayjs(value);
  return parsed.isValid() ? parsed.format('YYYY-MM-DD HH:mm:ss') : value;
}

const durationText = computed(() => {
  if (!job.value?.created_time || !job.value?.completed_at) return '';
  const start = dayjs(job.value.created_time);
  const end = dayjs(job.value.completed_at);
  if (!start.isValid() || !end.isValid()) return '';
  const seconds = Math.max(0, end.diff(start, 'second'));
  if (seconds < 60) return `${seconds} 秒`;
  const mins = Math.floor(seconds / 60);
  const remSec = seconds % 60;
  if (mins < 60) return remSec > 0 ? `${mins} 分 ${remSec} 秒` : `${mins} 分钟`;
  const hours = Math.floor(mins / 60);
  const remMin = mins % 60;
  return remMin > 0 ? `${hours} 小时 ${remMin} 分` : `${hours} 小时`;
});

const omicsGroupSummary = computed(() => {
  if (!job.value || job.value.project_type === 'single_cell_qc') return '';
  const nCase = Number(job.value.n_case ?? 0);
  const nControl = Number(job.value.n_control ?? 0);
  const total = nCase + nControl;
  return `${job.value.case_name || '-'}(${nCase}) vs ${job.value.control_name || '-'}(${nControl}) · ${total}例`;
});

const singleCellProgressPct = computed(() => {
  const qc = job.value?.single_cell_qc;
  if (!qc || !qc.total_samples) return 0;
  return Math.min(
    100,
    Math.round((qc.completed_samples / qc.total_samples) * 100),
  );
});

const hasRemark = computed(() => Boolean(job.value?.remark?.trim()));

const stopPolling = () => {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
};

const startPolling = () => {
  stopPolling();
  timer = setInterval(() => {
    if (
      job.value?.status === 'cancelled' ||
      job.value?.status === 'completed' ||
      job.value?.status === 'failed'
    ) {
      stopPolling();
      return;
    }
    void fetchJob(false).catch((error) => {
      console.error('Report status polling failed:', error);
    });
  }, 5000);
};

const buildPreviewHtml = (html: string) => {
  const baseTag = `<base href="${reportBaseUrl.value}">`;
  if (html.includes('<head>')) {
    return html.replace('<head>', `<head>${baseTag}`);
  }
  return `${baseTag}${html}`;
};

const resetPreview = () => {
  previewError.value = '';
  rawReportHtml.value = '';
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = '';
  }
};

const loadReportPreview = async () => {
  if (!job.value || job.value.status !== 'completed') {
    resetPreview();
    return;
  }
  resetPreview();
  previewLoading.value = true;
  try {
    const html = await getReportHtmlApi(job.value.id);
    rawReportHtml.value = html;
    const reportBlob = new Blob([buildPreviewHtml(html)], {
      type: 'text/html;charset=utf-8',
    });
    previewUrl.value = URL.createObjectURL(reportBlob);
  } catch (error: any) {
    previewError.value = error?.message || error?.msg || '报告预览加载失败';
    message.error(previewError.value);
  } finally {
    previewLoading.value = false;
  }
};

const fetchJob = async (showLoading = true) => {
  if (showLoading) loading.value = true;
  try {
    job.value = await getReportJobApi(jobId.value);
    const tabName =
      job.value.project_name || job.value.project_id || String(job.value.id);
    setTabTitle(`查看报告 - ${tabName}`);
    if (['cancelling', 'pending', 'running'].includes(job.value.status)) {
      resetPreview();
      startPolling();
    } else {
      stopPolling();
      await loadReportPreview();
    }
  } finally {
    if (showLoading) loading.value = false;
  }
};

const openReport = () => {
  if (!previewUrl.value) {
    message.warning('报告内容尚未加载完成');
    return;
  }
  const reportWindow = window.open('', '_blank');
  if (!reportWindow) {
    message.warning('浏览器拦截了新窗口，请允许弹窗后重试');
    return;
  }
  const escapedTitle = (
    job.value?.project_name ||
    job.value?.project_id ||
    '报告预览'
  )
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;');
  const escapedSrc = previewUrl.value
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;');
  reportWindow.document.open();
  reportWindow.document.write(
    `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapedTitle}</title><style>html,body,iframe{margin:0;padding:0;width:100%;height:100%;border:0;}</style></head><body><iframe src="${escapedSrc}" sandbox="allow-scripts allow-downloads"></iframe></body></html>`,
  );
  reportWindow.document.close();
};

const downloadReport = () => {
  if (!rawReportHtml.value) {
    message.warning('报告内容尚未加载完成');
    return;
  }
  const rawBlob = new Blob([rawReportHtml.value], {
    type: 'text/html;charset=utf-8',
  });
  const projectId = job.value?.project_id || jobId.value;
  triggerBlobDownload(rawBlob, `report-${projectId}.html`);
};

const parseFilenameFromHeader = (
  contentDisposition: string | undefined,
  fallback: string,
) => {
  if (!contentDisposition) return fallback;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      // ignore malformed URI sequence
    }
  }
  const plainMatch = /filename="?([^";]+)"?/i.exec(contentDisposition);
  if (plainMatch?.[1]) {
    return plainMatch[1].trim();
  }
  return fallback;
};

const downloadPdfReport = async () => {
  if (!job.value || job.value.status !== 'completed') {
    message.warning('报告内容尚未加载完成');
    return;
  }
  message.loading({ content: '正在下载 PDF...', key: 'download-report-pdf' });
  try {
    const response = await downloadReportPdfResponseApi(job.value.id);
    const blob =
      response.data instanceof Blob ? response.data : new Blob([response.data]);
    const projectId = job.value.project_id || job.value.id;
    const fallbackName = job.value.single_cell_qc
      ? `${job.value.single_cell_qc.report_title}-${job.value.single_cell_qc.report_no}.pdf`
      : `report-${projectId}.pdf`;
    const disposition =
      response.headers?.['content-disposition'] ||
      response.headers?.['Content-Disposition'];
    triggerBlobDownload(blob, parseFilenameFromHeader(disposition, fallbackName));
    message.success({ content: 'PDF 下载已开始', key: 'download-report-pdf' });
  } catch (error: any) {
    message.error({
      content: error?.message || error?.msg || 'PDF 下载失败',
      key: 'download-report-pdf',
    });
  }
};

const retryJob = async () => {
  if (!job.value) return;
  retrying.value = true;
  try {
    await retryReportJobApi(job.value.id);
    message.success('已重新提交报告任务');
    await fetchJob();
  } catch (error: any) {
    message.error(error?.message || error?.msg || '重新提交任务失败');
  } finally {
    retrying.value = false;
  }
};

const confirmCancelJob = () => {
  if (!job.value || !['pending', 'running'].includes(job.value.status)) return;
  const isRunning = job.value.status === 'running';
  const isSingleCellQc = job.value.project_type === 'single_cell_qc';
  Modal.confirm({
    title: isRunning ? '终止正在运行的任务？' : '取消等待中的任务？',
    content: isRunning
      ? isSingleCellQc
        ? '系统将安全停止当前单细胞质控进程。已完成样本的质控结果会保留，稍后可重新生成。'
        : '系统将安全停止当前报告生成进程，之后可重新生成或删除。'
      : '取消后该任务不会开始执行，之后可以重新生成或删除。',
    okText: isRunning ? '确认终止' : '确认取消',
    cancelText: '返回',
    okButtonProps: { danger: isRunning },
    async onOk() {
      if (!job.value) return;
      cancelling.value = true;
      try {
        await cancelReportJobApi(job.value.id);
        message.success(isRunning ? '已提交终止请求' : '任务已取消');
        await fetchJob(false);
      } catch (error: any) {
        message.error(error?.message || error?.msg || '取消任务失败');
        throw error;
      } finally {
        cancelling.value = false;
      }
    },
  });
};

const confirmDeleteJob = () => {
  if (!job.value) return;
  const currentJob = job.value;
  Modal.confirm({
    title: '删除报告任务？',
    content: `将永久删除“${currentJob.project_name || currentJob.project_id}”的任务记录和报告文件，此操作无法撤销。`,
    okText: '确认删除',
    cancelText: '取消',
    okButtonProps: { danger: true },
    async onOk() {
      deleting.value = true;
      try {
        await deleteReportJobApi(currentJob.id);
        message.success('删除成功');
        stopPolling();
        await router.replace('/mock-report');
      } catch (error: any) {
        message.error(error?.message || error?.msg || '删除任务失败');
        throw error;
      } finally {
        deleting.value = false;
      }
    },
  });
};

const backToList = () => {
  if (window.history.state?.back) {
    router.back();
    return;
  }
  router.replace('/mock-report');
};

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && isFullscreen.value) {
    isFullscreen.value = false;
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown);
  void fetchJob().catch((error) => {
    console.error('Load report job failed:', error);
  });
});

onActivated(() => {
  if (
    job.value &&
    ['cancelling', 'pending', 'running'].includes(job.value.status)
  ) {
    void fetchJob(false).catch(() => {});
  }
});

onDeactivated(() => {
  stopPolling();
  isFullscreen.value = false;
});

watch(jobId, (nextId, prevId) => {
  if (nextId && nextId !== prevId) {
    stopPolling();
    resetPreview();
    isFullscreen.value = false;
    detailsExpanded.value = true;
    void fetchJob().catch((error) => {
      console.error('Reload report job failed:', error);
    });
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown);
  stopPolling();
  resetPreview();
});
</script>

<template>
  <Page content-class="report-detail-page">
    <Spin :spinning="loading" class="detail-spin">
      <div v-if="job" class="detail-shell">
        <!-- Row 1: Single-line Swiss Precision Toolbar -->
        <header class="detail-toolbar">
          <div class="toolbar-left">
            <Button size="small" class="toolbar-btn" @click="backToList">
              <ArrowLeft :size="14" />
              返回
            </Button>
            <span class="toolbar-divider" aria-hidden="true"></span>
            <h1 class="toolbar-title" :title="job.project_name">
              {{ job.project_name }}
            </h1>
            <span class="toolbar-code">{{ job.project_id }}</span>
            <Tag :color="statusColorMap[job.status]" class="toolbar-status">
              {{ statusLabelMap[job.status] || job.status }}
            </Tag>
          </div>

          <div class="toolbar-right">
            <template v-if="job.status === 'completed'">
              <Button
                type="primary"
                size="small"
                class="toolbar-btn toolbar-btn--primary"
                @click="downloadPdfReport"
              >
                <Download :size="13" />
                下载 PDF
              </Button>
              <Button
                v-if="job.project_type !== 'single_cell_qc'"
                size="small"
                class="toolbar-btn"
                @click="downloadReport"
              >
                <FileText :size="13" />
                下载 HTML
              </Button>
              <Button size="small" class="toolbar-btn" @click="openReport">
                <ExternalLink :size="13" />
                新窗口打开
              </Button>
              <Button
                size="small"
                class="toolbar-btn"
                @click="isFullscreen = !isFullscreen"
              >
                <Maximize2 :size="13" />
                全屏
              </Button>
            </template>

            <Button
              v-if="job.status === 'failed' || job.status === 'cancelled'"
              type="primary"
              size="small"
              class="toolbar-btn toolbar-btn--primary"
              :loading="retrying"
              @click="retryJob"
            >
              <RotateCcw :size="13" />
              重新生成
            </Button>
            <Button
              v-if="job.status === 'pending' || job.status === 'running'"
              size="small"
              class="toolbar-btn"
              :danger="job.status === 'running'"
              :loading="cancelling"
              @click="confirmCancelJob"
            >
              {{ job.status === 'running' ? '终止运行' : '取消任务' }}
            </Button>
            <Button
              v-if="job.status === 'cancelling'"
              size="small"
              class="toolbar-btn"
              disabled
              loading
            >
              正在终止
            </Button>

            <span class="toolbar-divider" aria-hidden="true"></span>
            <Button
              size="small"
              class="toolbar-btn"
              title="刷新状态"
              @click="fetchJob()"
            >
              <RefreshCw :size="13" />
              刷新
            </Button>
            <Button
              v-if="['cancelled', 'completed', 'failed'].includes(job.status)"
              size="small"
              danger
              class="toolbar-btn toolbar-btn--danger"
              :loading="deleting"
              @click="confirmDeleteJob"
            >
              <Trash2 :size="13" />
              删除
            </Button>
          </div>
        </header>

        <!-- Row 2: Compact High-Density Metadata Strip + Collapsible Details -->
        <section class="meta-panel">
          <div class="meta-strip">
            <div class="meta-items">
              <div class="meta-cell">
                <span class="meta-label">项目类型</span>
                <strong class="meta-value">
                  {{ projectTypeLabelMap[job.project_type] || job.project_type }}
                </strong>
              </div>
              <div class="meta-cell">
                <span class="meta-label">委托单位</span>
                <strong class="meta-value" :title="job.client_org || '-'">
                  {{ job.client_org || '-' }}
                </strong>
              </div>
              <div class="meta-cell">
                <span class="meta-label">委托人</span>
                <strong class="meta-value">{{ job.client_name || '-' }}</strong>
              </div>
              <div
                v-if="job.project_type !== 'single_cell_qc'"
                class="meta-cell"
              >
                <span class="meta-label">样本分组</span>
                <strong class="meta-value is-mono">{{ omicsGroupSummary }}</strong>
              </div>
              <div v-if="job.single_cell_qc" class="meta-cell">
                <span class="meta-label">物种 / 平台</span>
                <strong class="meta-value">
                  {{ job.single_cell_qc.species }} · {{ job.single_cell_qc.platform }}
                </strong>
              </div>
              <div class="meta-cell">
                <span class="meta-label">报告日期</span>
                <strong class="meta-value is-mono">{{ job.report_date || '-' }}</strong>
              </div>
              <div v-if="durationText" class="meta-cell">
                <span class="meta-label">耗时</span>
                <strong class="meta-value is-mono">{{ durationText }}</strong>
              </div>
            </div>

            <button
              type="button"
              class="meta-toggle"
              @click="detailsExpanded = !detailsExpanded"
            >
              <span>{{ detailsExpanded ? '收起详情' : '详情与备注' }}</span>
              <span v-if="hasRemark && !detailsExpanded" class="remark-dot"></span>
              <ChevronUp v-if="detailsExpanded" :size="13" />
              <ChevronDown v-else :size="13" />
            </button>
          </div>

          <div v-if="detailsExpanded" class="meta-drawer">
            <div class="meta-drawer__grid">
              <div>
                <span class="meta-label">创建时间</span>
                <span class="meta-value is-mono">
                  {{ formatDateTime(job.created_time) }}
                </span>
              </div>
              <div>
                <span class="meta-label">完成时间</span>
                <span class="meta-value is-mono">
                  {{ formatDateTime(job.completed_at) }}
                </span>
              </div>
              <div class="meta-drawer__remark">
                <span class="meta-label">备注</span>
                <span class="meta-value">{{ job.remark?.trim() || '无备注' }}</span>
              </div>
            </div>
          </div>

          <div v-if="job.single_cell_qc" class="sc-qc-strip">
            <div class="sc-qc-strip__summary">
              <span>
                <span class="meta-label">报告编号</span>
                <strong class="meta-value is-mono ml-1.5">
                  {{ job.single_cell_qc.report_no }}
                </strong>
              </span>
              <span>
                <span class="meta-label">当前阶段</span>
                <strong class="meta-value ml-1.5">
                  {{
                    stageLabelMap[job.single_cell_qc.stage] ||
                    job.single_cell_qc.stage
                  }}
                </strong>
              </span>
              <span class="sc-qc-progress">
                <span class="meta-label">样本进度</span>
                <span class="sc-qc-bar" aria-hidden="true">
                  <span
                    class="sc-qc-bar__fill"
                    :style="{ width: `${singleCellProgressPct}%` }"
                  ></span>
                </span>
                <strong class="meta-value is-mono">
                  {{ job.single_cell_qc.completed_samples }} /
                  {{ job.single_cell_qc.total_samples }}
                </strong>
              </span>
              <span v-if="job.single_cell_qc.current_sample">
                <span class="meta-label">当前样本</span>
                <strong class="meta-value is-mono ml-1.5">
                  {{ job.single_cell_qc.current_sample }}
                </strong>
              </span>
            </div>

            <div
              v-if="job.single_cell_qc.samples?.length"
              class="sc-qc-samples"
            >
              <Tooltip
                v-for="sample in job.single_cell_qc.samples"
                :key="sample.sample_id"
                :title="sample.error_message || undefined"
              >
                <Tag
                  :color="
                    sample.status === 'completed'
                      ? 'success'
                      : sample.status === 'failed'
                        ? 'error'
                        : sample.status === 'running'
                          ? 'processing'
                          : 'default'
                  "
                >
                  {{ sample.sample_id }} ·
                  {{ sampleStatusLabelMap[sample.status] || sample.status }}
                  <span v-if="sample.error_message">
                    （{{ sample.error_message }}）
                  </span>
                </Tag>
              </Tooltip>
            </div>
          </div>
        </section>

        <!-- Row 3a: Non-completed Status Panel -->
        <section v-if="job.status !== 'completed'" class="status-panel">
          <Alert
            v-if="job.status === 'running'"
            type="info"
            show-icon
            message="报告正在生成，请稍后刷新或等待自动更新。"
          />
          <Alert
            v-if="job.status === 'pending'"
            type="warning"
            show-icon
            message="报告任务正在等待执行。"
          />
          <Alert
            v-if="job.status === 'cancelling'"
            type="warning"
            show-icon
            message="正在安全停止分析进程，请稍候。停止完成后可重新生成或删除任务。"
          />
          <Alert
            v-if="job.status === 'cancelled'"
            type="info"
            show-icon
            :message="
              job.project_type === 'single_cell_qc'
                ? '任务已取消。已完成的单细胞样本质控结果会在重新生成时复用。'
                : '任务已取消，可点击上方「重新生成」重新提交或删除该记录。'
            "
          />
          <Alert
            v-if="job.status === 'failed'"
            type="error"
            show-icon
            :message="job.error_message || '报告生成失败'"
          />
        </section>

        <!-- Row 3b: Full-Viewport Adaptive Report Reader -->
        <section
          v-if="job.status === 'completed'"
          class="viewer-shell"
          :class="{ 'is-fullscreen': isFullscreen }"
        >
          <div v-if="isFullscreen" class="fullscreen-bar">
            <div class="fullscreen-bar__left">
              <strong>{{ job.project_name }}</strong>
              <span class="toolbar-code">{{ job.project_id }}</span>
            </div>
            <div class="fullscreen-bar__right">
              <Button
                type="primary"
                size="small"
                class="toolbar-btn toolbar-btn--primary"
                @click="downloadPdfReport"
              >
                <Download :size="13" />
                下载 PDF
              </Button>
              <Button size="small" class="toolbar-btn" @click="openReport">
                <ExternalLink :size="13" />
                新窗口打开
              </Button>
              <Button
                size="small"
                class="toolbar-btn"
                @click="isFullscreen = false"
              >
                <Minimize2 :size="13" />
                退出全屏
              </Button>
            </div>
          </div>

          <Alert
            v-if="previewError"
            class="m-3"
            type="error"
            show-icon
            :message="previewError"
          />
          <Spin :spinning="previewLoading" class="viewer-spin">
            <iframe
              :src="previewUrl"
              sandbox="allow-scripts allow-downloads"
              class="report-iframe"
            ></iframe>
          </Spin>
        </section>
      </div>
      <div v-else class="empty-panel">
        <Empty description="未找到报告任务" />
      </div>
    </Spin>
  </Page>
</template>

<style scoped>
:deep(.report-detail-page) {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 88px);
  min-height: 640px;
  padding: 10px 14px 12px;
  background: var(--swiss-canvas, #eaeae7);
}

.detail-spin {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

:deep(.detail-spin > .ant-spin-container) {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.detail-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
}

/* ==================== Top Precision Toolbar ==================== */
.detail-toolbar {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  min-height: 46px;
  padding: 7px 12px;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.toolbar-left {
  display: flex;
  flex: 1 1 320px;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.toolbar-right {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.toolbar-divider {
  width: 1px;
  height: 16px;
  background: #d4d4ce;
}

.toolbar-title {
  margin: 0;
  overflow: hidden;
  font-size: 14.5px;
  font-weight: 700;
  line-height: 20px;
  color: #121212;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.toolbar-code {
  flex: 0 0 auto;
  padding: 2px 7px;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  color: #52524e;
  background: #f7f7f5;
  border: 1px solid #dfdfd9;
  border-radius: 2px;
}

.toolbar-status {
  flex: 0 0 auto;
  margin-inline-end: 0;
  border-radius: 2px;
}

.toolbar-btn {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  color: #121212;
  background: #ffffff;
  border-color: #c8c8c2;
  border-radius: 2px;
}

.toolbar-btn:hover {
  color: #ea580c;
  border-color: #ea580c;
}

.toolbar-btn--primary {
  font-weight: 600;
  color: #ffffff;
  background: #ea580c;
  border-color: #ea580c;
}

.toolbar-btn--primary:hover {
  color: #ffffff;
  background: #c2410c;
  border-color: #c2410c;
}

.toolbar-btn--danger {
  color: #b91c1c;
  border-color: #e5c6c6;
}

.toolbar-btn--danger:hover {
  color: #ffffff;
  background: #dc2626;
  border-color: #dc2626;
}

/* ==================== Compact Metadata Strip ==================== */
.meta-panel {
  flex: 0 0 auto;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.meta-strip {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  padding: 7px 12px;
}

.meta-items {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  gap: 6px 18px;
  align-items: center;
  min-width: 0;
}

.meta-cell {
  display: inline-flex;
  gap: 6px;
  align-items: baseline;
  max-width: 320px;
  font-size: 12px;
  line-height: 20px;
}

.meta-label {
  flex: 0 0 auto;
  font-size: 11.5px;
  color: #787872;
}

.meta-value {
  overflow: hidden;
  font-size: 12px;
  font-weight: 600;
  color: #121212;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meta-value.is-mono {
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}

.meta-toggle {
  display: inline-flex;
  flex: 0 0 auto;
  gap: 5px;
  align-items: center;
  height: 24px;
  padding: 0 8px;
  font-size: 11.5px;
  font-weight: 500;
  color: #52524e;
  cursor: pointer;
  background: #f7f7f5;
  border: 1px solid #d4d4ce;
  border-radius: 2px;
}

.meta-toggle:hover {
  color: #ea580c;
  background: #fff7f2;
  border-color: #fdba74;
}

.remark-dot {
  width: 6px;
  height: 6px;
  background: #ea580c;
  border-radius: 50%;
}

.meta-drawer {
  padding: 9px 12px;
  background: #f7f7f5;
  border-top: 1px solid #e5e5df;
}

.meta-drawer__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 260px)) minmax(0, 1fr);
  gap: 8px 20px;
  align-items: baseline;
}

.meta-drawer__grid > div {
  display: flex;
  gap: 8px;
  align-items: baseline;
  min-width: 0;
}

.meta-drawer__remark .meta-value {
  white-space: normal;
  word-break: break-word;
}

/* ==================== Single-Cell QC Progress Strip ==================== */
.sc-qc-strip {
  padding: 9px 12px;
  background: #f7f7f5;
  border-top: 1px solid #e5e5df;
}

.sc-qc-strip__summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  align-items: center;
}

.sc-qc-progress {
  display: inline-flex;
  gap: 8px;
  align-items: center;
}

.sc-qc-bar {
  display: inline-block;
  width: 96px;
  height: 6px;
  overflow: hidden;
  background: #dfdfd9;
  border-radius: 1px;
}

.sc-qc-bar__fill {
  display: block;
  height: 100%;
  background: #ea580c;
  transition: width 240ms ease;
}

.sc-qc-samples {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

/* ==================== Non-Completed Status Area ==================== */
.status-panel {
  padding: 14px;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

/* ==================== Full-Viewport Report Reader ==================== */
.viewer-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 520px;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.viewer-shell.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 1000;
  min-height: 100vh;
  border: 0;
  border-radius: 0;
}

.fullscreen-bar {
  display: flex;
  flex: 0 0 auto;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  height: 44px;
  padding: 0 14px;
  background: #ffffff;
  border-top: 2px solid #ea580c;
  border-bottom: 1px solid #c8c8c2;
}

.fullscreen-bar__left,
.fullscreen-bar__right {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.fullscreen-bar__left strong {
  overflow: hidden;
  font-size: 13.5px;
  color: #121212;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.viewer-spin {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

:deep(.viewer-spin > .ant-spin-container) {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.report-iframe {
  flex: 1;
  width: 100%;
  height: 100%;
  min-height: 520px;
  border: 0;
}

.empty-panel {
  display: grid;
  flex: 1;
  place-items: center;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

@media (max-width: 960px) {
  :deep(.report-detail-page) {
    height: auto;
    min-height: calc(100vh - 88px);
  }

  .meta-drawer__grid {
    grid-template-columns: 1fr;
  }

  .report-iframe {
    height: 760px;
  }
}
</style>
