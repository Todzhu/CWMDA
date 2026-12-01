import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  loadImage: vi.fn(),
  loadFiles: vi.fn(),
  downloadFile: vi.fn(),
  createObjectURL: vi.fn(),
  revokeObjectURL: vi.fn(),
}));
vi.mock('#/api/sc-pipeline', () => ({
  getPipelineResultImageApi: mocks.loadImage,
  getPipelineResultFileApi: vi.fn(),
  listPipelineResultFilesApi: mocks.loadFiles,
}));
vi.mock('../composables/downloadPipelineFile', () => ({ downloadPipelineFile: mocks.downloadFile }));
vi.mock('../composables/useReportDownload', () => ({
  useReportDownload: () => ({ downloadReportResults: vi.fn(), reportDownloadLoading: false }),
}));
vi.mock('@vben/plugins/echarts', () => ({
  EchartsUI: { template: '<div />' },
  useEcharts: () => ({ renderEcharts: vi.fn() }),
}));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  const overlay = { props: ['open'], template: '<div v-if="open" role="dialog"><slot /></div>' };
  return {
    Button: { template: '<button><slot /></button>' },
    Drawer: overlay,
    Empty: container,
    Input: container,
    Modal: overlay,
    Space: container,
    Spin: container,
    Table: {
      props: ['dataSource'],
      template: `<div><template v-for="record in dataSource" :key="record.key">
        <slot name="bodyCell" :column="{ key: 'action' }" :record="record" />
      </template></div>`,
    },
    Tag: container,
    message: { error: vi.fn(), warning: vi.fn() },
  };
});
import StepResultPanel from './StepResultPanel.vue';

const imageA = '/api/v1/sc-pipeline/42/files/qc-a.png';
const imageB = '/api/v1/sc-pipeline/42/files/qc-b.png';
const twoImages = { images: { 'QC violin': imageA, 'QC scatter': imageB } };
let wrapper: VueWrapper | undefined;

function pendingImage() {
  let resolve!: (blob: Blob) => void;
  const promise = new Promise<Blob>((done) => { resolve = done; });
  return { promise, resolve };
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubGlobal('URL', class extends URL {
    static override createObjectURL = mocks.createObjectURL;
    static override revokeObjectURL = mocks.revokeObjectURL;
  });
});
afterEach(() => {
  wrapper?.unmount();
  wrapper = undefined;
  vi.unstubAllGlobals();
});

describe('authenticated single-cell result images', () => {
  it('loads only the selected image through the API and reuses its Blob URL for preview', async () => {
    const pending = pendingImage();
    const blob = new Blob(['image-a'], { type: 'image/png' });
    mocks.loadImage.mockReturnValue(pending.promise);
    mocks.createObjectURL.mockReturnValue('blob:qc-a');
    wrapper = mount(StepResultPanel, { props: { pipelineId: 42, result: twoImages } });
    await flushPromises();
    expect(mocks.loadImage).toHaveBeenCalledTimes(1);
    expect(mocks.loadImage.mock.calls[0]?.[0]).toContain(imageA);
    expect(mocks.loadImage.mock.calls[0]?.[1].aborted).toBe(false);
    expect(wrapper.find('.result-image').exists()).toBe(false);

    pending.resolve(blob);
    await flushPromises();
    expect(mocks.createObjectURL).toHaveBeenCalledWith(blob);
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:qc-a');
    await wrapper.get('.result-image').trigger('click');
    expect(wrapper.get('[role="dialog"] img').attributes('src')).toBe('blob:qc-a');
    expect(mocks.loadImage).toHaveBeenCalledTimes(1);
    expect(mocks.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it('aborts a previous selection and ignores its response when it arrives late', async () => {
    const first = pendingImage();
    const second = pendingImage();
    mocks.loadImage.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    mocks.createObjectURL.mockReturnValue('blob:qc-b');
    wrapper = mount(StepResultPanel, { props: { pipelineId: 42, result: twoImages } });
    await flushPromises();
    const firstSignal = mocks.loadImage.mock.calls[0]?.[1] as AbortSignal;
    const options = wrapper.findAll('.result-select option');
    await wrapper.get('.result-select').setValue(options[1]!.element.getAttribute('value')!);
    expect(firstSignal.aborted).toBe(true);
    expect(mocks.loadImage.mock.calls[1]?.[0]).toContain(imageB);

    second.resolve(new Blob(['image-b']));
    await flushPromises();
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:qc-b');
    first.resolve(new Blob(['stale image-a']));
    await flushPromises();
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:qc-b');
    expect(mocks.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it('releases replaced image URLs and cancels a pending request on unmount', async () => {
    const replacement = pendingImage();
    mocks.loadImage.mockResolvedValueOnce(new Blob(['image-a'])).mockReturnValueOnce(replacement.promise);
    mocks.createObjectURL.mockReturnValue('blob:qc-a');
    wrapper = mount(StepResultPanel, { props: { pipelineId: 42, result: { images: { QC: imageA } } } });
    await flushPromises();
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:qc-a');
    await wrapper.setProps({ result: { images: { QC: imageB } } });
    expect(mocks.revokeObjectURL).toHaveBeenCalledWith('blob:qc-a');
    expect(wrapper.find('.result-image').exists()).toBe(false);
    const replacementSignal = mocks.loadImage.mock.calls[1]?.[1] as AbortSignal;
    wrapper.unmount();
    wrapper = undefined;
    expect(replacementSignal.aborted).toBe(true);
    replacement.resolve(new Blob(['late replacement']));
    await flushPromises();
    expect(mocks.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it('allows retrying a failed image load and releases the loaded URL on unmount', async () => {
    mocks.loadImage.mockRejectedValueOnce(new Error('temporary image error')).mockResolvedValueOnce(new Blob(['retry image']));
    mocks.createObjectURL.mockReturnValue('blob:retried');
    wrapper = mount(StepResultPanel, { props: { pipelineId: 42, result: { images: { QC: imageA } } } });
    await flushPromises();
    expect(wrapper.find('.result-image').exists()).toBe(false);
    const retry = wrapper.findAll('button').find((button) => button.text().includes('重试'));
    expect(retry).toBeDefined();
    await retry!.trigger('click');
    await flushPromises();
    expect(mocks.loadImage).toHaveBeenCalledTimes(2);
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:retried');
    wrapper.unmount();
    wrapper = undefined;
    expect(mocks.revokeObjectURL).toHaveBeenCalledWith('blob:retried');
  });

  it('does not re-fetch images when logs stream in without a new resultVersion', async () => {
    mocks.loadImage.mockResolvedValue(new Blob(['image-a']));
    mocks.createObjectURL.mockReturnValue('blob:stable-a');
    wrapper = mount(StepResultPanel, {
      props: {
        logs: ['step finished'],
        pipelineId: 42,
        result: { images: { QC: imageA } },
        resultVersion: 'v1',
      },
    });
    await flushPromises();
    expect(mocks.loadImage).toHaveBeenCalledTimes(1);

    await wrapper.setProps({ logs: ['step finished', 'extra heartbeat line'] });
    await flushPromises();
    expect(mocks.loadImage).toHaveBeenCalledTimes(1);
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:stable-a');

    await wrapper.setProps({ resultVersion: 'v2' });
    await flushPromises();
    expect(mocks.loadImage).toHaveBeenCalledTimes(2);
  });

  it('shows the running log console instead of stale images while loading (queued/running)', async () => {
    mocks.loadImage.mockResolvedValue(new Blob(['stale-image']));
    mocks.createObjectURL.mockReturnValue('blob:stale');
    wrapper = mount(StepResultPanel, {
      props: {
        loading: true,
        logs: ['排队等待空闲 worker...'],
        pipelineId: 42,
        result: { images: { QC: imageA } },
      },
    });
    await flushPromises();
    expect(mocks.loadImage).not.toHaveBeenCalled();
    expect(wrapper.find('.result-image').exists()).toBe(false);
    expect(wrapper.text()).toContain('排队等待空闲 worker...');
  });
});

describe('single-cell result file browser', () => {
  it('downloads report.rmd through the authenticated file helper', async () => {
    const url = '/api/v1/sc-pipeline/42/files/report.rmd';
    mocks.loadFiles.mockResolvedValue({ files: [{
      name: 'report.rmd', path: 'report.rmd', directory: '', kind: 'rmd',
      size: 12, modified_at: '', download_url: url, preview_url: null,
    }] });
    wrapper = mount(StepResultPanel, {
      props: {
        pipelineId: 42,
        stepType: 'report',
        result: { files: [{ name: 'report.html', path: '/api/v1/sc-pipeline/42/files/report.html', type: 'html' }] },
      },
    });
    const browse = wrapper.findAll('button').find((button) => button.text().includes('查看全部文件'));
    await browse!.trigger('click');
    await flushPromises();
    const download = wrapper.findAll('.file-browser-table button').find((button) => button.text().includes('下载'));
    expect(download?.attributes('href')).toBeUndefined();
    await download!.trigger('click');
    expect(mocks.downloadFile).toHaveBeenCalledWith(url, 'report.rmd');
  });
});
