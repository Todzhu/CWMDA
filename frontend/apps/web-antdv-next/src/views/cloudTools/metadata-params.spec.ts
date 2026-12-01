import { describe, expect, it } from 'vitest';

import {
  getMetadataValueOptions,
  isParameterDisabled,
  isParameterRequired,
  normalizeScTenifoldMetadataParameters,
  updateParameterWithDependents,
} from './metadata-params';

describe('metadata parameter dependencies', () => {
  const targetParameter = {
    depends_on: 'celltype_col',
    required_when: 'celltype_col',
  };

  it('requires and enables target values only after selecting a metadata column', () => {
    expect(isParameterRequired('celltype', targetParameter, {})).toBe(false);
    expect(isParameterDisabled(targetParameter, {})).toBe(true);

    const values = { celltype_col: 'celltype' };
    expect(isParameterRequired('celltype', targetParameter, values)).toBe(true);
    expect(isParameterDisabled(targetParameter, values)).toBe(false);
  });

  it('clears stale target values when the metadata column changes', () => {
    expect(
      updateParameterWithDependents(
        'celltype_col',
        'annotation',
        { celltype_col: 'celltype', celltype: 'T cell' },
        { celltype: targetParameter },
      ),
    ).toEqual({ celltype_col: 'annotation', celltype: '' });
  });

  it('prefers complete metadata values over display examples', () => {
    expect(
      getMetadataValueOptions({
        name: 'celltype',
        type: 'category',
        examples: ['T cell'],
        values: ['T cell', 'B cell', 'T cell'],
      }),
    ).toEqual(['T cell', 'B cell']);
  });

  it('normalizes legacy scTenifoldKnk required flags', () => {
    const schema = {
      properties: {
        celltype_col: { required: true },
        celltype: { required: true },
      },
    };

    expect(
      normalizeScTenifoldMetadataParameters(
        'scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R',
        schema,
      ).properties,
    ).toEqual({
      celltype_col: { required: false },
      celltype: {
        depends_on: 'celltype_col',
        required: false,
        required_when: 'celltype_col',
      },
    });
  });
});
