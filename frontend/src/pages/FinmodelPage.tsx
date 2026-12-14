import { useEffect, useMemo, useState } from 'react'
import type { ColDef } from 'ag-grid-community'
import { Download } from 'lucide-react'
import { api, type FinmodelResult, type Scenario } from '../api'
import { DataGrid } from '../components/DataGrid'

export function FinmodelPage() {
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [scenario, setScenario] = useState('base')
  const [from, setFrom] = useState('2025-01')
  const [to, setTo] = useState('2025-06')
  const [data, setData] = useState<FinmodelResult | null>(null)
  const [tab, setTab] = useState<'pnl' | 'cashflow' | 'raw' | 'ar' | 'planfact'>('pnl')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.scenarios().then(setScenarios).catch((e) => setError(String(e)))
  }, [])

  const compute = async () => {
    setBusy(true)
    setError('')
    try {
      const res = await api.compute({ period_from: from, period_to: to, scenario })
      setData(res)
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    void compute()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const rows = useMemo(() => {
    if (!data) return []
    if (tab === 'pnl') return data.pnl
    if (tab === 'cashflow') return data.cashflow
    if (tab === 'raw') return data.raw_balance
    if (tab === 'ar') return data.unpaid_service_ar
    return data.plan_fact
  }, [data, tab])

  const columns = useMemo<ColDef[]>(() => {
    if (!rows.length) return []
    return Object.keys(rows[0]).map((k) => ({
      field: k,
      headerName: k,
      editable: false,
    }))
  }, [rows])

  const tabs = [
    { id: 'pnl' as const, label: 'P&L' },
    { id: 'cashflow' as const, label: 'Cashflow' },
    { id: 'raw' as const, label: 'Остатки сырья' },
    { id: 'ar' as const, label: 'ДЗ по услугам' },
    { id: 'planfact' as const, label: 'План / Факт' },
  ]

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-[var(--color-ink)]">Финансовая модель</h1>
          <p className="mt-1 max-w-2xl text-sm text-[#5c6b66]">
            Сценарии Базовый / Оптимистичный / Пессимистичный. Сырьё считается от выпуска. План, факт и
            отклонения без жёсткой блокировки.
          </p>
        </div>
        <a
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-90"
          href={api.exportUrl(from, to, scenario)}
        >
          <Download size={16} /> Excel-экспорт
        </a>
      </header>

      <section className="grid gap-3 rounded-2xl border border-[#d9d0c0] bg-white/70 p-4 md:grid-cols-5">
        <label className="text-sm">
          <span className="mb-1 block text-[#5c6b66]">Сценарий</span>
          <select
            className="w-full rounded-lg border border-[#d0c6b4] bg-white px-3 py-2"
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
          >
            {scenarios.map((s) => (
              <option key={s.code} value={s.code}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-[#5c6b66]">Период с</span>
          <input
            className="w-full rounded-lg border border-[#d0c6b4] bg-white px-3 py-2"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-[#5c6b66]">Период по</span>
          <input
            className="w-full rounded-lg border border-[#d0c6b4] bg-white px-3 py-2"
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
        </label>
        <div className="flex items-end md:col-span-2">
          <button
            type="button"
            onClick={() => void compute()}
            disabled={busy}
            className="w-full rounded-lg bg-[var(--color-ink)] px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            {busy ? 'Расчёт…' : 'Пересчитать'}
          </button>
        </div>
      </section>

      {data && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ['Выручка план', data.totals.revenue_plan],
            ['Выручка факт', data.totals.revenue_fact],
            ['EBIT факт', data.totals.ebit_fact],
            ['ДЗ услуг', data.totals.supplier_ar_total],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-2xl border border-[#d9d0c0] bg-white/80 px-4 py-3">
              <div className="text-xs uppercase tracking-wide text-[#7a8781]">{label}</div>
              <div className="mt-1 font-display text-2xl">
                {Number(value).toLocaleString('ru-RU', { maximumFractionDigits: 0 })} ₽
              </div>
            </div>
          ))}
        </div>
      )}

      {data?.warnings?.length ? (
        <div className="rounded-xl border border-[#f0c2b8] bg-[#fff1ee] px-4 py-3 text-sm text-[#7a1c14]">
          {data.warnings.map((w) => (
            <div key={w}>⚠ {w}</div>
          ))}
        </div>
      ) : null}

      {error && <div className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      <div className="flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-full px-4 py-1.5 text-sm ${
              tab === t.id ? 'bg-[var(--color-accent)] text-white' : 'bg-white/80 text-[#44524c]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <DataGrid rows={rows as Record<string, unknown>[]} columns={columns} height="480px" />

      {scenarios.length > 0 && (
        <section className="rounded-2xl border border-[#d9d0c0] bg-white/70 p-4">
          <h2 className="font-display text-xl">Коэффициенты сценариев</h2>
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            {scenarios.map((s) => (
              <ScenarioEditor
                key={s.code}
                scenario={s}
                onSaved={(updated) =>
                  setScenarios((prev) => prev.map((x) => (x.code === updated.code ? updated : x)))
                }
              />
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

function ScenarioEditor({
  scenario,
  onSaved,
}: {
  scenario: Scenario
  onSaved: (s: Scenario) => void
}) {
  const [local, setLocal] = useState(scenario)
  useEffect(() => setLocal(scenario), [scenario])

  return (
    <div className="rounded-xl border border-[#ddd3c2] bg-[#faf7f1] p-3 text-sm">
      <div className="font-medium">{local.name}</div>
      <p className="mt-1 text-xs text-[#6b776f]">{local.description}</p>
      {(
        [
          ['revenue_factor', 'Выручка'],
          ['volume_factor', 'Объём'],
          ['cost_factor', 'Себестоимость'],
        ] as const
      ).map(([key, label]) => (
        <label key={key} className="mt-2 flex items-center justify-between gap-2">
          <span>{label}</span>
          <input
            type="number"
            step="0.01"
            className="w-24 rounded border border-[#d0c6b4] px-2 py-1"
            value={local[key]}
            onChange={(e) => setLocal({ ...local, [key]: Number(e.target.value) })}
          />
        </label>
      ))}
      <button
        type="button"
        className="mt-3 w-full rounded-lg bg-[var(--color-panel)] px-3 py-1.5 text-white"
        onClick={() => void api.updateScenario(local.code, local).then(onSaved)}
      >
        Сохранить
      </button>
    </div>
  )
}
