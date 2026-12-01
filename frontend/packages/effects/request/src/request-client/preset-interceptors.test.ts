import { describe, expect, it } from 'vitest';

import { defaultResponseInterceptor } from './preset-interceptors';

const decode = defaultResponseInterceptor({
  codeField: 'code', dataField: 'data', successCode: 200,
}).fulfilled!;

describe('binary response decoding', () => {
  it('returns successful file bodies without looking for a JSON code', () => {
    const blob = new Blob(['gene,cell'], { type: 'text/csv' });
    expect(decode({ status: 200, data: blob, config: { responseReturn: 'body' } } as any)).toBe(blob);
  });

  it('still rejects failed HTTP downloads', () => {
    expect(() => decode({ status: 403, data: new Blob(['denied']), config: { responseReturn: 'body' } } as any)).toThrow();
  });
});
