import type { VueWrapper } from '@vue/test-utils';

import { mount } from '@vue/test-utils';
import { computed, defineComponent, h, nextTick, ref } from 'vue';

import { afterEach, describe, expect, it, vi } from 'vitest';

import DynamicForm from './DynamicForm.vue';

vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('./OfficeColorPicker.vue', () => ({
  default: { template: '<span />' },
}));
vi.mock('./PaletteSelect.vue', () => ({ default: { template: '<span />' } }));
vi.mock('antdv-next', () => {
  const control = {
    props: ['step', 'precision', 'value', 'disabled', 'loading'],
    template:
      '<span :data-step="step" :data-precision="precision" :data-value="value"><slot /></span>',
  };
  return {
    ...Object.fromEntries(
      ['Input', 'InputNumber', 'Select', 'Slider', 'Switch', 'Tooltip'].map(
        (name) => [name, control],
      ),
    ),
    Button: {
      props: ['disabled', 'loading'],
      template: '<button type="button" :disabled="disabled"><slot /></button>',
    },
  };
});

let wrapper: undefined | VueWrapper;
afterEach(() => wrapper?.unmount());

describe('dynamic form defaults', () => {
  it('does not overwrite explicit empty, zero, false or null parameter values', async () => {
    wrapper = mount(DynamicForm, {
      props: {
        modelValue: {
          celltype: '',
          threshold: 0,
          enabled: false,
          optional: null,
        },
        schema: {
          type: 'object',
          properties: {
            celltype: { type: 'string', default: 'T cell' },
            threshold: { type: 'number', default: 0.05 },
            enabled: { type: 'boolean', default: true },
            optional: { type: 'string', default: 'all' },
          },
        },
      },
    });
    await nextTick();
    expect(wrapper.emitted('update:modelValue')).toBeUndefined();
  });

  it('initializes missing parameters once and settles when metadata refreshes the schema', async () => {
    const metadataReady = ref(false);
    const values = ref<Record<string, unknown>>({});
    const updates: Record<string, unknown>[] = [];
    const schema = computed(() => ({
      type: 'object' as const,
      properties: {
        celltype_col: {
          type: 'string',
          default: '',
          widget: 'metadata_column_select',
        },
        celltype: {
          type: 'string',
          default: '',
          widget: 'metadata_value_select',
          depends_on: 'celltype_col',
          // The tool detail's metadata-dependent schema reads the form values.
          enum:
            metadataReady.value && values.value.celltype_col ? ['T cell'] : [],
        },
        threshold: { type: 'number', default: 0 },
        enabled: { type: 'boolean', default: false },
        optional: { type: 'string', default: null },
      },
    }));
    wrapper = mount(
      defineComponent({
        setup: () => () =>
          h(DynamicForm, {
            schema: schema.value,
            modelValue: values.value,
            'onUpdate:modelValue': (next) => {
              updates.push(next);
              // Bound a broken feedback loop so the regression fails without hanging Vitest.
              if (updates.length < 6) values.value = next;
            },
          }),
      }),
    );
    await nextTick();
    expect(updates).toHaveLength(1);
    expect(values.value).toEqual({
      celltype_col: '',
      celltype: '',
      threshold: 0,
      enabled: false,
      optional: null,
    });

    metadataReady.value = true;
    await nextTick();
    expect(updates).toHaveLength(1);

    values.value = { ...values.value, celltype_col: 'cluster' };
    await nextTick();
    expect(updates).toHaveLength(1);
    expect(values.value.celltype_col).toBe('cluster');
    expect(schema.value.properties.celltype.enum).toEqual(['T cell']);
  });

  it('uses step=1 for integer sliders, preserves cleared empty text, and shows submit on empty schema', async () => {
    wrapper = mount(DynamicForm, {
      props: {
        modelValue: { label: '', top_n: 10 },
        schema: {
          type: 'object',
          properties: {
            top_n: { type: 'integer', default: 10, minimum: 1, maximum: 50 },
            label: { type: 'string', default: 'Default Title' },
          },
        },
      },
    });
    await nextTick();

    const slider = wrapper.get('.slider');
    expect(slider.attributes('data-step')).toBe('1');
    const textInput = wrapper.get('.text-input');
    expect(textInput.attributes('data-value')).toBe('');

    wrapper.unmount();

    wrapper = mount(DynamicForm, {
      props: {
        modelValue: {},
        schema: null,
      },
    });
    const submitBtn = wrapper.get('.form-actions .submit-btn');
    expect(submitBtn.text()).toContain('开始分析');
    await submitBtn.trigger('click');
    expect(wrapper.emitted('submit')).toHaveLength(1);
  });

  it('infers clean slider steps for floats, marks modified fields, and supports group collapse/reset', async () => {
    const schema = {
      type: 'object' as const,
      properties: {
        celltype: { type: 'string', title: '细胞类型列', group: '核心参数', required: true, default: 'celltype' },
        group: { type: 'string', title: '分组列', group: '核心参数', required: true, default: 'group' },
        show_value: { type: 'boolean', title: '显示数值', group: '可视化设置', default: true },
        text_size: { type: 'number', title: '文字大小', group: '可视化设置', minimum: 1, maximum: 10, default: 3 },
        x_angle: { type: 'number', title: 'X轴标签角度', group: '坐标轴设置', minimum: 0, maximum: 90, default: 45 },
        border_width: { type: 'number', title: '边框宽度', group: '边框设置', minimum: 0, maximum: 2, default: 0.5 },
        legend_title: { type: 'string', title: '图例标题', group: '图例设置', default: 'Roe' },
        dpi: { type: 'integer', title: '分辨率', group: '输出设置', minimum: 72, maximum: 600, default: 300 },
      },
    };

    wrapper = mount(DynamicForm, {
      props: {
        collapsible: true,
        modelValue: {
          border_width: 1,
          celltype: 'celltype',
          dpi: 300,
          group: 'group',
          legend_title: 'Roe',
          show_value: false,
          text_size: 3,
          x_angle: 45,
        },
        schema,
        stickyFooter: true,
      },
    });
    await nextTick();

    // Switch uses compact inline card class
    expect(wrapper.find('.param-item.is-switch').exists()).toBe(true);

    // Smart slider step inference avoids 0.01 on large float ranges
    const sliders = wrapper.findAll('.slider');
    expect(sliders[0]!.attributes('data-step')).toBe('0.5'); // text_size (1..10)
    expect(sliders[1]!.attributes('data-step')).toBe('1'); // x_angle (0..90)
    expect(sliders[2]!.attributes('data-step')).toBe('0.01'); // border_width (0..2)

    // Primary groups open, secondary groups collapsed by default
    const groups = wrapper.findAll('.param-group');
    expect(groups[0]!.classes()).not.toContain('is-collapsed'); // 核心参数
    expect(groups[1]!.classes()).not.toContain('is-collapsed'); // 可视化设置
    expect(groups[2]!.classes()).toContain('is-collapsed'); // 坐标轴设置
    expect(groups[3]!.classes()).toContain('is-collapsed'); // 边框设置

    // Modified count reflects 2 changed fields (show_value, border_width)
    expect(wrapper.findAll('.modified-dot')).toHaveLength(2);
    expect(wrapper.get('.secondary-action-btn').text()).toContain('重置 (2)');

    // Clicking per-group reset on 边框设置 restores only border_width -> 0.5
    const groupResetBtns = groups[3]!.findAll('.group-reset-btn');
    expect(groupResetBtns).toHaveLength(1);
    await groupResetBtns[0]!.trigger('click');
    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted?.at(-1)?.[0]).toMatchObject({
      border_width: 0.5,
      show_value: false,
    });
  });
});
