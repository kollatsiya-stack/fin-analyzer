import { useEffect, useState } from 'react'
import { api, type AiSignal } from '../api'

export function AiPage() {
  const [signals, setSignals] = useState<AiSignal[]>([])
  const [message, setMessage] = useState('Почему на складе аномалия и что делать с услугами без банка?')
  const [reply, setReply] = useState('')
  const [source, setSource] = useState('')
  const [busy, setBusy] = useState(false)

  const load = async () => {
    setSignals(await api.signals())
  }

  useEffect(() => {
    void load()
  }, [])

  const refresh = async () => {
    setSignals(await api.refreshSignals())
  }

  const send = async () => {
    setBusy(true)
    try {
      const res = await api.chat(message, {
        warehouse_warnings: signals.filter((s) => s.category === 'warehouse').map((s) => s.title),
      })
      setReply(res.reply)
      setSource(res.source)
    } finally {
      setBusy(false)
    }
  }

  const severityColor = (s: string) => {
    if (s === 'critical') return 'border-[#e2b4ad] bg-[#fff1ee] text-[#7a1c14]'
    if (s === 'warning') return 'border-[#f0d2a8] bg-[#fff8ee] text-[#7a4a10]'
    return 'border-[#c9ddd7] bg-[#f3faf7] text-[#0f5c52]'
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">AI-сигналы и чат</h1>
          <p className="mt-1 text-sm text-[#5c6b66]">
            Эвристические сигналы всегда доступны. LLM подключается через OpenAI-совместимый endpoint в
            `.env`.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refresh()}
          className="rounded-lg bg-[var(--color-accent)] px-4 py-2 text-sm text-white"
        >
          Обновить сигналы
        </button>
      </header>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="space-y-3">
          {signals.map((s) => (
            <article key={s.id} className={`rounded-xl border px-4 py-3 ${severityColor(s.severity)}`}>
              <div className="flex items-center justify-between gap-2 text-xs uppercase tracking-wide opacity-80">
                <span>
                  {s.severity} · {s.category}
                </span>
                <span>{s.source}</span>
              </div>
              <h3 className="mt-1 font-medium">{s.title}</h3>
              <p className="mt-1 text-sm opacity-90">{s.message}</p>
            </article>
          ))}
          {!signals.length && (
            <div className="rounded-xl border border-dashed border-[#d0c6b4] bg-white/50 px-4 py-8 text-center text-sm text-[#6b776f]">
              Сигналов нет — нажмите «Обновить сигналы»
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-[#d9d0c0] bg-white/80 p-4">
          <h2 className="font-display text-xl">Чат-аналитик</h2>
          <textarea
            className="mt-3 h-32 w-full rounded-xl border border-[#d0c6b4] bg-white p-3 text-sm"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => void send()}
            className="mt-3 rounded-lg bg-[var(--color-ink)] px-4 py-2 text-sm text-white disabled:opacity-60"
          >
            {busy ? 'Думаю…' : 'Спросить'}
          </button>
          {reply && (
            <div className="mt-4 rounded-xl bg-[#f7f3eb] p-3 text-sm leading-relaxed">
              <div className="mb-1 text-xs uppercase tracking-wide text-[#7a8781]">Ответ · {source}</div>
              {reply}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
