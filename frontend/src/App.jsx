import { useEffect, useState } from 'react'
import { URLS, getJSON } from './api'
import { usePolling } from './hooks/usePolling'
import ServiceStatus from './components/ServiceStatus'
import PlotsOverview from './components/PlotsOverview'
import AlertsPanel from './components/AlertsPanel'
import TrendChart from './components/TrendChart'
import AnalysisStatus from './components/AnalysisStatus'
import ThresholdsPanel from './components/ThresholdsPanel'

const TABS = [
  { id: 'apercu', label: "Vue d'ensemble" },
  { id: 'mesures', label: 'Mesures' },
  { id: 'alertes', label: 'Alertes' },
  { id: 'config', label: 'Configuration' },
]

function tabFromHash() {
  const h = window.location.hash.slice(1)
  return TABS.some((t) => t.id === h) ? h : 'apercu'
}

export default function App() {
  const [tab, setTab] = useState(tabFromHash)

  // L'onglet est garde dans l'URL (#alertes) : un refresh ou un lien garde la meme vue
  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // Badge : nombre d'alertes critiques ouvertes (visible depuis tous les onglets)
  const { data: summary } = usePolling(() => getJSON(`${URLS.alert}/alerts/summary`), 5000)
  const criticalOpen = summary ? summary.critical_open : 0

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="bg-white shadow-sm">
        <div className="mx-auto max-w-6xl px-6 pt-5">
          <h1 className="text-2xl font-bold text-emerald-700">SmartAgri Monitor</h1>
          <p className="text-sm text-slate-500">Supervision des parcelles agricoles</p>

          <nav className="mt-4 flex gap-1 overflow-x-auto">
            {TABS.map((t) => (
              <a
                key={t.id}
                href={`#${t.id}`}
                className={`flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium transition ${
                  tab === t.id
                    ? 'border-emerald-600 text-emerald-700'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                {t.label}
                {t.id === 'alertes' && criticalOpen > 0 && (
                  <span className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-semibold text-white">
                    {criticalOpen}
                  </span>
                )}
              </a>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 p-6">
        {tab === 'apercu' && (
          <>
            <ServiceStatus />
            <PlotsOverview />
          </>
        )}
        {tab === 'mesures' && <TrendChart />}
        {tab === 'alertes' && <AlertsPanel />}
        {tab === 'config' && (
          <>
            <AnalysisStatus />
            <ThresholdsPanel />
          </>
        )}
      </main>
    </div>
  )
}