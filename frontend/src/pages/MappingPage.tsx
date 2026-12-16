import { useCallback, useEffect, useState } from 'react'
import { Play, Plus, RefreshCw } from 'lucide-react'
import { api, type EtlRule, type EtlSource } from '../api'

export function MappingPage() {
  const [tab, setTab] = useState<'sources' | 'rules' | 'run' | 'nsi'>('sources')
  const [sources, setSources] = useState<EtlSource[]>([])
  const [rules, setRules] = useState<EtlRule[]>([])
  const [tools, setTools] = useState<{ id: number; name: string }[]>([])
  const [preview, setPreview] = useState<Record<string, unknown>[]>([])
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [primaryId, setPrimaryId] = useState<string | null>(null)
  const [lookupId, setLookupId] = useState<string | null>(null)
  const [newRule, setNewRule] = useState({
    name: 'Новое правило',
    tool_id: 3,
    order_index: 10,
    enabled: true,
  })

  const load = useCallback(async () => {
    const [s, r, t] = await Promise.all([api.etlSources(), api.etlRules(), api.etlTools()])
    setSources(s)
    setRules(r)
    setTools(t)
    const prim = s.find((x) => x.is_primary) || s[0]
    if (prim && !primaryId) setPrimaryId(prim.id)
    if (!lookupId) {
      const lookup = s.find((x) => x.sheet_key === 'etl-regions') || s.find((x) => x.id !== prim?.id)
      if (lookup) setLookupId(lookup.id)
    }
  }, [primaryId, lookupId])

  useEffect(() => {
    void load().catch((e) => setError(String(e)))
  }, [load])

  const runRule = async (ruleId: number) => {
    setError('')
    try {
      const rule = rules.find((x) => x.id === ruleId)
      const wbId = sources.find((s) => s.id === (rule?.bindings?.primarySourceId as string))?.workbook_id
      const res = await api.runEtl({
        rule_id: ruleId,
        save_to_workbook_id: wbId,
        save_sheet_name: `ETL · ${rule?.name || ruleId}`,
      })
      setPreview(res.preview)
      setMsg(`Прогон «${res.tool_name}»: ${res.row_count} строк → ${res.saved_source?.name || 'без записи'}`)
      await load()
      setTab('run')
    } catch (e) {
      setError(String(e))
    }
  }

  const runChain = async () => {
    setError('')
    try {
      const wbId = sources.find((s) => s.id === primaryId)?.workbook_id || sources[0]?.workbook_id
      const res = await api.runEtlChain({
        only_enabled: true,
        save_to_workbook_id: wbId,
        save_sheet_name: 'ETL результат',
      })
      setPreview(res.preview)
      setMsg(
        `Цепочка: ${(res.steps || []).map((s) => s.name).join(' → ')} · ${res.row_count} строк · ${res.saved_source?.name || ''}`,
      )
      await load()
      setTab('run')
    } catch (e) {
      setError(String(e))
    }
  }

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Маппинг / Трансформация</h1>
          <p className="mt-1 max-w-3xl text-sm text-[#5c6b66]">
            Источники — внутренние таблицы (листы) книг. 8 ETL-инструментов, именованные правила, результат пишется
            обратно листом в книгу.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void runChain()}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-ink)] px-3 py-2 text-sm text-white"
        >
          <Play size={14} /> Прогон включённых правил
        </button>
      </header>

      <div className="flex flex-wrap gap-2">
        {(
          [
            ['sources', 'Таблицы книг'],
            ['rules', 'Правила ETL'],
            ['run', 'Результат'],
            ['nsi', 'НСИ'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`rounded-full px-4 py-1.5 text-sm ${
              tab === id ? 'bg-[var(--color-accent)] text-white' : 'bg-white/80'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {msg && <div className="rounded-lg bg-[#e8f3f0] px-3 py-2 text-sm text-[#0f5c52]">{msg}</div>}
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      {tab === 'sources' && (
        <section className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-sm">
              Основная таблица (Источник 1)
              <select
                className="mt-1 w-full rounded border border-[#d0c6b4] bg-white px-2 py-2"
                value={primaryId || ''}
                onChange={(e) => setPrimaryId(e.target.value)}
              >
                {sources.map((s) => (
                  <option key={s.id} value={s.id}>
                    [{s.entity_title}] {s.name} ({s.row_count})
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              Справочник / lookup (Источник 2)
              <select
                className="mt-1 w-full rounded border border-[#d0c6b4] bg-white px-2 py-2"
                value={lookupId || ''}
                onChange={(e) => setLookupId(e.target.value)}
              >
                {sources.map((s) => (
                  <option key={s.id} value={s.id}>
                    [{s.entity_title}] {s.name} ({s.row_count})
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="overflow-auto rounded-xl border border-[#d9d0c0] bg-white/80">
            <table className="min-w-full text-sm">
              <thead className="bg-[#efe8da] text-left text-[#5c6b66]">
                <tr>
                  <th className="px-3 py-2">Раздел</th>
                  <th className="px-3 py-2">Книга · лист</th>
                  <th className="px-3 py-2">Строк</th>
                  <th className="px-3 py-2">Колонки</th>
                  <th className="px-3 py-2">Primary</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.id} className="border-t border-[#eee6d8]">
                    <td className="px-3 py-2">{s.entity_title}</td>
                    <td className="px-3 py-2 font-medium">{s.name}</td>
                    <td className="px-3 py-2">{s.row_count}</td>
                    <td className="px-3 py-2 text-xs text-[#6b776f]">{(s.columns || []).slice(0, 6).join(', ')}</td>
                    <td className="px-3 py-2">{s.is_primary || s.id === primaryId ? '★' : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === 'rules' && (
        <section className="space-y-4">
          <div className="grid gap-2 rounded-xl border border-[#d9d0c0] bg-white/80 p-3 md:grid-cols-5">
            <input
              className="rounded border border-[#d0c6b4] px-2 py-2"
              value={newRule.name}
              onChange={(e) => setNewRule({ ...newRule, name: e.target.value })}
            />
            <select
              className="rounded border border-[#d0c6b4] px-2 py-2"
              value={newRule.tool_id}
              onChange={(e) => setNewRule({ ...newRule, tool_id: Number(e.target.value) })}
            >
              {tools.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.id}. {t.name}
                </option>
              ))}
            </select>
            <input
              type="number"
              className="rounded border border-[#d0c6b4] px-2 py-2"
              value={newRule.order_index}
              onChange={(e) => setNewRule({ ...newRule, order_index: Number(e.target.value) })}
            />
            <button
              type="button"
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-[var(--color-accent)] text-white"
              onClick={() =>
                void api
                  .createEtlRule({
                    ...newRule,
                    config:
                      newRule.tool_id === 3
                        ? { sourceCol: 'Продукт', rules: [{ src: 'PIPE-110', target: 'Труба ПЭ 110' }] }
                        : newRule.tool_id === 1
                          ? {
                              mode: 'vlookup',
                              keys: [{ k1: 'Регион', k2: 'Регион', exact: false }],
                              pullCols: ['ФО', 'Менеджер'],
                              unmatchedAction: 'keep',
                            }
                          : newRule.tool_id === 8
                            ? { sumCol: 'Сумма', rate: 1.1 }
                            : {},
                    bindings: {
                      primarySourceId: primaryId,
                      lookupSourceId: lookupId,
                    },
                  })
                  .then(load)
              }
            >
              <Plus size={14} /> Добавить правило
            </button>
            <button
              type="button"
              className="inline-flex items-center justify-center gap-1 rounded-lg border border-[#d0c6b4]"
              onClick={() => void load()}
            >
              <RefreshCw size={14} /> Обновить
            </button>
          </div>

          <div className="space-y-2">
            {rules.map((r) => (
              <article
                key={r.id}
                className={`rounded-xl border px-4 py-3 ${r.enabled ? 'border-[#c9ddd7] bg-white/90' : 'border-[#ddd3c2] bg-[#f3efe6] opacity-80'}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-medium">
                      #{r.order_index} · {r.name}
                    </div>
                    <div className="text-xs text-[#6b776f]">
                      toolId={r.tool_id} {r.tool_name} · bindings {JSON.stringify(r.bindings)}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="rounded-lg bg-[var(--color-panel)] px-3 py-1.5 text-sm text-white"
                      onClick={() => void runRule(r.id)}
                    >
                      Прогон
                    </button>
                    <button
                      type="button"
                      className="rounded-lg border border-[#d0c6b4] bg-white px-3 py-1.5 text-sm"
                      onClick={() => void api.toggleEtlRule(r.id).then(load)}
                    >
                      {r.enabled ? 'Выкл' : 'Вкл'}
                    </button>
                    <button
                      type="button"
                      className="rounded-lg border border-[#e2b4ad] px-3 py-1.5 text-sm text-[#8a2e24]"
                      onClick={() => void api.deleteEtlRule(r.id).then(load)}
                    >
                      Удалить
                    </button>
                  </div>
                </div>
                <pre className="mt-2 overflow-auto rounded bg-[#f7f3eb] p-2 text-[11px]">
                  {JSON.stringify(r.config, null, 2)}
                </pre>
              </article>
            ))}
          </div>
        </section>
      )}

      {tab === 'run' && (
        <section className="overflow-auto rounded-xl border border-[#d9d0c0] bg-white/80">
          {preview.length ? (
            <table className="min-w-full text-xs">
              <thead className="bg-[#efe8da]">
                <tr>
                  {Object.keys(preview[0]).map((k) => (
                    <th key={k} className="px-2 py-1 text-left">
                      {k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.map((row, i) => (
                  <tr key={i} className="border-t border-[#eee6d8]">
                    {Object.keys(preview[0]).map((k) => (
                      <td key={k} className="px-2 py-1">
                        {String(row[k] ?? '')}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-6 text-sm text-[#6b776f]">Нет результата — запустите правило</div>
          )}
        </section>
      )}

      {tab === 'nsi' && <NsiEmbed />}
    </div>
  )
}

function NsiEmbed() {
  const [materials, setMaterials] = useState<object[]>([])
  const [products, setProducts] = useState<object[]>([])
  useEffect(() => {
    void Promise.all([api.materials(), api.products()]).then(([m, p]) => {
      setMaterials(m)
      setProducts(p)
    })
  }, [])
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="rounded-xl border border-[#d9d0c0] bg-white/80 p-3">
        <h3 className="font-medium">Сырьё</h3>
        <ul className="mt-2 space-y-1 text-sm">
          {materials.map((m) => (
            <li key={String((m as { id: number }).id)}>
              {(m as { code: string }).code} — {(m as { name: string }).name}
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-xl border border-[#d9d0c0] bg-white/80 p-3">
        <h3 className="font-medium">Продукция</h3>
        <ul className="mt-2 space-y-1 text-sm">
          {products.map((p) => (
            <li key={String((p as { id: number }).id)}>
              {(p as { code: string }).code} — {(p as { name: string }).name}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
