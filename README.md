# Финмодель On-Premise MVP

Рабочее приложение финансовой модели для химического / полимерного производства: план-факт, сценарии, складские аномалии, сверка банка с услугами, Excel AI-импорт и эвристический/LLM-аналитик.

## Стек

- **Backend:** Python 3.11+ · FastAPI · SQLAlchemy · Pandas/OpenPyXL · SQLite (`finmodel.db`, готов к PostgreSQL)
- **Frontend:** React · TypeScript · Vite · Tailwind CSS v4 · **FortuneSheet** (`@fortune-sheet/react`) — полноценные Excel-книги (листы, формулы, toolbar)
- **LLM:** OpenAI-compatible клиент (Ollama / vLLM / LM Studio / cloud) + эвристический fallback

## Быстрый старт (1–2 команды)

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=. uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

При первом запуске создаётся `finmodel.db` и заливаются демо-данные (4 вида сырья, продукция, планы, выписка, услуги, остатки, AI-сигналы).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Откройте http://localhost:5173 — API проксируется на http://127.0.0.1:8000.

Пересоздать демо-данные:

```bash
cd backend && source .venv/bin/activate && rm -f finmodel.db && PYTHONPATH=. python -m scripts.seed
```

## `.env` (LLM)

Скопируйте `backend/.env.example` → `backend/.env`.

**Только эвристика (по умолчанию):**

```env
LLM_ENABLED=false
```

**Ollama:**

```env
LLM_ENABLED=true
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=llama3.2
```

**Cloud OpenAI-compatible:**

```env
LLM_ENABLED=true
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini
```

**PostgreSQL:**

```env
DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/finmodel
```

## Ключевые URL / маршруты

| UI | API |
|---|---|
| `/` Финмодель (книга Excel: P&L, Cashflow, сырьё, ДЗ, KPI) | `GET/PUT /api/workbooks/finmodel`, `POST .../rebuild`, `GET /api/finmodel/export` |
| `/sales` `/production` `/warehouse` `/services` `/bank` | `GET/PUT /api/workbooks/{entity}` (+ CRUD `/api/sources/*` для импорта) |
| `/import` Excel AI wizard | `POST /api/import/parse`, `/suggest-mapping`, `/commit` |
| `/nsi` справочники + custom_fields | `/api/nsi/*`, `/api/custom-fields/*` |
| `/ai` сигналы + чат | `/api/ai/signals`, `/api/ai/chat`, `/api/ai/reconcile` |
| — | `GET /api/health` |

Swagger: http://localhost:8000/docs

## Бизнес-правила

1. **Две зоны колонок:** защищённое системное ядро (расчётные поля locked) и свободная зона `custom_fields`.
2. **Банк / казначейство:** статус оказания услуги выставляется **только после** банковского подтверждения оплаты. Маршрут только для **услуг** (не сырья):
   - «Оказана» → `expense`
   - «Не оказана» → `supplier_ar` (ДЗ поставщика услуг)
3. **Склад:** `ending_calc = opening + income − expense`; расхождение с фактом → красная аномалия, **мягкое** предупреждение (без блокировки).
4. **Финмодель:** сценарии base / optimistic / pessimistic; сырьё от выпуска (`raw = qty × raw_per_unit`); P&L + Cashflow + сырьевой баланс + ДЗ по услугам; план/факт/отклонение; Excel-экспорт; AI-сигналы.

## Структура

```
backend/app/          # FastAPI, models, services, API
backend/scripts/seed.py
frontend/src/         # React pages + AG Grid
```

## Excel-книги по разделам

Каждый раздел (финмодель + источники данных) открывается как **книга Excel** на FortuneSheet:

- несколько листов / вкладок, добавление (`+` / кнопка «Лист»), переименование и удаление (ПКМ по ярлыку);
- строка формул и ячейки с `=SUM()`, `=A1*B1`, cross-sheet ссылки;
- toolbar (форматирование и пр.).

### Как хранятся листы и формулы

Таблицы БД:

- `spreadsheet_workbooks` — одна книга на `entity` (`sales`…`finmodel`);
- `spreadsheet_sheets` — листы книги: `sheet_key`, `name`, `order_index`, `is_system`, **`payload_json`**.

`payload_json` — нативный объект листа FortuneSheet: `celldata[{ r, c, v: { v, m, f, lo, bg… } }]`, `config` (в т.ч. `colReadOnly` для системного ядра), `calcChain` и др. Формулы живут в `v.f` (например `"=SUM(B2:B20)"`).

API: `GET/PUT /api/workbooks/{entity}`, `POST /api/workbooks/{entity}/rebuild` (системные листы из операционных данных / движка; пользовательские листы сохраняются).

## Решения по реализации

- **Spreadsheet:** FortuneSheet (open-source Excel-like) вместо AG Grid для разделов данных и финмодели.
- **Схема:** NSI + операционные таблицы + `custom_field_*` + workbook/sheet JSON payload.
- **LLM:** единый OpenAI-compatible adapter; при `LLM_ENABLED=false` или ошибке сети — эвристики маппинга и чата.
