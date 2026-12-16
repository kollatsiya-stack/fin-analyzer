import { useCallback, useEffect, useState } from 'react'
import { Play, Plus, RefreshCw, Upload } from 'lucide-react'
import { api, type EtlRule, type EtlSource } from '../api'

export function MappingPage() {
  const [tab, setTab] = useState<'sources' | 'rules' | 'run' | 'nsi'>('sources')
  const [sources, setSources] = useState<EtlSource[]>([])
  const [rules, setRules] = useState<EtlRule[]>([])
  const [tools, setTools] = useState<{ id: number; name: string }[]>([])
  const [preview, setPreview] = useState<Record<string, unknown>[]>([])
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [selectedSource, setSelectedSource] = useState<number | null>(null)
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
    if (!selectedSource && s[0]) setSelectedSource(s[0].id)
  }, [selectedSource])

  useEffect(() => {
    void load().catch((e) => setError(String(e)))
  }, [load])

  const upload = async (file: File | null) => {
    if (!file) return
    setError('')
    try {
      const res = await api.uploadEtlSource(file, file.name, sources.length === 0)
      setMsg(`Загружено источников: ${res.created.length}`)
      await load()
    } catch (e) {
      setError(String(e))
    }
  }

  const runRule = async (ruleId: number) => {
    setError('')
    try {
      const res = await api.runEtl({
        rule_id: ruleId,
        save_as: `Результат · правило ${ruleId}`,
      })
      setPreview(res.preview)
      setMsg(`Прогон «${res.tool_name}»: ${res.row_count} строк → ${res.saved_source?.name || 'без сохранения'}`)
      await load()
      setTab('run')
    } catch (e) {
      setError(String(e))
    }
  }

  const runChain = async () => {
    setError('')
    try {
      const res = await api.runEtlChain({ only_enabled: true, save_prefix: 'ETL цепочка' })
      setPreview(res.preview)
      setMsg(
        `Цепочка: ${(res.steps || []).map((s) => s.name).join(' → ')} · ${res.row_count} строк · ${res.saved_source?.name}`,
      )
      await load()
      setTab('run')
    } catch (e) {
      setError(String(e))
    }
  }

  const expand = async () => {
    if (!selectedSource) return
    try {
      const res = await api.expandSubconto(selectedSource, 'Проводки_развернуто')
      setPreview(res.preview)
      setMsg(`Субконто: ${res.row_count} строк → ${res.saved_source?.name}`)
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
          <h1 className="font-display text-3xl">Маппинг / ETL / НСИ</h1>
          <p className="mt-1 max-w-3xl text-sm text-[#5c6b66]">
            Реестр источников → именованные правила трансформации (8 инструментов TurboHub) → прогон цепочки.
            Мэппинг колонок — лишь один из toolId=3.
          </p>
        </div>
        <div className="flex gap-2">
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">
            <Upload size={14} /> Загрузить Excel/CSV
            <input
              type="file"
              accept=".xlsx,.xlsm,.csv"
              className="hidden"
              onChange={(e) => void upload(e.target.files?.[0] ?? null)}
            />
          </label>
          <button
            type="button"
            onClick={() => void runChain()}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-ink)] px-3 py-2 text-sm text-white"
          >
            <Play size={14} /> Прогон цепочки
          </button>
        </div>
      </header>

      <div className="flex flex-wrap gap-2">
        {(
          [
            ['sources', 'Реестр источников'],
            ['rules', 'Правила ETL'],
            ['run', 'Результат'],
            ['nsi', 'НСИ-справочники'],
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
          <div className="overflow-auto rounded-xl border border-[#d9d0c0] bg-white/80">
            <table className="min-w-full text-sm">
              <thead className="bg-[#efe8da] text-left text-[#5c6b66]">
                <tr>
                  <th className="px-3 py-2">ID</th>
                  <th className="px-3 py-2">Имя</th>
                  <th className="px-3 py-2">Тип</th>
                  <th className="px-3 py-2">Строк</th>
                  <th className="px-3 py-2">Primary</th>
                  <th className="px-3 py-2">Действия</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.id} className="border-t border-[#eee6d8]">
                    <td className="px-3 py-2">{s.id}</td>
                    <td className="px-3 py-2 font-medium">{s.name}</td>
                    <td className="px-3 py-2">{s.type}</td>
                    <td className="px-3 py-2">{s.row_count}</td>
                    <td className="px-3 py-2">{s.is_primary ? '★' : '—'}</td>
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        className="mr-2 text-[var(--color-accent)]"
                        onClick={() => void api.setPrimarySource(s.id).then(load)}
                      >
                        Сделать primary
                      </button>
                      <button
                        type="button"
                        className="mr-2"
                        onClick={() => {
                          setSelectedSource(s.id)
                          setPreview((s.data || []).slice(0, 20))
                          setTab('run')
                        }}
                      >
                        Превью
                      </button>
                      <button
                        type="button"
                        className="text-[#8a2e24]"
                        onClick={() => void api.deleteEtlSource(s.id).then(load)}
                      >
                        Удалить
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            type="button"
            onClick={() => void expand()}
            className="rounded-lg border border-[#d0c6b4] bg-white px-3 py-2 text-sm"
          >
            Развернуть субконто выбранного источника → *_развернуто
          </button>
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
                        : newRule.tool_id === 8
                          ? { sumCol: 'Сумма', rate: 1.1 }
                          : newRule.tool_id === 4
                            ? { action: 'hard', rules: [{ col: 'Регион', op: 'равно', val: 'тест' }] }
                            : {},
                    bindings: {
                      primarySourceId: sources.find((s) => s.is_primary)?.id || sources[0]?.id,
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
            <div className="p-6 text-sm text-[#6b776f]">Нет результата — запустите правило или цепочку</div>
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
