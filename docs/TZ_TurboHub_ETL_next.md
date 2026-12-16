# Техническое задание: наработки TurboHub ETL (для следующего проекта)

**Источник:** `kollatsiya-stack/fin-analyzer`, ветка `cursor/sources-registry-subconto-66fb`, PR #5, коммит `89dff56`  
**Стек:** React + Vite, клиентский runtime (без обязательного бэкенда)  
**Покрытие:** 87 unit-тестов (vitest), `npm run build`  
**Назначение документа:** включить в блок следующего проекта как ТЗ на перенос / доводку готовых наработок.

---

## 1. Цель

Сформировать registry-first пайплайн управленческого ETL:

1. загрузка таблиц в **единый реестр источников**;
2. **развёртывание субконто** проводок по Плану счетов;
3. **именованные правила трансформации** с прогоном по цепочке;
4. (опционально) **стандартные отчёты 1С** на уже отлаженной библиотеке.

UI отчётов в текущей ветке снят; логика отчётов и double-entry сохранены в `src/lib/*` для переноса.

---

## 2. Продуктовый контур (as-is)

| # | Шаг | Статус в UI | Содержание |
|---|-----|-------------|------------|
| 1 | Источники данных | Включён | Excel / CSV / Google Sheets → реестр, `primarySourceId` |
| 2 | Развёртывание субконто | Включён | Проводки + План счетов; выбор видов; колонки `Дт:` / `Кт:`; сохранение `*_развернуто` |
| 3 | Трансформация (ETL) | Включён | Только `SourcePicker` из реестра; именованные правила (сохранить / порядок / вкл-выкл / прогон) |
| 4 | Стандартные отчёты 1С | Только lib | ОСВ / карточка / анализ счёта / анализ субконто в `reports1c.js` |

---

## 3. Инвентарь модулей

| Файл | Назначение | В UI |
|------|------------|------|
| `src/lib/sources.js` | Реестр источников (`DataSource`) | Да |
| `src/lib/subconto.js` | Expand субконто по CoA | Да |
| `src/lib/transformRules.js` | Именованные ETL-правила + localStorage | Да |
| `src/lib/etl.js` | 8 инструментов трансформации | Да |
| `src/lib/parse.js` | `parseNumeric`, `toDateKey`, `roundMoney` | Общий |
| `src/lib/reports1c.js` | Стандартные отчёты 1С | Нет (UI снят) |
| `src/lib/doubleEntry.js` | Pivot / drill-down сумм | Нет |
| `src/lib/reportBuilder.js` | Конструктор шаблонов отчётов | Нет |
| `src/lib/formulas.js` | Формульные шаблоны | Нет |
| `src/components/SourcePicker.jsx` | Выбор таблицы из реестра | Да |
| `src/components/RulesRegistry.jsx` | UI реестра правил | Да |
| `src/components/SourceUploader.jsx` | Загрузка файлов / линков | Да |

---

## 4. Функциональные требования

### 4.1. Реестр источников (B1 — обязательный перенос)

**Модель `DataSource`:**
- `id`, `name`, `type` ∈ {`excel`, `csv`, `gsheet`, `derived`}
- `columns: string[]`, `data: Record[]`
- `origin`, `createdAt`, `meta`

**Операции:** `makeSource`, `upsertSource`, `removeSource`, `getSource`, `uniqueSourceName`, `sourcesFromWorkbook`, `detectFileType`.

**Правила:**
- любая загруженная таблица (лист Excel = отдельный source) попадает в реестр;
- назначается `primarySourceId` (основная таблица для цепочки ETL);
- результаты трансформаций / субконто сохраняются как `derived` в тот же реестр;
- последующие шаги **не** читают «голый» файл — только `SourcePicker`.

### 4.2. Развёртывание субконто (B2)

**Вход:** таблица проводок + план счетов из реестра.

**Логика:**
- эвристика колонок `detectSubcontoColumns`;
- индекс CoA `buildCoaIndex` с подъёмом типов субконто по `parent`, если у субсчёта слот пуст;
- `listSubcontoDictionaries` — чеклист видов (type / slot / division) со сторонами Дт/Кт;
- `expandSubconto({ postings, coa, config, selectedIds })` — раскладка значений в именованные колонки.

**Выходные колонки:**
- `Дт: <Тип субконто>`, `Кт: <Тип субконто>`
- `Подразделение Дт`, `Подразделение Кт`

**UI-требования:**
- отметить виды к развороту (`selectedIds`);
- опционально привязать справочник из реестра к виду;
- сохранить результат как `*_развернуто` в реестр.

### 4.3. Реестр правил трансформации (B3)

**Модель `TransformRule`:**
- `id`, `name`, `toolId` (1…8), `enabled`, `order`
- `config` — параметры инструмента
- `bindings` — `{ primarySourceId, lookupSourceId, opsSourceId, coaMatrixId, … }`
- `createdAt`, `updatedAt`

**Операции:** `makeTransformRule`, `upsertRule`, `removeRule`, `reorderRules`, `toggleRule`, `duplicateRule`, `loadRulesFromStorage` / `saveRulesToStorage`.

**Инструменты (`toolId`):**
1. Обогащение / объединение  
2. Сплитование (аллокация)  
3. Мэппинг  
4. Элиминация  
5. Агрегация  
6. Временные сдвиги  
7. Вменение (проводки Дт/Кт)  
8. Переоценка  

**Правила UI:**
- выбор таблиц только через `SourcePicker`;
- прогон одного правила или цепочки включённых по `order`;
- результат → реестр / Excel / Google Sheets export.

### 4.4. Стандартные отчёты 1С (B4 — опциональный возврат UI)

Готовые функции в `src/lib/reports1c.js`:

| Функция | Назначение |
|---------|------------|
| `buildOsv` | ОСВ по всем / выбранным счетам + строка «Итого» |
| `buildAccountCard` | Карточка счёта: вход / журнал / исход |
| `buildAccountAnalysis` | Сводка + разбивка по корр. счетам / аналитике |
| `buildSubcontoAnalysis` | Группировка по аналитике, `side`, `groupByAccount` |

**Период (только через `toDateKey`):**
- opening: `txDayKey < fromKey`
- turnover: `fromKey ≤ txDayKey ≤ toKey` (целый день `dateTo`)
- closing: `openingNet + turnoverDt − turnoverCt` → `splitBalance`
- нераспознанные даты при заданном периоде → `skippedDates` (не в оборот); в UI показывать примеры (`formatSkippedDates`)

**Счета:**
- `normalizeAccountCode`: `60.1` ≡ `60.01`
- `accountMatchesFilter`: точное совпадение или субсчёт (`60` → `60.01`), **не** префикс (`6` ≠ `60`)

**Аналитика:**
- card / analysis: фильтр на стороне, где стоит выбранный счёт; парные колонки `Дт:` ↔ `Кт:`
- субконто: параметр `side` (`both` / `dt` / `ct`) + `resolveSubcontoSideColumns`

**UI-поведение (обязательное при возврате):**
- пересчёт только по кнопке «Сформировать»;
- смена фильтров не сбрасывает `result` молча;
- смена типа отчёта сбрасывает `error`.

### 4.5. Double-entry / конструктор (B5 — по необходимости)

Готовые lib без UI:
- `doubleEntry.js` — нормализация журнала, фильтры периода, метрики, drill-down;
- `reportBuilder.js` — шаблоны строк/колонок/ячеек;
- `formulas.js` — визуальные формульные шаблоны.

Включать в следующий проект **только** если нужен pivot / конструктор, не стандартные 1С-отчёты.

---

## 5. Нефункциональные требования

1. **Деньги:** везде `parseNumeric` + `roundMoney` (копейки).  
2. **Даты:** единый `toDateKey` (DD.MM.YYYY[+время], ISO, Excel serial число/строка, `Date`); запрет неоднозначного `Date.parse` для строк; UTC-midnight без сдвига суток.  
3. **Тесты:** перенести vitest-наборы `sources`, `subconto`, `transformRules`, `reports1c`, `doubleEntry`, `etl`, `formulas`, `reportBuilder`.  
4. **Производительность:** клиентский прогон на типичных выгрузках 1С (десятки–сотни тысяч строк) — без серверного SQL в этой итерации.  
5. **Локализация UI:** русский.

---

## 6. Критерии приёмки

| ID | Область | Критерий |
|----|---------|----------|
| A1 | Реестр | Загрузка Excel/CSV/GSheets создаёт записи; назначается `primarySourceId`; derived попадают в реестр |
| A2 | Субконто | Чеклист видов из CoA; expand пишет `Дт:`/`Кт:`; результат `*_развернуто` |
| A3 | Правила | CRUD + order + enabled + bindings; прогон по цепочке |
| A4 | Даты | Все форматы → `YYYY-MM-DD`; serial-строка не даёт год `44927` |
| A5 | Счета | `60.1`=`60.01`; `6`≠`60` |
| A6 | ОСВ | opening / turnover / closing как выше; Итого: оборот Дт = оборот Кт |
| A7 | Аналитика | card/analysis — сторона счёта; субконто — `side` + пары |
| A8 | Регрессия | Существующие unit-тесты зелёные; `npm run build` |

---

## 7. Блоки работ следующего проекта (рекомендуемый порядок)

### B1 · Реестр источников
Перенос модели + UI загрузки/превью/`SourcePicker`. Блокер для всего остального.

### B2 · Субконто
Перенос `listSubcontoDictionaries` + `expandSubconto` + сохранение в реестр.

### B3 · Реестр правил ETL
Перенос schema правил, UI `RulesRegistry`, привязка 8 toolId к `etl.js`.

### B4 · Стандартные отчёты 1С (опционально)
Вернуть UI на `reports1c.js` без переписывания расчётов; Form-only recalc; диагностика `skippedDates`.

### B5 · Конструктор / drill-down (опционально)
Подключить `doubleEntry` + `reportBuilder` + `formulas`, если нужен pivot.

---

## 8. Вне скоупа / известные долги

- Серверное хранилище реестра и multi-user sync — нет.  
- DuckDB / серверный SQL — не используется.  
- UI конструктора отчётов и DrillDown — сняты; lib остаются.  
- Google Sheets — клиентский OAuth export результатов ETL (не полноценный sync).  

---

## 9. Артефакты для передачи команде

- Репозиторий / ветка / PR: см. шапку документа.  
- Ключевые пути: `src/lib/{sources,subconto,transformRules,etl,parse,reports1c,doubleEntry}.js`, `src/components/{SourcePicker,RulesRegistry,SourceUploader}.jsx`, `src/App.jsx`.  
- Тесты: `src/lib/*.test.js`.  
- Canvas-обзор ТЗ: см. ссылку в чате агента.

---

## 10. Краткая формулировка для kickoff следующего блока

> Перенести из fin-analyzer (ветка sources-registry-subconto) registry-first пайплайн: единый реестр таблиц → развёртывание субконто 1С с выбором видов → реестр именованных ETL-правил с SourcePicker. Библиотеку стандартных отчётов 1С (`reports1c.js`) и double-entry сохранить и при необходимости вернуть UI без переписывания правил периода/счетов/аналитики. Приёмка — по критериям A1–A8 и зелёным unit-тестам.
