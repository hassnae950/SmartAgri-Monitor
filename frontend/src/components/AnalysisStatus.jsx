import { URLS, getJSON } from '../api'
import { usePolling } from '../hooks/usePolling'

async function fetchStatus() {
  const status = await getJSON(`${URLS.analysis}/status`)
  // Dernier id connu chez Collection, pour calculer le "retard" d'Analysis
  const latest = await getJSON(`${URLS.collection}/measurements?limit=1&order=desc`).catch(() => null)
  const lastId = latest && latest.length > 0 ? latest[0].id : null
  return { status, lastId }
}

function Flag({ label, up }) {
  const known = up !== null && up !== undefined
  return (
    <div className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
      <span className="text-sm text-slate-600">{label}</span>
      <span
        className={`text-sm font-semibold ${
          !known ? 'text-slate-400' : up ? 'text-emerald-600' : 'text-red-600'
        }`}
      >
        {!known ? '...' : up ? 'UP' : 'DOWN'}
      </span>
    </div>
  )
}

function Item({ label, value, danger }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`font-semibold ${danger ? 'text-red-600' : 'text-slate-800'}`}>{value}</div>
    </div>
  )
}

function ago(iso) {
  if (!iso) return '-'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 60) return `il y a ${s} s`
  return `il y a ${Math.round(s / 60)} min`
}

export default function AnalysisStatus() {
  const { data, error } = usePolling(fetchStatus, 5000)
  const st = data?.status
  const lag = data && data.lastId !== null ? Math.max(0, data.lastId - st.last_measurement_id) : null

  return (
    <section>
      <h2 className="mb-3 text-xl font-semibold text-slate-800">Analysis Service</h2>

      {error && (
        <div className="mb-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-800">
          Analysis Service injoignable ({error}).
          {data ? ' Dernier etat connu affiche ci-dessous.' : ''}
        </div>
      )}

      {!st ? (
        <div className="rounded-xl bg-white p-6 text-slate-400 shadow">Chargement...</div>
      ) : (
        <div className="rounded-xl bg-white p-5 shadow">
          <div className="grid gap-3 sm:grid-cols-2">
            <Flag label="Analysis voit Data Collection" up={st.collection_up} />
            <Flag label="Analysis voit Alert Service" up={st.alert_up} />
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-5">
            <Item label="Curseur (derniere mesure analysee)" value={st.last_measurement_id} />
            <Item
              label="Retard (mesures en attente)"
              value={lag === null ? '?' : lag}
              danger={lag !== null && lag > 50}
            />
            <Item label="Mesures analysees" value={st.measurements_analyzed} />
            <Item label="Alertes envoyees" value={st.alerts_sent} />
            <Item label="Dernier cycle" value={ago(st.last_run_at)} />
          </div>

          <div className="mt-3 text-sm">
            <span className="text-slate-500">Derniere erreur : </span>
            {st.last_error ? (
              <span className="font-medium text-red-600">{st.last_error}</span>
            ) : (
              <span className="text-emerald-600">aucune</span>
            )}
          </div>
        </div>
      )}
    </section>
  )
}