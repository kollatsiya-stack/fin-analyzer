import { useEffect, useMemo, useState } from 'react'
import { X } from 'lucide-react'
import { api, type ResolvedRef, type SheetPreview, type WorkbookListItem } from '../api'

type Props = {
  currentWorkbookId: number
  onClose: () => void
  onPick: (ref: ResolvedRef) => void
}

function a1(row: number, col: number) {
  let n = col
  let s = ''
  while (n >= 0) {
    s = String.fromCharCode(65 + (n % 26)) + s
    n = Math.floor(n / 26) - 1
  }
  return `${s}${row + 1}`
}

export function CrossRefPicker({ currentWorkbookId, onClose, onPick }: Props) {
  const [books, setBooks] = useState<WorkbookListItem[]>([])
  const [entities, setEntities] = useState<Record<string, string>>({})
  const [entity, setEntity] = useState('')
  const [bookId, setBookId] = useState<number | null>(null)
  const [sheet, setSheet] = useState('')
  const [preview, setPreview] = useState<SheetPreview | null>(null)
  const [cell, setCell] = useState('A1')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void api.workbookCatalog().then((c) => {
      setBooks(c.workbooks)
      setEntities(c.entities)
      const first = c.workbooks[0]
      if (first) {
        setEntity(first.entity)
        setBookId(first.id)
        setSheet(first.sheets?.[0]?.name || 'Данные')
      }
    })
  }, [])

  const booksInEntity = useMemo(() => books.filter((b) => b.entity === entity), [books, entity])
  const activeBook = books.find((b) => b.id === bookId) || null

  useEffect(() => {
    if (!bookId || !sheet) return
    setError('')
    void api
      .previewSheet(bookId, sheet)
      .then(setPreview)
      .catch((e) => setError(String(e)))
  }, [bookId, sheet])

  const insert = async () => {
    if (!bookId || !sheet || !cell) return
    setBusy(true)
    setError('')
    try {
      const ref = await api.resolveRef(bookId, sheet, cell)
      onPick(ref)
      onClose()
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[10000] flex items-center justify-center bg-black/40 p-4">
      <div className="relative z-[10001] flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-[#d9d0c0] bg-[#faf7f1] shadow-xl">
        <div className="flex items-center justify-between border-b border-[#ddd3c2] px-4 py-3">
          <div>
            <h2 className="font-display text-xl">Ссылка на другую книгу</h2>
            <p className="text-xs text-[#6b776f]">
              Выберите книгу → лист → ячейку. Вставится формула =EXTREF(id,&quot;Лист&quot;,&quot;A1&quot;).
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-2 hover:bg-black/5">
            <X size={18} />
          </button>
        </div>

        <div className="grid gap-3 border-b border-[#eee6d8] p-4 md:grid-cols-4">
          <label className="text-sm">
            <span className="mb-1 block text-[#5c6b66]">Раздел</span>
            <select
              className="w-full rounded-lg border border-[#d0c6b4] bg-white px-2 py-2"
              value={entity}
              onChange={(e) => {
                const ent = e.target.value
                setEntity(ent)
                const first = books.find((b) => b.entity === ent)
                setBookId(first?.id ?? null)
                setSheet(first?.sheets?.[0]?.name || '')
              }}
            >
              {Object.entries(entities).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm md:col-span-2">
            <span className="mb-1 block text-[#5c6b66]">Книга</span>
            <select
              className="w-full rounded-lg border border-[#d0c6b4] bg-white px-2 py-2"
              value={bookId ?? ''}
              onChange={(e) => {
                const id = Number(e.target.value)
                setBookId(id)
                const b = books.find((x) => x.id === id)
                setSheet(b?.sheets?.[0]?.name || '')
              }}
            >
              {booksInEntity.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                  {b.is_system ? ' (системная)' : ''}
                  {b.id === currentWorkbookId ? ' — текущая' : ''}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-[#5c6b66]">Лист</span>
            <select
              className="w-full rounded-lg border border-[#d0c6b4] bg-white px-2 py-2"
              value={sheet}
              onChange={(e) => setSheet(e.target.value)}
            >
              {(activeBook?.sheets || []).map((s) => (
                <option key={s.sheet_key} value={s.name}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="min-h-0 flex-1 overflow-auto p-4">
          {preview ? (
            <div className="overflow-auto rounded-xl border border-[#d9d0c0] bg-white">
              <table className="min-w-full border-collapse text-xs">
                <thead>
                  <tr>
                    <th className="sticky left-0 bg-[#efe8da] px-2 py-1" />
                    {preview.headers.map((h) => (
                      <th key={h} className="border border-[#eee6d8] bg-[#efe8da] px-2 py-1 font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.grid.slice(0, 25).map((row, r) => (
                    <tr key={r}>
                      <td className="sticky left-0 border border-[#eee6d8] bg-[#f7f3eb] px-2 py-1 text-[#7a8781]">
                        {r + 1}
                      </td>
                      {row.map((val, c) => {
                        const addr = a1(r, c)
                        const selected = cell.toUpperCase() === addr
                        return (
                          <td key={c} className="border border-[#eee6d8] p-0">
                            <button
                              type="button"
                              onClick={() => setCell(addr)}
                              className={`block min-h-[28px] w-full px-2 py-1 text-left hover:bg-[#e8f3f0] ${
                                selected ? 'bg-[#0f7a6c] text-white' : ''
                              }`}
                            >
                              {val === null || val === undefined ? '' : String(val)}
                            </button>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-sm text-[#6b776f]">Загрузка превью…</div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#ddd3c2] px-4 py-3">
          <label className="flex items-center gap-2 text-sm">
            Ячейка
            <input
              className="w-24 rounded-lg border border-[#d0c6b4] bg-white px-2 py-1.5 uppercase"
              value={cell}
              onChange={(e) => setCell(e.target.value)}
            />
          </label>
          {error && <div className="text-sm text-red-700">{error}</div>}
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-[#d0c6b4] bg-white px-4 py-2 text-sm">
              Отмена
            </button>
            <button
              type="button"
              disabled={busy || !bookId}
              onClick={() => void insert()}
              className="rounded-lg bg-[var(--color-accent)] px-4 py-2 text-sm text-white disabled:opacity-50"
            >
              {busy ? 'Вставка…' : 'Вставить ссылку'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
