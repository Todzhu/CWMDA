import { describe, expect, it, vi } from 'vitest';

vi.mock('#/api/request', () => ({
  fetchAuthenticatedStream: vi.fn(),
}));

import { readTableFilePreview } from './table-file-preview';

function chunks(parts: Uint8Array[]) {
  const cancel = vi.fn();
  let reads = 0;
  const stream = new ReadableStream<Uint8Array>({
    pull(controller) {
      const part = parts[reads++];
      if (part) controller.enqueue(part);
      else controller.close();
    },
    cancel,
  });
  return { stream, cancel, reads: () => reads };
}
const encode = (text: string) => new TextEncoder().encode(text);

describe('bounded table-file previews', () => {
  it('does not mistake a text column named PK for a ZIP workbook', async () => {
    const preview = await readTableFilePreview(
      chunks([encode('PK\tvalue\nx\t1\n')]).stream,
    );
    expect(preview?.headers).toEqual(['PK', 'value']);
  });
  it('recognizes the historical TSV .xls contents and preserves the empty row-name header', async () => {
    const preview = await readTableFilePreview(
      chunks([
        encode(
          '\tsample\tgroup\tcelltype\r\ncell1\tcontrol1\tcontrol\tMacrophages\r\n',
        ),
      ]).stream,
    );
    expect(preview?.headers).toEqual(['', 'sample', 'group', 'celltype']);
    expect(preview?.rows).toEqual([
      ['cell1', 'control1', 'control', 'Macrophages'],
    ]);
    expect(preview?.truncated).toBe(false);
  });

  it('stops after 1000 preview rows and cancels the remaining download', async () => {
    const first = encode(
      `gene,value\n${Array.from(
        { length: 1001 },
        (_, i) => `g${i},${i}\n`,
      ).join('')}`,
    );
    const source = chunks([
      first,
      ...Array.from({ length: 100 }, () => encode('more,rows\n')),
    ]);
    const preview = await readTableFilePreview(source.stream);
    expect(preview?.rows).toHaveLength(1000);
    expect(preview?.truncated).toBe(true);
    expect(source.reads()).toBeLessThan(4);
    expect(source.cancel).toHaveBeenCalledOnce();
  });

  it('handles UTF-8 characters, quoted tabs and multiline fields split across chunks', async () => {
    const bytes = encode('基因\tnote\n甲\t"first\tpart\nsecond"\n');
    const source = chunks(
      Array.from(bytes, (value) => new Uint8Array([value])),
    );
    const preview = await readTableFilePreview(source.stream);
    expect(preview?.headers).toEqual(['基因', 'note']);
    expect(preview?.rows).toEqual([['甲', 'first\tpart\nsecond']]);
  });

  it.each([
    [80, 75, 3, 4, 0, 0, 0, 0],
    [208, 207, 17, 224, 161, 177, 26, 225],
  ])(
    'keeps actual Excel workbook bytes out of the text parser',
    async (...bytes) => {
      const source = chunks(bytes.map((value) => new Uint8Array([value])));
      expect(await readTableFilePreview(source.stream)).toBeNull();
    },
  );

  it('does not label an incomplete small file as a valid table', async () => {
    await expect(
      readTableFilePreview(chunks([encode('gene,value\n"unclosed,1')]).stream),
    ).rejects.toThrow('未闭合');
  });

  it('bounds very long inputs without rendering a partial last record', async () => {
    const source = chunks([
      encode(`gene,value\na,1\n${'b,'.padEnd(3 * 1024 * 1024, 'x')}`),
    ]);
    const preview = await readTableFilePreview(source.stream);
    expect(preview?.rows).toEqual([['a', '1']]);
    expect(preview?.truncated).toBe(true);
  });
});
