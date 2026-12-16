const BASE = import.meta.env.VITE_API_URL ?? ''

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || res.statusText)
  }
  if (res.status === 204) return undefined as T
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) return res.json()
  return res as unknown as T
}

export const api = {
  health: () => req<{ status: string; llm_enabled: boolean }>('/api/health'),
  systemCore: () => req<SystemCoreMeta[]>('/api/custom-fields/meta/system-core'),
  customDefs: (entity?: string) =>
    req<CustomFieldDef[]>(`/api/custom-fields/definitions${entity ? `?entity=${entity}` : ''}`),
  createCustomDef: (body: Partial<CustomFieldDef>) =>
    req<CustomFieldDef>('/api/custom-fields/definitions', { method: 'POST', body: JSON.stringify(body) }),
  deleteCustomDef: (id: number) =>
    req(`/api/custom-fields/definitions/${id}`, { method: 'DELETE' }),

  units: () => req<NsiItem[]>('/api/nsi/units'),
  materials: () => req<Material[]>('/api/nsi/materials'),
  products: () => req<Product[]>('/api/nsi/products'),
  counterparties: () => req<Counterparty[]>('/api/nsi/counterparties'),
  warehouses: () => req<NsiItem[]>('/api/nsi/warehouses'),
  paymentStatuses: () => req<NsiItem[]>('/api/nsi/payment-statuses'),
  serviceStatuses: () => req<NsiItem[]>('/api/nsi/service-statuses'),
  updateMaterial: (id: number, body: Partial<Material>) =>
    req(`/api/nsi/materials/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  updateProduct: (id: number, body: Partial<Product>) =>
    req(`/api/nsi/products/${id}`, { method: 'PUT', body: JSON.stringify(body) }),

  sales: (q = '') => req<RecordRow[]>(`/api/sources/sales${q}`),
  saveSales: (id: number | null, body: object) =>
    req(`/api/sources/sales${id ? `/${id}` : ''}`, {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    }),
  deleteSales: (id: number) => req(`/api/sources/sales/${id}`, { method: 'DELETE' }),

  production: (q = '') => req<RecordRow[]>(`/api/sources/production${q}`),
  saveProduction: (id: number | null, body: object) =>
    req(`/api/sources/production${id ? `/${id}` : ''}`, {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    }),
  deleteProduction: (id: number) => req(`/api/sources/production/${id}`, { method: 'DELETE' }),

  warehouse: (q = '') => req<RecordRow[]>(`/api/sources/warehouse${q}`),
  saveWarehouse: (id: number | null, body: object) =>
    req(`/api/sources/warehouse${id ? `/${id}` : ''}`, {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    }),
  deleteWarehouse: (id: number) => req(`/api/sources/warehouse/${id}`, { method: 'DELETE' }),

  services: (q = '') => req<RecordRow[]>(`/api/sources/services${q}`),
  saveService: (id: number | null, body: object) =>
    req(`/api/sources/services${id ? `/${id}` : ''}`, {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    }),
  deleteService: (id: number) => req(`/api/sources/services/${id}`, { method: 'DELETE' }),
  confirmServiceStatus: (id: number, service_status_id: number) =>
    req(`/api/sources/services/${id}/confirm-status?service_status_id=${service_status_id}`, {
      method: 'POST',
    }),

  bank: () => req<RecordRow[]>('/api/sources/bank'),
  saveBank: (id: number | null, body: object) =>
    req(`/api/sources/bank${id ? `/${id}` : ''}`, {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    }),
  deleteBank: (id: number) => req(`/api/sources/bank/${id}`, { method: 'DELETE' }),

  scenarios: () => req<Scenario[]>('/api/finmodel/scenarios'),
  updateScenario: (code: string, body: object) =>
    req<Scenario>(`/api/finmodel/scenarios/${code}`, { method: 'PUT', body: JSON.stringify(body) }),
  compute: (body: { period_from: string; period_to: string; scenario: string }) =>
    req<FinmodelResult>('/api/finmodel/compute', { method: 'POST', body: JSON.stringify(body) }),
  exportUrl: (period_from: string, period_to: string, scenario: string) =>
    `${BASE}/api/finmodel/export?period_from=${period_from}&period_to=${period_to}&scenario=${scenario}`,

  signals: () => req<AiSignal[]>('/api/ai/signals'),
  refreshSignals: () => req<AiSignal[]>('/api/ai/signals/refresh', { method: 'POST' }),
  chat: (message: string, context?: object) =>
    req<{ reply: string; source: string }>('/api/ai/chat', {
      method: 'POST',
      body: JSON.stringify({ message, context }),
    }),
  reconcile: () => req<ReconcileResult>('/api/ai/reconcile', { method: 'POST' }),
  mappingProfiles: () => req<MappingProfile[]>('/api/ai/mapping/profiles'),
  saveMappingProfile: (body: object) =>
    req('/api/ai/mapping/profiles', { method: 'POST', body: JSON.stringify(body) }),

  parseXlsx: async (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<{ filename: string; sheet_names: string[]; sheets: Record<string, SheetData> }>(
      '/api/import/parse',
      { method: 'POST', body: fd },
    )
  },
  suggestMapping: async (entity: string, file: File, sheet = '0') => {
    const fd = new FormData()
    fd.append('entity', entity)
    fd.append('file', file)
    fd.append('sheet', sheet)
    return req<MappingSuggest>('/api/import/suggest-mapping', { method: 'POST', body: fd })
  },
  commitImport: async (entity: string, mapping: object, file: File, sheet = '0') => {
    const fd = new FormData()
    fd.append('entity', entity)
    fd.append('mapping_json', JSON.stringify(mapping))
    fd.append('file', file)
    fd.append('sheet', sheet)
    return req<{ created: number; errors: string[] }>('/api/import/commit', {
      method: 'POST',
      body: fd,
    })
  },

  listWorkbooks: (entity?: string) =>
    req<WorkbookListItem[]>(`/api/workbooks${entity ? `?entity=${entity}` : ''}`),
  workbookCatalog: () =>
    req<{ entities: Record<string, string>; workbooks: WorkbookListItem[] }>('/api/workbooks/catalog'),
  getWorkbookById: (id: number, mark = false) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}${mark ? '?mark=true' : ''}`),
  createWorkbook: (entity: string, name: string) =>
    req<WorkbookPayload>('/api/workbooks', {
      method: 'POST',
      body: JSON.stringify({ entity, name }),
    }),
  saveWorkbookById: (id: number, body: { sheets: object[]; name?: string }) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  renameWorkbook: (id: number, name: string) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ name }),
    }),
  deleteWorkbook: (id: number) => req(`/api/workbooks/id/${id}`, { method: 'DELETE' }),
  rebuildWorkbookById: (
    id: number,
    body?: {
      period_from?: string
      period_to?: string
      scenario?: string
      keep_user_sheets?: boolean
    },
  ) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}/rebuild`, {
      method: 'POST',
      body: JSON.stringify(body ?? {}),
    }),
  refreshWorkbookRefs: (id: number) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}/refresh-refs`, { method: 'POST' }),
  resolveRef: (source_workbook_id: number, sheet: string, cell: string) =>
    req<ResolvedRef>('/api/workbooks/resolve-ref', {
      method: 'POST',
      body: JSON.stringify({ source_workbook_id, sheet, cell }),
    }),
  previewSheet: (id: number, sheet: string) =>
    req<SheetPreview>(`/api/workbooks/id/${id}/preview?sheet=${encodeURIComponent(sheet)}`),
  markWorkbookViewed: (id: number) =>
    req<{ last_viewed_at: string; stale_deps: StaleDep[] }>(`/api/workbooks/id/${id}/viewed`, {
      method: 'POST',
    }),
  workbookDeps: (id: number) =>
    req<{ stale_deps: StaleDep[] }>(`/api/workbooks/id/${id}/deps`),
  workbookVersions: (id: number) => req<WorkbookVersionInfo[]>(`/api/workbooks/id/${id}/versions`),
  rollbackWorkbook: (id: number, version: number) =>
    req<WorkbookPayload>(`/api/workbooks/id/${id}/versions/${version}/rollback`, { method: 'POST' }),
  snapshotWorkbook: (id: number, label?: string) =>
    req<{ ok: boolean; version?: number; skipped?: boolean }>(
      `/api/workbooks/id/${id}/versions/snapshot${label ? `?label=${encodeURIComponent(label)}` : ''}`,
      { method: 'POST' },
    ),

  etlTools: () => req<{ id: number; name: string }[]>('/api/etl/tools'),
  etlSources: () => req<EtlSource[]>('/api/etl/sources'),
  etlSource: (id: number) => req<EtlSource>(`/api/etl/sources/${id}`),
  createEtlSource: (body: object) =>
    req<EtlSource>('/api/etl/sources', { method: 'POST', body: JSON.stringify(body) }),
  uploadEtlSource: async (file: File, name?: string, set_primary = false) => {
    const fd = new FormData()
    fd.append('file', file)
    if (name) fd.append('name', name)
    fd.append('set_primary', String(set_primary))
    return req<{ created: EtlSource[] }>('/api/etl/sources/upload', { method: 'POST', body: fd })
  },
  setPrimarySource: (id: number) =>
    req<EtlSource>(`/api/etl/sources/${id}/primary`, { method: 'POST' }),
  deleteEtlSource: (id: number) => req(`/api/etl/sources/${id}`, { method: 'DELETE' }),
  etlRules: () => req<EtlRule[]>('/api/etl/rules'),
  createEtlRule: (body: object) =>
    req<EtlRule>('/api/etl/rules', { method: 'POST', body: JSON.stringify(body) }),
  updateEtlRule: (id: number, body: object) =>
    req<EtlRule>(`/api/etl/rules/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  toggleEtlRule: (id: number) => req<EtlRule>(`/api/etl/rules/${id}/toggle`, { method: 'POST' }),
  deleteEtlRule: (id: number) => req(`/api/etl/rules/${id}`, { method: 'DELETE' }),
  runEtl: (body: object) => req<EtlRunResult>('/api/etl/run', { method: 'POST', body: JSON.stringify(body) }),
  runEtlChain: (body?: object) =>
    req<EtlRunResult>('/api/etl/run-chain', { method: 'POST', body: JSON.stringify(body ?? {}) }),
  expandSubconto: (source_id: number, save_as?: string) =>
    req<EtlRunResult>(
      `/api/etl/subconto/expand?source_id=${source_id}${save_as ? `&save_as=${encodeURIComponent(save_as)}` : ''}`,
      { method: 'POST' },
    ),
}

export type RecordRow = Record<string, unknown> & { id: number; custom_fields?: Record<string, unknown> }
export type NsiItem = { id: number; code: string; name: string }
export type Material = NsiItem & { unit_id: number; price_per_unit: number; is_active: boolean }
export type Product = NsiItem & {
  unit_id: number
  material_id: number
  raw_per_unit: number
  price_per_unit: number
  cost_per_unit: number
  is_active: boolean
}
export type Counterparty = NsiItem & { kind: string; inn?: string }
export type CustomFieldDef = {
  id: number
  entity: string
  field_key: string
  label: string
  data_type: string
  sort_order: number
  is_active: boolean
}
export type SystemCoreMeta = {
  entity: string
  locked_columns: string[]
  editable_system: string[]
  description: string
}
export type Scenario = {
  id: number
  code: string
  name: string
  revenue_factor: number
  cost_factor: number
  volume_factor: number
  description?: string
}
export type FinmodelResult = {
  scenario: string
  periods: string[]
  pnl: Record<string, number | string>[]
  cashflow: Record<string, number | string>[]
  raw_balance: Record<string, number | string>[]
  unpaid_service_ar: Record<string, number | string | boolean>[]
  plan_fact: Record<string, number | string>[]
  totals: Record<string, number>
  warnings: string[]
}
export type AiSignal = {
  id: number
  severity: string
  category: string
  title: string
  message: string
  source: string
  created_at: string
  is_read: boolean
}
export type ReconcileResult = {
  matched: number
  updated_services: number[]
  warnings: string[]
  details: object[]
}
export type MappingProfile = {
  id: number
  name: string
  entity: string
  mapping_json: Record<string, string>
  created_at: string
}
export type SheetData = { columns: string[]; rows: Record<string, unknown>[]; row_count: number }
export type MappingSuggest = {
  sheet: string
  columns: string[]
  sample_rows: Record<string, unknown>[]
  mapping: Record<string, string>
  confidence: Record<string, number>
  source: string
  notes: string
}
export type WorkbookListItem = {
  id: number
  entity: string
  slug?: string
  name: string
  is_system?: boolean
  sort_order?: number
  updated_at?: string
  sheet_count: number
  sheets?: { sheet_key: string; name: string }[]
}
export type WorkbookPayload = {
  id: number
  entity: string
  slug?: string
  name: string
  is_system?: boolean
  sort_order?: number
  locale: string
  updated_at?: string
  sheets: Record<string, unknown>[]
  sheet_meta: {
    sheet_key: string
    name: string
    order_index: number
    is_system: boolean
    status: number
  }[]
  cross_refs?: {
    id: number
    source_workbook_id: number
    source_sheet: string
    source_cell: string
    formula: string
    cached_value?: string
  }[]
  stale_deps?: StaleDep[]
}
export type StaleDep = {
  sheet_key: string
  row: number
  col: number
  a1?: string
  source_workbook_id: number
  source_name: string
  source_entity?: string
  source_updated_at?: string
  reason: string
  formula: string
  cached_value?: string
  severity: string
}
export type WorkbookVersionInfo = {
  id: number
  workbook_id: number
  version: number
  label?: string
  author: string
  summary?: string
  content_hash: string
  created_at: string
  sheet_count: number
}
export type EtlSource = {
  id: number
  name: string
  type: string
  columns: string[]
  row_count: number
  origin?: string
  meta: Record<string, unknown>
  content_hash: string
  is_primary: boolean
  created_at: string
  updated_at: string
  data?: Record<string, unknown>[]
}
export type EtlRule = {
  id: number
  name: string
  tool_id: number
  tool_name: string
  enabled: boolean
  order_index: number
  config: Record<string, unknown>
  bindings: Record<string, unknown>
  created_at: string
  updated_at: string
}
export type EtlRunResult = {
  tool_id?: number
  tool_name?: string
  row_count: number
  columns: string[]
  preview: Record<string, unknown>[]
  data?: Record<string, unknown>[]
  saved_source?: EtlSource
  steps?: { rule_id: number; name: string; rows: number }[]
}
export type ResolvedRef = {
  source_workbook_id: number
  source_workbook_name?: string
  source_entity?: string
  sheet: string
  cell: string
  value: unknown
  formula: string
}
export type SheetPreview = {
  workbook_id: number
  workbook_name: string
  sheet: string
  sheet_key: string
  rows: number
  cols: number
  grid: (string | number | null)[][]
  headers: string[]
}
