import { describe, expect, it } from 'vitest';

import {
  formatAcceptedExtensions,
  getCompleteExamples,
  getFileAccept,
  isBinaryMode,
  isFileAccepted,
  resolveFileConfigs,
} from './data-file-selector';

describe('data file selector configuration', () => {
  const example = {
    key: 'input',
    name: '单细胞rds/h5ad',
    url: '/tools/data/demo.rds',
  };

  it('uses input_schema as the source of labels and accepted extensions', () => {
    const configs = resolveFileConfigs(
      {
        files: [
          {
            key: 'input',
            label: 'Seurat RDS 文件',
            required: true,
            extensions: ['rds'],
          },
        ],
      },
      [example],
    );

    expect(configs).toEqual([
      {
        key: 'input',
        label: 'Seurat RDS 文件',
        required: true,
        extensions: ['.rds'],
      },
    ]);
    expect(getFileAccept(configs[0])).toBe('.rds');
    expect(isBinaryMode(configs, [example])).toBe(true);
  });

  it('normalizes the legacy comma-delimited extensions string from the API', () => {
    const [config] = resolveFileConfigs({
      files: [
        {
          key: 'input',
          extensions: '.rds,.h5ad',
        },
      ],
    });

    expect(config).toBeDefined();
    expect(config!.extensions).toEqual(['.rds', '.h5ad']);
    expect(getFileAccept(config!)).toBe('.rds,.h5ad');
    expect(isFileAccepted('sample.rds', config!)).toBe(true);
  });

  it('falls back to example data only when input_schema has no files', () => {
    expect(resolveFileConfigs(null, [example])).toEqual([
      {
        key: 'input',
        label: '单细胞rds/h5ad',
        required: false,
      },
    ]);
  });

  it('validates selected files case-insensitively', () => {
    const config = { key: 'input', extensions: ['.rds'] };

    expect(isFileAccepted('sample.RDS', config)).toBe(true);
    expect(isFileAccepted('sample.h5ad', config)).toBe(false);
    expect(formatAcceptedExtensions(getFileAccept(config))).toBe('RDS');
  });
});

it('uses binary upload for GSVA QS and for Excel workbooks', () => {
  expect(isBinaryMode([{ key: 'input', extensions: '.qs,.rds' }])).toBe(true);
  expect(isBinaryMode([{ key: 'input', extensions: '.xlsx,.xls' }])).toBe(true);
});

it('matches registered formats and keys when determining complete example inputs', () => {
  const files = [
    { key: 'ref', required: true, extensions: '.rds,.qs' },
    { key: 'spatial', required: true, extensions: ['H5AD'] },
    { key: 'notes', extensions: '.txt' },
  ];
  const ref = { key: 'ref', name: 'reference.qs', url: '/files/12' };
  const spatial = { key: 'spatial', name: '示例', url: '/data/X.H5AD?v=1' };
  const unused = { key: 'unused', name: '未使用', url: '/notes.txt' };
  expect(getCompleteExamples(files, [spatial, ref, unused])).toEqual([
    ref,
    spatial,
  ]);
  expect(
    getCompleteExamples(files, [spatial, { ...ref, url: '/ref.csv' }]),
  ).toEqual([]);
  expect(getCompleteExamples(files, [spatial, { ...ref, url: '' }])).toEqual(
    [],
  );
  expect(
    getCompleteExamples(resolveFileConfigs(null, [spatial]), [spatial]),
  ).toEqual([spatial]);
});
