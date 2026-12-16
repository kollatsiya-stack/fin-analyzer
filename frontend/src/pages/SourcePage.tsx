import { ExcelWorkbook } from '../components/ExcelWorkbook'

type SourceKind = 'sales' | 'production' | 'warehouse' | 'services' | 'bank'

const META: Record<SourceKind, { title: string; hint: string }> = {
  sales: {
    title: 'Продажи',
    hint: 'Книга Excel с листами «Данные», «Анализ», «Правила». Выручка в ядре пересчитывается на бэкенде при синхронизации.',
  },
  production: {
    title: 'Производство',
    hint: 'Сырьё = выпуск × норма. Системные колонки raw_* защищены; добавляйте свои листы и формулы.',
  },
  warehouse: {
    title: 'Склад',
    hint: 'Расчётный остаток vs факт. Аномалии подсвечены. Мягкие предупреждения без блокировки.',
  },
  services: {
    title: 'Казначейство / Услуги',
    hint: 'Только услуги. Статус оказания — после банка. Маршрут Оказана→расход / Не оказана→ДЗ.',
  },
  bank: {
    title: 'Банковские выписки',
    hint: 'Сверка с услугами через AI/кнопку на старых API; здесь — Excel-книга выписок с формулами.',
  },
}

export function SourcePage({ kind }: { kind: SourceKind }) {
  const meta = META[kind]
  return <ExcelWorkbook entity={kind} title={meta.title} hint={meta.hint} />
}
