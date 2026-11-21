import { useState } from 'react'
import { URLS, getJSON, sendJSON } from '../api'
import { usePolling } from '../hooks/usePolling'

const PAGE = 20
const SENSOR_LABELS = {
  TEMPERATURE: 'Temperature',
  AIR_HUMIDITY: 'Humidite air',
  SOIL_MOISTURE: 'Humidite sol',
}

async function fetchAlerts({ status, severity, plotId, limit }) {
  const params = new URLSearchParams({ limit: String(limit) })
  if (status) params.set('status', status)
  if (severity) params.set('severity', severity)
  if (plotId) params.set('plot_id', plotId)

  const [alerts, summary] = await Promise.all([
    getJSON(`${URLS.alert}/alerts?${params}`),
    getJSON(`${URLS.alert}/alerts/summary`),
  ])
  // Les noms de parcelles viennent de Collection : s'il est en panne, on affiche "Parcelle N"
  const plots = await getJSON(`${URLS.collection}/plots`).catch(() => [])
  return { alerts, summary, plots }
}

function Counter({ label, value, color }) {
  return (
    <div className="rounded-xl bg-white p-4 shadow">
      <div className="text-sm text-slate-500">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${color}`}>{value}</div>
    </div>
  )
}

export default function AlertsPanel() {
  const [status, setStatus] = useState('OPEN')
  const [severity, setSeverity] = useState('')
  const [plotId, setPlotId] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [busyId, setBusyId] = useState(null)
  const [actionError, setActionError] = useState(null)

  const { data, error, refresh } = usePolling(
    () => fetchAlerts({ status, severity, plotId, limit }),
    5000,
    [status, severity, plotId, limit],
  )

  const plotName = (id) => data?.plots.find((p) => p.id === id)?.name ?? `Parcelle ${id}`

  async function resolve(id) {
    setBusyId(id)
    setActionError(null)
    try {
      await sendJSON(`${URLS.alert}/alerts/${id}/resolve`, 'PATCH')
      await refresh()
    } catch (e) {
      setActionError(`Impossible de resoudre l'alerte ${id} (${e.message}). Alert Service est-il joignable ?`)
    } finally {
      setBusyId(null)
    }
  }

  function changeFilter(setter) {
    return (e) => {
      setter(e.target.value)
      setLimit(PAGE)
    }
  }

  const select = 'rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm'
  const s = data?.summary

  return (
    <section>
      <h2 className="mb-3 text-xl font-semibold text-slate-800">Alertes</h2>

      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Counter label="Ouvertes" value={s ? s.open : '...'} color="text-slate-800" />
        <Counter label="Critiques ouvertes" value={s ? s.critical_open : '...'} color="text-red-600" />
        <Counter label="Warnings ouvertes" value={s ? s.warning_open : '...'} color="text-amber-600" />
        <Counter label="Resolues" value={s ? s.resolved : '...'} color="text-emerald-600" />
        <Counter label="Total" value={s ? s.total : '...'} color="text-slate-800" />
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <select className={select} value={status} onChange={changeFilter(setStatus)}>
          <option value="OPEN">Ouvertes</option>
          <option value="RESOLVED">Resolues</option>
          <option value="">Toutes</option>
        </select>
        <select className={select} value={severity} onChange={changeFilter(setSeverity)}>
          <option value="">Toutes severites</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="WARNING">WARNING</option>
        </select>
        <select className={select} value={plotId} onChange={changeFilter(setPlotId)}>
          <option value="">Toutes parcelles</option>
          {(data?.plots ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="mb-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-800">
          Alert Service injoignable ({error}).
          {data ? ' Affichage des dernieres alertes connues.' : ''}
        </div>
      )}
      {actionError && (
        <div className="mb-3 rounded-lg bg-red-100 p-3 text-sm text-red-700">{actionError}</div>
      )}

      <div className="overflow-x-auto rounded-xl bg-white shadow">
        {!data ? (
          <div className="p-8 text-center text-slate-400">Chargement...</div>
        ) : data.alerts.length === 0 ? (
          <div className="p-8 text-center text-slate-400">Aucune alerte pour ces filtres.</div>
        ) : (
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">Date</th>
                <th className="px-4 py-2 font-medium">Parcelle</th>
                <th className="px-4 py-2 font-medium">Valeur</th>
                <th className="px-4 py-2 font-medium">Severite</th>
                <th className="px-4 py-2 font-medium">Message</th>
                <th className="px-4 py-2 font-medium">Statut</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.alerts.map((a) => (
                <tr key={a.id} className="border-t border-slate-100">
                  <td className="whitespace-nowrap px-4 py-2 text-slate-600">
                    {new Date(a.created_at).toLocaleString('fr-FR')}
                  </td>
                  <td className="px-4 py-2">
                    {plotName(a.plot_id)}
                    <div className="text-xs text-slate-400">capteur {a.sensor_id}</div>
                  </td>
                  <td className="px-4 py-2 font-semibold">{a.measurement_value}</td>
                  <td className="px-4 py-2">
                    <span
                      className={`rounded-full px-2 py-1 text-xs font-semibold ${
                        a.severity === 'CRITICAL'
                          ? 'bg-red-100 text-red-700'
                          : 'bg-amber-100 text-amber-700'
                      }`}
                    >
                      {a.severity}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-slate-600">{a.message}</td>
                  <td className="px-4 py-2">
                    <span className={a.status === 'OPEN' ? 'text-slate-800' : 'text-emerald-600'}>
                      {a.status === 'OPEN' ? 'Ouverte' : 'Resolue'}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-right">
                    {a.status === 'OPEN' && (
                      <button
                        onClick={() => resolve(a.id)}
                        disabled={busyId === a.id}
                        className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        {busyId === a.id ? '...' : 'Resoudre'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {data && data.alerts.length >= limit && (
        <div className="mt-3 text-center">
          <button
            onClick={() => setLimit(limit + PAGE)}
            className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-600 shadow hover:bg-slate-50"
          >
            Voir plus
          </button>
        </div>
      )}
    </section>
  )
}