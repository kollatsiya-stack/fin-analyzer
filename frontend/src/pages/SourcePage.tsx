import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ColDef } from 'ag-grid-community'
import { Plus, RefreshCw, Trash2 } from 'lucide-react'
import { api, type CustomFieldDef, type RecordRow, type SystemCoreMeta } from '../api'
import { DataGrid } from '../components/DataGrid'

type SourceKind = 'sales' | 'production' | 'warehouse' | 'services' | 'bank'

const TITLES: Record<SourceKind, { title: string; hint: string }> = {
  sales: {
    title: 'Продажи',
    hint: 'План/факт продаж. Выручка считается автоматически. Системное ядро защищено.',
  },
  production: {
    title: 'Производство',
    hint: 'Сырьё = выпуск × норма (raw_per_unit). Поля raw_plan/raw_fact только для чтения.',
  },
  warehouse: {
    title: 'Склад',
    hint: 'Расчётный остаток vs факт. Аномалии подсвечены красным — мягкое предупреждение.',
  },
  services: {
    title: 'Казначейство / Услуги',
    hint: 'Только услуги (не сырьё). Статус оказания — только после банковского подтверждения.',
  },
  bank: {
    title: 'Банковские выписки',
    hint: 'Сверка с услугами: оплата → подтверждение → Оказана/Не оказана → расход / ДЗ.',
  },
}

const SYSTEM_FIELDS: Record<SourceKind, string[]> = {
  sales: [
    'id',
    'period',
    'product_id',
    'counterparty_id',
    'qty_plan',
    'qty_fact',
    'price_plan',
    'price_fact',
    'revenue_plan',
    'revenue_fact',
    'scenario',
    'notes',
  ],
  production: [
    'id',
    'period',
    'product_id',
    'warehouse_id',
    'qty_plan',
    'qty_fact',
    'raw_plan',
    'raw_fact',
    'scenario',
    'notes',
  ],
  warehouse: [
    'id',
    'period',
    'warehouse_id',
    'material_id',
    'product_id',
    'item_kind',
    'opening',
    'income',
    'expense',
    'ending_calc',
    'ending_fact',
    'variance',
    'is_anomaly',
    'notes',
  ],
  services: [
    'id',
    'period',
    'service_name',
    'counterparty_id',
    'amount',
    'payment_status_id',
    'service_status_id',
    'bank_confirmed',
    'routing',
    'notes',
  ],
  bank: [
    'id',
    'doc_date',
    'doc_number',
    'counterparty_id',
    'counterparty_name',
    'amount',
    'direction',
    'purpose',
    'payment_status_id',
    'matched_service_id',
    'is_confirmed',
    'notes',
  ],
}

const LOCKED: Record<SourceKind, string[]> = {
  sales: ['id', 'revenue_plan', 'revenue_fact'],
  production: ['id', 'raw_plan', 'raw_fact'],
  warehouse: ['id', 'ending_calc', 'variance', 'is_anomaly'],
  services: ['id', 'bank_confirmed', 'routing', 'confirmed_at'],
  bank: ['id', 'is_confirmed'],
}

export function SourcePage({ kind }: { kind: SourceKind }) {
  const [rows, setRows] = useState<RecordRow[]>([])
  const [defs, setDefs] = useState<CustomFieldDef[]>([])
  const [meta, setMeta] = useState<SystemCoreMeta | null>(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const metaInfo = TITLES[kind]

  const load = useCallback(async () => {
    setError('')
    try {
      const loaders = {
        sales: api.sales,
        production: api.production,
        warehouse: api.warehouse,
        services: api.services,
        bank: api.bank,
      }
      const [data, custom, cores] = await Promise.all([
        loaders[kind](),
        api.customDefs(kind),
        api.systemCore(),
      ])
      setRows(
        data.map((r) => ({
          ...r,
          ...Object.fromEntries(
            Object.entries(r.custom_fields ?? {}).map(([k, v]) => [`cf_${k}`, v]),
          ),
        })),
      )
      setDefs(custom)
      setMeta(cores.find((c) => c.entity === kind) ?? null)
    } catch (e) {
      setError(String(e))
    }
  }, [kind])

  useEffect(() => {
    void load()
  }, [load])

  const columns = useMemo<ColDef[]>(() => {
    const locked = new Set(LOCKED[kind])
    const sys: ColDef[] = SYSTEM_FIELDS[kind].map((field) => ({
      field,
      headerName: field,
      editable: !locked.has(field),
      cellClass: locked.has(field) ? 'cell-locked' : undefined,
    }))
    const custom: ColDef[] = defs.map((d) => ({
      field: `cf_${d.field_key}`,
      headerName: `${d.label} ★`,
      editable: true,
      cellClass: 'cell-custom',
    }))
    return [...sys, ...custom]
  }, [defs, kind])

  const saveRow = async (row: Record<string, unknown>) => {
    const custom_fields: Record<string, unknown> = {}
    for (const d of defs) {
      custom_fields[d.field_key] = row[`cf_${d.field_key}`]
    }
    const body: Record<string, unknown> = { custom_fields }
    for (const f of SYSTEM_FIELDS[kind]) {
      if (LOCKED[kind].includes(f) && f !== 'id') continue
      if (f === 'id') continue
      body[f] = row[f]
    }
    // keep required locked-adjacent values that API needs from editable set
    if (kind === 'sales') {
      body.qty_plan = Number(row.qty_plan ?? 0)
      body.qty_fact = Number(row.qty_fact ?? 0)
      body.price_plan = Number(row.price_plan ?? 0)
      body.price_fact = Number(row.price_fact ?? 0)
    }
    const id = typeof row.id === 'number' ? row.id : null
    const savers = {
      sales: api.saveSales,
      production: api.saveProduction,
      warehouse: api.saveWarehouse,
      services: api.saveService,
      bank: api.saveBank,
    }
    await savers[kind](id, body)
  }

  const onCellChanged = async (row: Record<string, unknown>) => {
    try {
      await saveRow(row)
      setMsg('Сохранено')
      await load()
    } catch (e) {
      setError(String(e))
    }
  }

  const addRow = async () => {
    try {
      const defaults: Record<SourceKind, object> = {
        sales: {
          period: '2025-06',
          product_id: 1,
          qty_plan: 0,
          qty_fact: 0,
          price_plan: 0,
          price_fact: 0,
          scenario: 'base',
          custom_fields: {},
        },
        production: {
          period: '2025-06',
          product_id: 1,
          warehouse_id: 2,
          qty_plan: 0,
          qty_fact: 0,
          scenario: 'base',
          custom_fields: {},
        },
        warehouse: {
          period: '2025-06',
          warehouse_id: 1,
          material_id: 1,
          item_kind: 'material',
          opening: 0,
          income: 0,
          expense: 0,
          ending_fact: 0,
          custom_fields: {},
        },
        services: {
          period: '2025-06',
          service_name: 'Новая услуга',
          counterparty_id: 3,
          amount: 0,
          payment_status_id: 1,
          custom_fields: {},
        },
        bank: {
          doc_date: '2025-06-15',
          doc_number: `NEW-${Date.now() % 10000}`,
          amount: 0,
          direction: 'out',
          payment_status_id: 1,
          custom_fields: {},
        },
      }
      const savers = {
        sales: api.saveSales,
        production: api.saveProduction,
        warehouse: api.saveWarehouse,
        services: api.saveService,
        bank: api.saveBank,
      }
      await savers[kind](null, defaults[kind])
      await load()
    } catch (e) {
      setError(String(e))
    }
  }

  const removeSelected = async () => {
    if (!rows[0]) return
    const id = rows[rows.length - 1].id
    const deleters = {
      sales: api.deleteSales,
      production: api.deleteProduction,
      warehouse: api.deleteWarehouse,
      services: api.deleteService,
      bank: api.deleteBank,
    }
    await deleters[kind](id)
    await load()
  }

  const reconcile = async () => {
    try {
      const res = await api.reconcile()
      setMsg(`Сверка: сопоставлено ${res.matched}. ${res.warnings.join(' ')}`)
      await load()
    } catch (e) {
      setError(String(e))
    }
  }

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{metaInfo.title}</h1>
          <p className="mt-1 max-w-3xl text-sm text-[#5c6b66]">{metaInfo.hint}</p>
          {meta && <p className="mt-1 text-xs text-[#7a8781]">{meta.description}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {(kind === 'bank' || kind === 'services') && (
            <button
              type="button"
              onClick={() => void reconcile()}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-accent-2)] px-3 py-2 text-sm text-white"
            >
              Сверить банк ↔ услуги
            </button>
          )}
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            <RefreshCw size={14} /> Обновить
          </button>
          <button
            type="button"
            onClick={() => void addRow()}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white"
          >
            <Plus size={14} /> Строка
          </button>
          <button
            type="button"
            onClick={() => void removeSelected()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#e2b4ad] bg-white px-3 py-2 text-sm text-[#8a2e24]"
          >
            <Trash2 size={14} /> Удалить последнюю
          </button>
        </div>
      </header>

      <div className="flex flex-wrap gap-2 text-xs">
        <span className="rounded-md bg-[#efe8da] px-2 py-1">🔒 системное ядро (locked)</span>
        <span className="rounded-md bg-[#eef7f4] px-2 py-1">★ custom_fields (свободная зона)</span>
        {kind === 'warehouse' && (
          <span className="rounded-md bg-[#f8d7d4] px-2 py-1">аномалия остатка</span>
        )}
      </div>

      {msg && <div className="rounded-lg bg-[#e8f3f0] px-3 py-2 text-sm text-[#0f5c52]">{msg}</div>}
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <DataGrid
        rows={rows}
        columns={columns}
        onCellChanged={(row) => void onCellChanged(row)}
        getRowClass={(p) => (p.data?.is_anomaly ? 'cell-anomaly' : undefined)}
      />
    </div>
  )
}
