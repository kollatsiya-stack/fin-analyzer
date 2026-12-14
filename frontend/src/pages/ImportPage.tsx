import { useState } from 'react'
import { api, type MappingSuggest, type SheetData } from '../api'

const ENTITIES = [
  { id: 'sales', label: 'Продажи' },
  { id: 'production', label: 'Производство' },
  { id: 'warehouse', label: 'Склад' },
  { id: 'services', label: 'Услуги' },
  { id: 'bank', label: 'Банк' },
]

export function ImportPage() {
  const [entity, setEntity] = useState('sales')
  const [file, setFile] = useState<File | null>(null)
  const [sheets, setSheets] = useState<Record<string, SheetData> | null>(null)
  const [sheetNames, setSheetNames] = useState<string[]>([])
  const [sheet, setSheet] = useState('0')
  const [suggest, setSuggest] = useState<MappingSuggest | null>(null)
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [result, setResult] = useState('')
  const [error, setError] = useState('')

  const onFile = async (f: File | null) => {
    setFile(f)
    setSuggest(null)
    setResult('')
    setError('')
    if (!f) return
    try {
      const parsed = await api.parseXlsx(f)
      setSheets(parsed.sheets)
      setSheetNames(parsed.sheet_names)
      setSheet('0')
    } catch (e) {
      setError(String(e))
    }
  }

  const runSuggest = async () => {
    if (!file) return
    setError('')
    try {
      const res = await api.suggestMapping(entity, file, sheet)
      setSuggest(res)
      setMapping(res.mapping)
    } catch (e) {
      setError(String(e))
    }
  }

  const commit = async () => {
    if (!file) return
    setError('')
    try {
      const res = await api.commitImport(entity, mapping, file, sheet)
      setResult(`Импортировано строк: ${res.created}. Ошибки: ${res.errors.length ? res.errors.join('; ') : 'нет'}`)
      await api.saveMappingProfile({
        name: `Импорт ${entity} ${new Date().toLocaleString('ru-RU')}`,
        entity,
        mapping_json: mapping,
      })
    } catch (e) {
      setError(String(e))
    }
  }

  const activeSheet = sheets && sheetNames.length ? sheets[sheetNames[Number(sheet)] ?? sheetNames[0]] : null

  return (
    <div className="space-y-5">
      <header>
        <h1 className="font-display text-3xl">Импорт Excel + AI-маппинг</h1>
        <p className="mt-1 text-sm text-[#5c6b66]">
          Загрузите .xlsx → получите предложение соответствия колонок (LLM или эвристика) → подтвердите и
          загрузите в источник данных.
        </p>
      </header>

      <section className="grid gap-4 rounded-2xl border border-[#d9d0c0] bg-white/75 p-4 md:grid-cols-3">
        <label className="text-sm">
          <span className="mb-1 block text-[#5c6b66]">Источник</span>
          <select
            className="w-full rounded-lg border border-[#d0c6b4] px-3 py-2"
            value={entity}
            onChange={(e) => setEntity(e.target.value)}
          >
            {ENTITIES.map((e) => (
              <option key={e.id} value={e.id}>
                {e.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm md:col-span-2">
          <span className="mb-1 block text-[#5c6b66]">Файл .xlsx</span>
          <input
            type="file"
            accept=".xlsx,.xlsm"
            onChange={(e) => void onFile(e.target.files?.[0] ?? null)}
          />
        </label>
        {sheetNames.length > 0 && (
          <label className="text-sm">
            <span className="mb-1 block text-[#5c6b66]">Лист</span>
            <select
              className="w-full rounded-lg border border-[#d0c6b4] px-3 py-2"
              value={sheet}
              onChange={(e) => setSheet(e.target.value)}
            >
              {sheetNames.map((n, i) => (
                <option key={n} value={String(i)}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="flex items-end gap-2 md:col-span-2">
          <button
            type="button"
            disabled={!file}
            onClick={() => void runSuggest()}
            className="rounded-lg bg-[var(--color-accent)] px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            AI: предложить маппинг
          </button>
          <button
            type="button"
            disabled={!Object.keys(mapping).length}
            onClick={() => void commit()}
            className="rounded-lg bg-[var(--color-ink)] px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Загрузить в БД
          </button>
        </div>
      </section>

      {activeSheet && (
        <div className="rounded-xl border border-[#d9d0c0] bg-white/70 p-3 text-sm">
          Колонки: {activeSheet.columns.join(', ')} · строк: {activeSheet.row_count}
        </div>
      )}

      {suggest && (
        <section className="space-y-3 rounded-2xl border border-[#d9d0c0] bg-white/80 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-xl">Маппинг колонок</h2>
            <span className="rounded-full bg-[#e8f3f0] px-3 py-1 text-xs text-[#0f5c52]">
              источник: {suggest.source} · {suggest.notes}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-[#ddd3c2] text-left text-[#5c6b66]">
                  <th className="py-2 pr-4">Колонка Excel</th>
                  <th className="py-2 pr-4">Поле системы</th>
                  <th className="py-2">Уверенность</th>
                </tr>
              </thead>
              <tbody>
                {suggest.columns.map((col) => (
                  <tr key={col} className="border-b border-[#eee6d8]">
                    <td className="py-2 pr-4 font-medium">{col}</td>
                    <td className="py-2 pr-4">
                      <input
                        className="w-full rounded border border-[#d0c6b4] px-2 py-1"
                        value={mapping[col] ?? ''}
                        onChange={(e) =>
                          setMapping((m) => {
                            const next = { ...m }
                            if (!e.target.value) delete next[col]
                            else next[col] = e.target.value
                            return next
                          })
                        }
                        placeholder="пусто = пропустить"
                      />
                    </td>
                    <td className="py-2">{suggest.confidence[col] ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {result && <div className="rounded-xl bg-[#e8f3f0] px-4 py-3 text-sm text-[#0f5c52]">{result}</div>}
      {error && <div className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
    </div>
  )
}
