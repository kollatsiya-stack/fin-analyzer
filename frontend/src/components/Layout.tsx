import { NavLink, Outlet } from 'react-router-dom'
import {
  BarChart3,
  Building2,
  Database,
  FileSpreadsheet,
  Landmark,
  MessageSquareText,
  Package,
  Truck,
  Warehouse,
} from 'lucide-react'

const nav = [
  { to: '/', label: 'Финмодель', icon: BarChart3 },
  { to: '/sales', label: 'Продажи', icon: Truck },
  { to: '/production', label: 'Производство', icon: Package },
  { to: '/warehouse', label: 'Склад', icon: Warehouse },
  { to: '/services', label: 'Казначейство', icon: Landmark },
  { to: '/bank', label: 'Банк', icon: Building2 },
  { to: '/import', label: 'Импорт Excel', icon: FileSpreadsheet },
  { to: '/nsi', label: 'Маппинг / ETL / НСИ', icon: Database },
  { to: '/ai', label: 'AI-сигналы', icon: MessageSquareText },
]

export function Layout() {
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-64 shrink-0 flex-col bg-[var(--color-panel)] text-[#e8efe9]">
        <div className="border-b border-white/10 px-5 py-6">
          <div className="font-display text-2xl leading-none tracking-tight text-white">Финмодель</div>
          <p className="mt-2 text-xs text-[#9db0a8]">Химия / полимеры · On-Premise MVP</p>
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {nav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${
                  isActive
                    ? 'bg-[var(--color-accent)] text-white shadow-sm'
                    : 'text-[#c5d4cd] hover:bg-white/5 hover:text-white'
                }`
              }
            >
              <item.icon size={16} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/10 px-5 py-4 text-[11px] text-[#8fa097]">
          Каждый раздел — книга Excel (листы + формулы)
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-6 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
