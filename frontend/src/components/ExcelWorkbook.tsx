import { Workbook, type WorkbookInstance } from '@fortune-sheet/react'
import type { Sheet } from '@fortune-sheet/core'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Plus, RefreshCw, Save } from 'lucide-react'
import '@fortune-sheet/react/dist/index.css'
import { api, type WorkbookPayload } from '../api'

type Props = {
  entity: string
  title: string
  hint: string
  showFinmodelControls?: boolean
}

function compactSheets(sheets: Sheet[]): Sheet[] {
  return sheets.map((s, i) => {
    const next: Sheet = {
      name: s.name,
      id: s.id || `sheet-${i}`,
      order: s.order ?? i,
      status: s.status,
      color: s.color,
      row: s.row,
      column: s.column,
      config: s.config,
      calcChain: s.calcChain,
      frozen: s.frozen,
      images: s.images,
      hyperlink: s.hyperlink,
      dataVerification: s.dataVerification,
      luckysheet_conditionformat_save: s.luckysheet_conditionformat_save,
      defaultRowHeight: s.defaultRowHeight,
      defaultColWidth: s.defaultColWidth,
      showGridLines: s.showGridLines,
    }
    const normalizeCell = (cell: NonNullable<Sheet['celldata']>[number]['v']) => {
      if (!cell) return cell
      const m = cell.m
      return {
        ...cell,
        m: m === undefined || m === null ? '' : String(m),
      }
    }
    if (s.celldata && s.celldata.length) {
      next.celldata = s.celldata.map((c) => ({ ...c, v: normalizeCell(c.v) }))
    } else if (s.data) {
      // Flatten matrix → celldata for durable storage (keeps formulas in cell.f)
      const celldata: NonNullable<Sheet['celldata']> = []
      s.data.forEach((row, r) => {
        row?.forEach((cell, c) => {
          if (cell != null) celldata.push({ r, c, v: normalizeCell(cell) })
        })
      })
      next.celldata = celldata
    } else {
      next.celldata = []
    }
    return next
  })
}

export function ExcelWorkbook({ entity, title, hint, showFinmodelControls }: Props) {
  const [payload, setPayload] = useState<WorkbookPayload | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [dirty, setDirty] = useState(false)
  const [scenario, setScenario] = useState('base')
  const [periodFrom, setPeriodFrom] = useState('2025-01')
  const [periodTo, setPeriodTo] = useState('2025-06')
  const [revision, setRevision] = useState(0)
  const bookRef = useRef<WorkbookInstance>(null)
  const latestSheets = useRef<Sheet[]>([])
  const saveTimer = useRef<number | null>(null)

  const load = useCallback(async () => {
    setError('')
    try {
      const data = await api.getWorkbook(entity)
      setPayload(data)
      latestSheets.current = data.sheets as Sheet[]
      setDirty(false)
      setRevision((r) => r + 1)
    } catch (e) {
      setError(String(e))
    }
  }, [entity])

  useEffect(() => {
    void load()
  }, [load])

  const persist = useCallback(
    async (sheets: Sheet[], silent = false) => {
      try {
        const compact = compactSheets(sheets)
        const saved = await api.saveWorkbook(entity, { sheets: compact })
        setPayload(saved)
        latestSheets.current = saved.sheets as Sheet[]
        setDirty(false)
        if (!silent) setStatus(`Сохранено · листов: ${saved.sheets.length}`)
      } catch (e) {
        setError(String(e))
      }
    },
    [entity],
  )

  const onChange = useCallback(
    (sheets: Sheet[]) => {
      latestSheets.current = sheets
      setDirty(true)
      if (saveTimer.current) window.clearTimeout(saveTimer.current)
      saveTimer.current = window.setTimeout(() => {
        void persist(sheets, true)
      }, 1200)
    },
    [persist],
  )

  const rebuild = async () => {
    setError('')
    setStatus('Пересборка системных листов…')
    try {
      const data = await api.rebuildWorkbook(entity, {
        period_from: periodFrom,
        period_to: periodTo,
        scenario,
        keep_user_sheets: true,
      })
      setPayload(data)
      latestSheets.current = data.sheets as Sheet[]
      setDirty(false)
      setRevision((r) => r + 1)
      setStatus('Системные листы обновлены, пользовательские сохранены')
    } catch (e) {
      setError(String(e))
    }
  }

  const addSheet = () => {
    bookRef.current?.addSheet()
    setDirty(true)
  }

  const fortuneData = useMemo(() => {
    if (!payload) return null
    return payload.sheets.map((s, i) => ({
      ...s,
      id: String(s.id ?? `sheet-${i}`),
      order: s.order ?? i,
      status: s.status ?? (i === 0 ? 1 : 0),
    })) as Sheet[]
  }, [payload])

  return (
    <div className="flex h-[calc(100vh-3rem)] flex-col gap-3">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{title}</h1>
          <p className="mt-1 max-w-3xl text-sm text-[#5c6b66]">{hint}</p>
          <p className="mt-1 text-xs text-[#7a8781]">
            Книга Excel: несколько листов, формулы (=SUM, =A1*B1), добавление/переименование/удаление
            листов. Автосохранение в БД.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {showFinmodelControls && (
            <>
              <select
                className="rounded-lg border border-[#d0c6b4] bg-white px-2 py-2 text-sm"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                <option value="base">Базовый</option>
                <option value="optimistic">Оптимистичный</option>
                <option value="pessimistic">Пессимистичный</option>
              </select>
              <input
                className="w-28 rounded-lg border border-[#d0c6b4] px-2 py-2 text-sm"
                value={periodFrom}
                onChange={(e) => setPeriodFrom(e.target.value)}
              />
              <input
                className="w-28 rounded-lg border border-[#d0c6b4] px-2 py-2 text-sm"
                value={periodTo}
                onChange={(e) => setPeriodTo(e.target.value)}
              />
            </>
          )}
          {(entity === 'bank' || entity === 'services') && (
            <button
              type="button"
              onClick={() =>
                void api
                  .reconcile()
                  .then((r) => {
                    setStatus(`Сверка: сопоставлено ${r.matched}`)
                    return rebuild()
                  })
                  .catch((e) => setError(String(e)))
              }
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-accent-2)] px-3 py-2 text-sm text-white"
            >
              Сверить банк ↔ услуги
            </button>
          )}
          <button
            type="button"
            onClick={addSheet}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            <Plus size={14} /> Лист
          </button>
          <button
            type="button"
            onClick={() => void rebuild()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            <RefreshCw size={14} /> Из данных БД
          </button>
          <button
            type="button"
            onClick={() => void persist(latestSheets.current)}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white"
          >
            <Save size={14} /> {dirty ? 'Сохранить *' : 'Сохранить'}
          </button>
          {showFinmodelControls && (
            <a
              className="inline-flex items-center rounded-lg bg-[var(--color-ink)] px-3 py-2 text-sm text-white"
              href={api.exportUrl(periodFrom, periodTo, scenario)}
            >
              Excel-файл
            </a>
          )}
        </div>
      </header>

      <div className="flex flex-wrap gap-2 text-xs">
        <span className="rounded-md bg-[#efe8da] px-2 py-1">🔒 системные ячейки / колонки</span>
        <span className="rounded-md bg-[#eef7f4] px-2 py-1">свободные листы и формулы</span>
        <span className="rounded-md bg-white/80 px-2 py-1">
          ПКМ по ярлыку листа → переименовать / удалить / цвет
        </span>
      </div>

      {status && <div className="rounded-lg bg-[#e8f3f0] px-3 py-2 text-sm text-[#0f5c52]">{status}</div>}
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <div className="min-h-0 flex-1 overflow-hidden rounded-xl border border-[#d9d0c0] bg-white shadow-sm">
        {fortuneData ? (
          <Workbook
            key={`${entity}-${revision}`}
            ref={bookRef}
            data={fortuneData}
            onChange={onChange}
            lang="ru"
            showToolbar
            showFormulaBar
            showSheetTabs
            allowEdit
            forceCalculation
            row={80}
            column={30}
          />
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-[#6b776f]">Загрузка книги…</div>
        )}
      </div>
    </div>
  )
}
