import { AgGridReact } from 'ag-grid-react'
import type { ColDef, CellValueChangedEvent } from 'ag-grid-community'
import { AllCommunityModule, ModuleRegistry, provideGlobalGridOptions } from 'ag-grid-community'
import { useMemo } from 'react'

ModuleRegistry.registerModules([AllCommunityModule])
provideGlobalGridOptions({ theme: 'legacy' })

type Props = {
  rows: Record<string, unknown>[]
  columns: ColDef[]
  onCellChanged?: (row: Record<string, unknown>, field: string, value: unknown) => void
  height?: string
  getRowClass?: (params: { data?: Record<string, unknown> }) => string | undefined
}

export function DataGrid({ rows, columns, onCellChanged, height = '560px', getRowClass }: Props) {
  const defaultColDef = useMemo<ColDef>(
    () => ({
      sortable: true,
      filter: true,
      resizable: true,
      editable: true,
      minWidth: 110,
      flex: 1,
    }),
    [],
  )

  return (
    <div className="ag-theme-quartz w-full overflow-hidden rounded-xl border border-[#d9d0c0]" style={{ height }}>
      <AgGridReact
        rowData={rows}
        columnDefs={columns}
        defaultColDef={defaultColDef}
        animateRows
        getRowId={(p) => String(p.data?.id ?? JSON.stringify(p.data))}
        getRowClass={getRowClass}
        onCellValueChanged={(e: CellValueChangedEvent) => {
          if (!onCellChanged || !e.data || !e.colDef.field) return
          onCellChanged(e.data as Record<string, unknown>, e.colDef.field, e.newValue)
        }}
        stopEditingWhenCellsLoseFocus
      />
    </div>
  )
}
