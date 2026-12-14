import { Workbook, type WorkbookInstance } from '@fortune-sheet/react'
import type { Sheet } from '@fortune-sheet/core'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link2, Plus, RefreshCw, Save, Trash2, Pencil } from 'lucide-react'
import '@fortune-sheet/react/dist/index.css'
import { api, type WorkbookListItem, type WorkbookPayload } from '../api'
import { CrossRefPicker } from './CrossRefPicker'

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
      return { ...cell, m: m === undefined || m === null ? '' : String(m) }
    }
    if (s.celldata && s.celldata.length) {
      next.celldata = s.celldata.map((c) => ({ ...c, v: normalizeCell(c.v) }))
    } else if (s.data) {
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
  const [books, setBooks] = useState<WorkbookListItem[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [payload, setPayload] = useState<WorkbookPayload | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [dirty, setDirty] = useState(false)
  const [scenario, setScenario] = useState('base')
  const [periodFrom, setPeriodFrom] = useState('2025-01')
  const [periodTo, setPeriodTo] = useState('2025-06')
  const [revision, setRevision] = useState(0)
  const [pickerOpen, setPickerOpen] = useState(false)
  const bookRef = useRef<WorkbookInstance>(null)
  const latestSheets = useRef<Sheet[]>([])
  const saveTimer = useRef<number | null>(null)

  const refreshList = useCallback(async () => {
    const list = await api.listWorkbooks(entity)
    setBooks(list)
    return list
  }, [entity])

  const loadBook = useCallback(async (id: number) => {
    setError('')
    const data = await api.getWorkbookById(id)
    setPayload(data)
    setActiveId(id)
    latestSheets.current = data.sheets as Sheet[]
    setDirty(false)
    setRevision((r) => r + 1)
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const list = await refreshList()
        const preferred = list.find((b) => b.is_system) || list[0]
        if (preferred) await loadBook(preferred.id)
      } catch (e) {
        setError(String(e))
      }
    })()
  }, [entity, refreshList, loadBook])

  const persist = useCallback(
    async (sheets: Sheet[], silent = false) => {
      if (!activeId) return
      try {
        const compact = compactSheets(sheets)
        const saved = await api.saveWorkbookById(activeId, {
          sheets: compact,
          name: payload?.name,
        })
        setPayload(saved)
        latestSheets.current = saved.sheets as Sheet[]
        setDirty(false)
        if (!silent) setStatus(`Сохранено · листов: ${saved.sheets.length} · ссылок: ${saved.cross_refs?.length ?? 0}`)
        await refreshList()
      } catch (e) {
        setError(String(e))
      }
    },
    [activeId, payload?.name, refreshList],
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
    if (!activeId) return
    setError('')
    setStatus('Пересборка системных листов…')
    try {
      const data = await api.rebuildWorkbookById(activeId, {
        period_from: periodFrom,
        period_to: periodTo,
        scenario,
        keep_user_sheets: true,
      })
      setPayload(data)
      latestSheets.current = data.sheets as Sheet[]
      setDirty(false)
      setRevision((r) => r + 1)
      setStatus('Системные листы обновлены')
    } catch (e) {
      setError(String(e))
    }
  }

  const addWorkbook = async () => {
    const name = window.prompt('Название новой книги', `Книга ${books.length + 1}`)
    if (!name) return
    try {
      const created = await api.createWorkbook(entity, name)
      await refreshList()
      await loadBook(created.id)
      setStatus(`Создана книга «${created.name}»`)
    } catch (e) {
      setError(String(e))
    }
  }

  const renameActive = async () => {
    if (!payload) return
    const name = window.prompt('Переименовать книгу', payload.name)
    if (!name || name === payload.name) return
    try {
      const updated = await api.renameWorkbook(payload.id, name)
      setPayload(updated)
      await refreshList()
    } catch (e) {
      setError(String(e))
    }
  }

  const deleteActive = async () => {
    if (!payload) return
    if (payload.is_system) {
      setError('Системную книгу раздела удалять нельзя')
      return
    }
    if (!window.confirm(`Удалить книгу «${payload.name}»?`)) return
    try {
      await api.deleteWorkbook(payload.id)
      const list = await refreshList()
      const next = list[0]
      if (next) await loadBook(next.id)
      else {
        setPayload(null)
        setActiveId(null)
      }
      setStatus('Книга удалена')
    } catch (e) {
      setError(String(e))
    }
  }

  const refreshRefs = async () => {
    if (!activeId) return
    try {
      const data = await api.refreshWorkbookRefs(activeId)
      setPayload(data)
      latestSheets.current = data.sheets as Sheet[]
      setRevision((r) => r + 1)
      setStatus(`Кросс-ссылки обновлены (${data.cross_refs?.length ?? 0})`)
    } catch (e) {
      setError(String(e))
    }
  }

  const insertCrossRef = async (formula: string, value: unknown) => {
    const apiInst = bookRef.current
    if (!apiInst) return
    const sel = apiInst.getSelection()?.[0]
    const row = sel?.row?.[0] ?? 0
    const col = sel?.column?.[0] ?? 0
    apiInst.setCellValue(row, col, {
      f: formula,
      v: value ?? '',
      m: value === null || value === undefined ? '' : String(value),
      bg: '#e8f0fe',
      ct: { fa: 'General', t: 'g' },
    })
    // pull sheets after mutation
    const sheets = apiInst.getAllSheets()
    latestSheets.current = sheets
    setDirty(true)
    await persist(sheets, true)
    setStatus(`Вставлена ссылка ${formula}`)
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
            Несколько книг в разделе · листы Excel · формулы · =EXTREF(книга,&quot;Лист&quot;,&quot;A1&quot;) на другие книги
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {showFinmodelControls && payload?.is_system && (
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
                    if (payload?.is_system) return rebuild()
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
            onClick={() => setPickerOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            <Link2 size={14} /> Ссылка на книгу
          </button>
          <button
            type="button"
            onClick={() => void refreshRefs()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            Обновить ссылки
          </button>
          <button
            type="button"
            onClick={() => bookRef.current?.addSheet()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            <Plus size={14} /> Лист
          </button>
          {payload?.is_system && (
            <button
              type="button"
              onClick={() => void rebuild()}
              className="inline-flex items-center gap-2 rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
            >
              <RefreshCw size={14} /> Из данных БД
            </button>
          )}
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

      {/* Workbook switcher */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#d9d0c0] bg-white/80 p-2">
        {books.map((b) => (
          <button
            key={b.id}
            type="button"
            onClick={() => void loadBook(b.id)}
            className={`rounded-lg px-3 py-1.5 text-sm transition ${
              activeId === b.id
                ? 'bg-[var(--color-panel)] text-white'
                : 'bg-[#f3efe6] text-[#44524c] hover:bg-[#e7e0d2]'
            }`}
            title={b.is_system ? 'Системная книга' : 'Пользовательская книга'}
          >
            {b.name}
            {b.is_system ? ' · сис.' : ''}
          </button>
        ))}
        <button
          type="button"
          onClick={() => void addWorkbook()}
          className="inline-flex items-center gap-1 rounded-lg border border-dashed border-[#0f7a6c] px-3 py-1.5 text-sm text-[#0f7a6c]"
        >
          <Plus size={14} /> Добавить книгу
        </button>
        <div className="ml-auto flex gap-1">
          <button
            type="button"
            onClick={() => void renameActive()}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs text-[#5c6b66] hover:bg-[#f3efe6]"
          >
            <Pencil size={12} /> Переименовать
          </button>
          <button
            type="button"
            onClick={() => void deleteActive()}
            disabled={!!payload?.is_system}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs text-[#8a2e24] hover:bg-[#fff1ee] disabled:opacity-40"
          >
            <Trash2 size={12} /> Удалить книгу
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 text-xs">
        <span className="rounded-md bg-[#efe8da] px-2 py-1">🔒 системные ячейки</span>
        <span className="rounded-md bg-[#e8f0fe] px-2 py-1">=EXTREF кросс-ссылки</span>
        <span className="rounded-md bg-white/80 px-2 py-1">ПКМ по ярлыку листа → переименовать / удалить</span>
      </div>

      {status && <div className="rounded-lg bg-[#e8f3f0] px-3 py-2 text-sm text-[#0f5c52]">{status}</div>}
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <div className="min-h-0 flex-1 overflow-hidden rounded-xl border border-[#d9d0c0] bg-white shadow-sm">
        {fortuneData ? (
          <Workbook
            key={`${entity}-${activeId}-${revision}`}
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

      {pickerOpen && activeId && (
        <CrossRefPicker
          currentWorkbookId={activeId}
          onClose={() => setPickerOpen(false)}
          onPick={(ref) => void insertCrossRef(ref.formula, ref.value)}
        />
      )}
    </div>
  )
}
