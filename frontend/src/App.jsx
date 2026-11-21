import ServiceStatus from './components/ServiceStatus'
import PlotsOverview from './components/PlotsOverview'
import AlertsPanel from './components/AlertsPanel'
import TrendChart from './components/TrendChart'
import AnalysisStatus from './components/AnalysisStatus'
import ThresholdsPanel from './components/ThresholdsPanel'

export default function App() {
  return (
    <div className="min-h-screen bg-slate-100 p-6 md:p-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold text-emerald-700">SmartAgri Monitor</h1>
        <p className="text-slate-600">Supervision des parcelles agricoles</p>
      </header>

      <div className="space-y-8">
        <ServiceStatus />
        <PlotsOverview />
        <AlertsPanel />
        <TrendChart />
        <AnalysisStatus />
        <ThresholdsPanel />
      </div>
    </div>
  )
}