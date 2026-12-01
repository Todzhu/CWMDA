import { fetchAuthenticatedStream } from '#/api/request';

import { parseDelimitedText } from './delimited-text';

export interface TableFilePreview {
  headers: string[];
  rows: string[][];
  truncated: boolean;
  columnsTruncated: boolean;
  rowLimit: number;
}

const ROW_LIMIT = 1000;
const BYTE_LIMIT = 2 * 1024 * 1024;
const COLUMN_LIMIT = 100;

export function isTablePreviewFile(filename: string) {
  return /\.(?:xls|xlsx|csv|tsv|txt)(?:[?#]|$)/i.test(filename);
}

function isWorkbook(prefix: number[]) {
  return (
    [80, 75, 3, 4].every((value, index) => prefix[index] === value) ||
    [208, 207, 17, 224, 161, 177, 26, 225].every(
      (value, index) => prefix[index] === value,
    )
  );
}

/** Read a bounded prefix, never the complete large file. Workbook bytes stay binary. */
export async function readTableFilePreview(
  stream: ReadableStream<Uint8Array>,
): Promise<null | TableFilePreview> {
  const reader = stream.getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let prefix: number[] = [];
  let text = '';
  let bytes = 0;
  let done = false;
  let rows: string[][] = [];
  let sniffed = false;
  const initialChunks: Uint8Array[] = [];
  try {
    while (!done && bytes < BYTE_LIMIT) {
      const chunk = await reader.read();
      done = chunk.done;
      if (chunk.value) {
        const value = chunk.value.subarray(0, BYTE_LIMIT - bytes);
        prefix = [
          ...prefix,
          ...value.subarray(0, Math.max(0, 8 - prefix.length)),
        ];
        bytes += value.byteLength;
        if (sniffed) text += decoder.decode(value, { stream: true });
        else initialChunks.push(value);
      }
      if (!sniffed) {
        if (prefix.length < 8 && !done) continue;
        if (isWorkbook(prefix) || prefix.includes(0)) return null;
        sniffed = true;
        for (const value of initialChunks)
          text += decoder.decode(value, { stream: true });
        initialChunks.length = 0;
      }
      if (done) text += decoder.decode();
      rows = parseDelimitedText(text, {
        completeOnly: !done,
        maxRows: ROW_LIMIT + 2,
      });
      if (rows.length > ROW_LIMIT + 1) break;
    }
    if (rows.length === 0)
      throw new Error('无法读取完整表头，请下载原文件检查格式');
    const [header = [], ...records] = rows;
    return {
      headers: header.slice(0, COLUMN_LIMIT),
      rows: records
        .slice(0, ROW_LIMIT)
        .map((row) => row.slice(0, COLUMN_LIMIT)),
      truncated: !done || records.length > ROW_LIMIT,
      columnsTruncated: header.length > COLUMN_LIMIT,
      rowLimit: ROW_LIMIT,
    };
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export async function fetchTableFilePreview(
  url: string,
  signal?: AbortSignal,
) {
  const response = await fetchAuthenticatedStream(url, signal);
  if (!response.ok || !response.body)
    throw new Error(`预览读取失败（HTTP ${response.status}）`);
  return readTableFilePreview(response.body);
}
