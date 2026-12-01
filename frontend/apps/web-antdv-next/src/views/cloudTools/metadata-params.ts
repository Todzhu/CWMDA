export interface ConditionalParameter {
  depends_on?: string;
  required?: boolean;
  required_when?: string;
  title?: string;
  widget?: string;
}

export interface MetadataColumn {
  examples?: string | string[];
  name: string;
  type: string;
  values?: null | string | string[];
}

export function hasParameterValue(value: unknown): boolean {
  if (Array.isArray(value)) return value.length > 0;
  return value !== null && value !== undefined && value !== '';
}

export function isParameterRequired(
  key: string,
  parameter: ConditionalParameter,
  values: Record<string, unknown>,
  schemaRequired: string[] = [],
): boolean {
  if (parameter.required_when) {
    return hasParameterValue(values[parameter.required_when]);
  }
  return Boolean(parameter.required || schemaRequired.includes(key));
}

export function isParameterDisabled(
  parameter: ConditionalParameter,
  values: Record<string, unknown>,
): boolean {
  return Boolean(
    parameter.depends_on && !hasParameterValue(values[parameter.depends_on]),
  );
}

export function updateParameterWithDependents(
  key: string,
  value: unknown,
  values: Record<string, unknown>,
  parameters: Record<string, ConditionalParameter>,
): Record<string, unknown> {
  const nextValues = { ...values, [key]: value };
  if (values[key] === value) return nextValues;

  for (const [dependentKey, parameter] of Object.entries(parameters)) {
    if (parameter.depends_on === key) nextValues[dependentKey] = '';
  }
  return nextValues;
}

export function getMetadataValueOptions(
  column: MetadataColumn | undefined,
): string[] {
  if (!column) return [];
  let source: string[] = [];
  if (column.values) {
    source = Array.isArray(column.values) ? column.values : [column.values];
  } else if (Array.isArray(column.examples)) {
    source = column.examples;
  }
  return [...new Set(source.map(String).filter(Boolean))];
}

export function normalizeScTenifoldMetadataParameters(
  scriptPath: null | string | undefined,
  schema: any,
) {
  if (!scriptPath?.endsWith('scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R')) {
    return schema;
  }

  const properties = schema?.properties;
  if (!properties || Array.isArray(properties)) return schema;

  if (properties.celltype_col) {
    properties.celltype_col.required = false;
  }
  if (properties.celltype) {
    properties.celltype.required = false;
    properties.celltype.depends_on = 'celltype_col';
    properties.celltype.required_when = 'celltype_col';
  }
  return schema;
}
