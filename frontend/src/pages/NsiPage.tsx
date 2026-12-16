import { useEffect, useMemo, useState } from 'react'
import type { ColDef } from 'ag-grid-community'
import { api, type CustomFieldDef, type MappingProfile, type Material, type Product } from '../api'
import { DataGrid } from '../components/DataGrid'

export function NsiPage() {
  const [tab, setTab] = useState<'materials' | 'products' | 'counterparties' | 'statuses' | 'custom' | 'profiles'>(
    'materials',
  )
  const [materials, setMaterials] = useState<Material[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [counterparties, setCounterparties] = useState<object[]>([])
  const [pay, setPay] = useState<object[]>([])
  const [svc, setSvc] = useState<object[]>([])
  const [defs, setDefs] = useState<CustomFieldDef[]>([])
  const [profiles, setProfiles] = useState<MappingProfile[]>([])
  const [newField, setNewField] = useState({ entity: 'sales', field_key: '', label: '', data_type: 'string' })
  const [msg, setMsg] = useState('')

  const load = async () => {
    const [m, p, c, ps, ss, d, pr] = await Promise.all([
      api.materials(),
      api.products(),
      api.counterparties(),
      api.paymentStatuses(),
      api.serviceStatuses(),
      api.customDefs(),
      api.mappingProfiles(),
    ])
    setMaterials(m)
    setProducts(p)
    setCounterparties(c)
    setPay(ps)
    setSvc(ss)
    setDefs(d)
    setProfiles(pr)
  }

  useEffect(() => {
    void load().catch((e) => setMsg(String(e)))
  }, [])

  const materialCols = useMemo<ColDef[]>(
    () => [
      { field: 'id', editable: false, cellClass: 'cell-locked' },
      { field: 'code' },
      { field: 'name' },
      { field: 'unit_id' },
      { field: 'price_per_unit' },
      { field: 'is_active' },
    ],
    [],
  )
  const productCols = useMemo<ColDef[]>(
    () => [
      { field: 'id', editable: false, cellClass: 'cell-locked' },
      { field: 'code' },
      { field: 'name' },
      { field: 'material_id' },
      { field: 'raw_per_unit', headerName: 'Норма сырья' },
      { field: 'price_per_unit' },
      { field: 'cost_per_unit' },
    ],
    [],
  )

  return (
    <div className="space-y-4">
      <header>
        <h1 className="font-display text-3xl">НСИ и маппинг</h1>
        <p className="mt-1 text-sm text-[#5c6b66]">
          Справочники сырья, продукции, контрагентов, статусов. Свободные колонки (custom_fields) и профили
          AI-маппинга.
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        {(
          [
            ['materials', 'Сырьё'],
            ['products', 'Продукция'],
            ['counterparties', 'Контрагенты'],
            ['statuses', 'Статусы'],
            ['custom', 'Custom fields'],
            ['profiles', 'Профили маппинга'],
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

      {msg && <div className="text-sm text-[#5c6b66]">{msg}</div>}

      {tab === 'materials' && (
        <DataGrid
          rows={materials}
          columns={materialCols}
          onCellChanged={(row) =>
            void api
              .updateMaterial(Number(row.id), {
                code: String(row.code),
                name: String(row.name),
                unit_id: Number(row.unit_id),
                price_per_unit: Number(row.price_per_unit),
                is_active: Boolean(row.is_active),
              })
              .then(load)
          }
        />
      )}

      {tab === 'products' && (
        <DataGrid
          rows={products}
          columns={productCols}
          onCellChanged={(row) =>
            void api
              .updateProduct(Number(row.id), {
                code: String(row.code),
                name: String(row.name),
                unit_id: Number(row.unit_id),
                material_id: Number(row.material_id),
                raw_per_unit: Number(row.raw_per_unit),
                price_per_unit: Number(row.price_per_unit),
                cost_per_unit: Number(row.cost_per_unit),
                is_active: Boolean(row.is_active),
              })
              .then(load)
          }
        />
      )}

      {tab === 'counterparties' && (
        <DataGrid
          rows={counterparties as Record<string, unknown>[]}
          columns={[
            { field: 'id', editable: false, cellClass: 'cell-locked' },
            { field: 'code', editable: false },
            { field: 'name', editable: false },
            { field: 'kind', editable: false },
            { field: 'inn', editable: false },
          ]}
        />
      )}

      {tab === 'statuses' && (
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <h2 className="mb-2 font-medium">Статусы оплаты</h2>
            <DataGrid
              rows={pay as Record<string, unknown>[]}
              columns={[
                { field: 'id', editable: false },
                { field: 'code', editable: false },
                { field: 'name', editable: false },
              ]}
              height="280px"
            />
          </div>
          <div>
            <h2 className="mb-2 font-medium">Статусы услуг (Оказана / Не оказана)</h2>
            <DataGrid
              rows={svc as Record<string, unknown>[]}
              columns={[
                { field: 'id', editable: false },
                { field: 'code', editable: false },
                { field: 'name', editable: false },
              ]}
              height="280px"
            />
          </div>
        </div>
      )}

      {tab === 'custom' && (
        <div className="space-y-4">
          <form
            className="grid gap-2 rounded-xl border border-[#d9d0c0] bg-white/80 p-3 md:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault()
              void api.createCustomDef(newField).then(() => {
                setNewField({ entity: 'sales', field_key: '', label: '', data_type: 'string' })
                return load()
              })
            }}
          >
            <select
              className="rounded border border-[#d0c6b4] px-2 py-2"
              value={newField.entity}
              onChange={(e) => setNewField({ ...newField, entity: e.target.value })}
            >
              {['sales', 'production', 'warehouse', 'services', 'bank'].map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
            </select>
            <input
              className="rounded border border-[#d0c6b4] px-2 py-2"
              placeholder="field_key"
              value={newField.field_key}
              onChange={(e) => setNewField({ ...newField, field_key: e.target.value })}
              required
            />
            <input
              className="rounded border border-[#d0c6b4] px-2 py-2"
              placeholder="Подпись"
              value={newField.label}
              onChange={(e) => setNewField({ ...newField, label: e.target.value })}
              required
            />
            <select
              className="rounded border border-[#d0c6b4] px-2 py-2"
              value={newField.data_type}
              onChange={(e) => setNewField({ ...newField, data_type: e.target.value })}
            >
              <option value="string">string</option>
              <option value="number">number</option>
              <option value="date">date</option>
              <option value="bool">bool</option>
            </select>
            <button type="submit" className="rounded-lg bg-[var(--color-accent)] text-white">
              Добавить колонку
            </button>
          </form>
          <DataGrid
            rows={defs}
            columns={[
              { field: 'id', editable: false, cellClass: 'cell-locked' },
              { field: 'entity', editable: false },
              { field: 'field_key', editable: false },
              { field: 'label', editable: false },
              { field: 'data_type', editable: false },
              {
                field: 'id',
                headerName: 'Удалить',
                editable: false,
                cellRenderer: (p: { value: number }) => (
                  <button
                    type="button"
                    className="text-[#8a2e24]"
                    onClick={() => void api.deleteCustomDef(p.value).then(load)}
                  >
                    удалить
                  </button>
                ),
              },
            ]}
          />
        </div>
      )}

      {tab === 'profiles' && (
        <DataGrid
          rows={profiles as unknown as Record<string, unknown>[]}
          columns={[
            { field: 'id', editable: false },
            { field: 'name', editable: false },
            { field: 'entity', editable: false },
            {
              field: 'mapping_json',
              editable: false,
              valueFormatter: (p) => JSON.stringify(p.value),
            },
            { field: 'created_at', editable: false },
          ]}
        />
      )}
    </div>
  )
}
