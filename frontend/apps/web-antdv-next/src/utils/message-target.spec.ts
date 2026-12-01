import { describe, expect, it } from 'vitest';

import { getMessageTarget, getUnifiedTaskTarget } from './route-helpers';

describe('notification destinations', () => {
  it('resolves overlapping identifiers by business type', () => {
    expect(getMessageTarget({ relatedId: 7, relatedType: 'report' })).toEqual({
      name: 'MockReportDetail', params: { id: 7 },
    });
    expect(getMessageTarget({ relatedId: 7, relatedType: 'sc_pipeline' })).toEqual({
      name: 'ScPipelineDetail', params: { id: 7 },
    });
    expect(getMessageTarget({ relatedId: 7, relatedType: 'cloud_tool' })).toEqual({
      name: 'TaskDetail', params: { taskId: 7 },
    });
  });

  it('resolves unified task targets including scPipeline pageKey', () => {
    expect(getUnifiedTaskTarget({ domain: 'cloud_tool', id: 12 })).toEqual({
      name: 'TaskDetail',
      params: { taskId: 12 },
    });
    expect(getUnifiedTaskTarget({ domain: 'report', id: 19 })).toEqual({
      name: 'MockReportDetail',
      params: { id: 19 },
    });
    expect(getUnifiedTaskTarget({ domain: 'sc_pipeline', id: 42 })).toEqual({
      name: 'ScPipelineDetail',
      params: { id: '42' },
      query: { pageKey: 'sc-pipeline-42' },
    });
  });

  it('keeps historical messages readable when their destination is ambiguous', () => {
    expect(getMessageTarget({ relatedId: 7 })).toBeUndefined();
    expect(getMessageTarget({ relatedType: 'report' })).toBeUndefined();
  });
});
