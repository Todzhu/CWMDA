export function parseDelimitedText(
  content: string,
  options: { completeOnly?: boolean; maxRows?: number } = {},
): string[][] {
  const text = content.replace(/^\uFEFF/, '');
  if (!text.trim()) return [];
  let delimiter = ',';
  let headerQuoted = false;
  for (let i = 0; i < text.length; i++) {
    if (text[i] === '"') {
      if (headerQuoted && text[i + 1] === '"') i++;
      else headerQuoted = !headerQuoted;
    } else if (!headerQuoted) {
      if (text[i] === '\t') delimiter = '\t';
      if (text[i] === '\n' || text[i] === '\r') break;
    }
  }
  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (char === '"') {
      if (quoted && text[i + 1] === '"') {
        field += '"';
        i++;
      } else if (quoted || field === '') {
        quoted = !quoted;
      } else {
        field += char;
      }
    } else if (!quoted && (char === delimiter || char === '\n' || char === '\r')) {
      row.push(field);
      field = '';
      if (char !== delimiter) {
        if (row.some((value) => value !== '')) rows.push(row);
        if (options.maxRows && rows.length >= options.maxRows) return rows;
        row = [];
        if (char === '\r' && text[i + 1] === '\n') i++;
      }
    } else {
      field += char;
    }
  }
  // Streaming previews retain complete records only; a quoted field may span chunks.
  if (options.completeOnly) return rows;
  if (quoted) throw new Error('表格包含未闭合的引号');
  row.push(field);
  if (row.some((value) => value !== '')) rows.push(row);
  return rows;
}

export function serializeDelimitedText(rows: string[][]): string {
  return rows.map((row) => row.map((value) => {
    const text = String(value ?? '');
    return /[\t\n\r"]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  }).join('\t')).join('\n');
}

export function parseResultTable(text: string) {
  const rows = parseDelimitedText(text);
  const headers = rows.shift() ?? [];
  // Legacy R write.table(row.names=TRUE) omitted the row-name header.
  if (rows.length && rows.every((row) => row.length === headers.length + 1)) {
    headers.unshift('row_id');
  }
  if (rows.some((row) => row.length !== headers.length)) {
    throw new Error('表头与数据列数不一致，无法安全展示');
  }
  const columns = headers.map((title, i) => ({
    title: title || 'row_id', dataIndex: `column_${i}`, key: `column_${i}`,
    ellipsis: true, width: 150,
  }));
  const data = rows.map((values, key) => Object.fromEntries([
    ['key', key], ...values.map((value, i) => [`column_${i}`, value]),
  ]));
  return { columns, data };
}
