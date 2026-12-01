import { describe, expect, it, vi } from 'vitest';

import { streamPipelineEventsApi } from './sc-pipeline';

const requestSSE = vi.hoisted(() => vi.fn());
vi.mock('#/api/request', () => ({ requestClient: { requestSSE } }));

describe('pipeline event ordering', () => {
  it('waits for the preceding result fetch before applying the next event and ending', async () => {
    const events: string[] = [];
    let release: () => void = () => {};
    const first = new Promise<void>((resolve) => { release = resolve; });
    requestSSE.mockImplementation(async (_url, _data, callbacks) => {
      callbacks.onMessage('event: pipeline\ndata: {"index":1}\n\nevent: pipeline\ndata: {"index":2}\n\n');
      callbacks.onEnd();
    });
    const stream = streamPipelineEventsApi(7, {
      onPipeline: async ({ index }) => {
        events.push(`start-${index}`);
        if (index === 1) await first;
        events.push(`end-${index}`);
      },
      onEnd: () => { events.push('closed'); },
    });
    await Promise.resolve();
    expect(events).toEqual(['start-1']);
    release();
    await stream;
    expect(events).toEqual(['start-1', 'end-1', 'start-2', 'end-2', 'closed']);
  });
});
