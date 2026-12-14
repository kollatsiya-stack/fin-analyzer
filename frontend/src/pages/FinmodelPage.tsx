import { ExcelWorkbook } from '../components/ExcelWorkbook'

export function FinmodelPage() {
  return (
    <ExcelWorkbook
      entity="finmodel"
      title="Финансовая модель"
      hint="Книга Excel: P&L, Cashflow, Сырьё, ДЗ услуг, План-Факт и лист KPI с формулами. Сценарии применяются при «Из данных БД»."
      showFinmodelControls
    />
  )
}
