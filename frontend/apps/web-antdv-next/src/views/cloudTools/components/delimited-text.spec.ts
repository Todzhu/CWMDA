import { describe, expect, it } from 'vitest';
import { parseDelimitedText, parseResultTable, serializeDelimitedText } from './delimited-text';

describe('analysis tables', () => {
  it('preserves quoted delimiters, newlines, quotes and empty columns', () => {
    const rows = [['gene', 'value', 'note'], ['A', '', 'one\ttwo\n"three"']];
    expect(parseDelimitedText(serializeDelimitedText(rows))).toEqual(rows);
    expect(parseDelimitedText('a,b\r\n"A,B","say ""yes"""')).toEqual([['a', 'b'], ['A,B', 'say "yes"']]);
    expect(parseDelimitedText('"a\tb",c\nx,y')).toEqual([['a\tb', 'c'], ['x', 'y']]);
  });
  it('keeps legacy Monocle gene IDs from shifting p and q values', () => {
    const table = parseResultTable('status\tpval\tqval\nNOC2L\tOK\t0.51\t0.90\n');
    expect(table.columns.map((column) => column.title)).toEqual(['row_id', 'status', 'pval', 'qval']);
    expect(table.data[0]).toMatchObject({ column_0: 'NOC2L', column_2: '0.51', column_3: '0.90' });
  });
  it('preserves blank row-name headers and rejects inconsistent rows', () => {
    expect(parseResultTable('\tA\tB\nx\t1\t2').columns[0]?.title).toBe('row_id');
    expect(() => parseResultTable('a,b\nx,1\ny,2,3')).toThrow('列数不一致');
    expect(() => parseDelimitedText('a,b\n"broken,1')).toThrow('未闭合');
  });
});
