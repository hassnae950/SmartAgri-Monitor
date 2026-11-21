import { useEffect, useState } from 'react'
import { URLS, getJSON, sendJSON } from '../api'
import { usePolling } from '../hooks/usePolling'

const SENSOR_LABELS = {
  TEMPERATURE: 'Temperature',
  AIR_HUMIDITY: 'Humidite air',
  SOIL_MOISTURE: 'Humidite sol',
}
const input = 'w-24 rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm'
const selectCls = 'rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm'

async function fetchThresholds() {
  const thresholds = await getJSON(`${URLS.analysis}/thresholds`)
  const plots = await getJSON(`${URLS.collection}/plots`).catch(() => [])
  return { thresholds, plots }
}

function explain(e) {
  if (e.message === 'HTTP 422') return 'Valeurs invalides (min doit etre inferieur a max).'
  return `Echec de l'enregistrement (${e.message}). Analysis Service est-il joignable ?`
}

function ThresholdRow({ t, plotName, onSaved, onError }) {
  const [min, setMin] = useState(String(t.min_value))
  const [max, setMax] = useState(String(t.max_value))
  const [severity, setSeverity] = useState(t.severity)
  const [saving, setSaving] = useState(false)

  // Si la valeur change cote serveur, on remet le brouillon a jour
  useEffect(() => {
    setMin(String(t.min_value))
    setMax(String(t.max_value))
    setSeverity(t.severity)
  }, [t.min_value, t.max_value, t.severity])

  const nMin = Number(min)
  const nMax = Number(max)
  const valid = min !== '' && max !== '' && Number.isFinite(nMin) && Number.isFinite(nMax) && nMin < nMax
  const dirty = nMin !== t.min_value || nMax !== t.max_value || severity !== t.severity

  async function save() {
    setSaving(true)
    onError(null)
    try {
      await sendJSON(`${URLS.analysis}/thresholds/${t.id}`, 'PUT', {
        min_value: nMin,
        max_value: nMax,
        severity,
      })
      await onSaved()
    } catch (e) {
      onError(explain(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <tr className="border-t border-slate-100">
      <td className="px-4 py-2">{SENSOR_LABELS[t.sensor_type] ?? t.sensor_type}</td>
      <td className="px-4 py-2 text-slate-600">{t.plot_id === null ? 'Global' : plotName(t.plot_id)}</td>
      <td className="px-4 py-2">
        <input className={input} type="number" step="any" value={min} onChange={(e) => setMin(e.target.value)} />
      </td>
      <td className="px-4 py-2">
        <input className={input} type="number" step="any" value={max} onChange={(e) => setMax(e.target.value)} />
      </td>
      <td className="px-4 py-2">
        <select className={selectCls} value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="WARNING">WARNING</option>
          <option value="CRITICAL">CRITICAL</option>
        </select>
      </td>
      <td className="px-4 py-2 text-right">
        <button
          onClick={save}
          disabled={!dirty || !valid || saving}
          className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
        >
          {saving ? '...' : 'Enregistrer'}
        </button>
        {dirty && !valid && <div className="mt-1 text-xs text-red-600">min doit etre &lt; max</div>}
      </td>
    </tr>
  )
}

function NewThresholdForm({ plots, onCreated, onError }) {
  const [plotId, setPlotId] = useState('')
  const [sensorType, setSensorType] = useState('TEMPERATURE')
  const [min, setMin] = useState('')
  const [max, setMax] = useState('')
  const [severity, setSeverity] = useState('WARNING')
  const [saving, setSaving] = useState(false)

  const nMin = Number(min)
  const nMax = Number(max)
  const valid = plotId !== '' && min !== '' && max !== '' && nMin < nMax

  async function create() {
    setSaving(true)
    onError(null)
    try {
      await sendJSON(`${URLS.analysis}/thresholds`, 'POST', {
        sensor_type: sensorType,
        min_value: nMin,
        max_value: nMax,
        severity,
        plot_id: Number(plotId),
      })
      setMin('')
      setMax('')
      await onCreated()
    } catch (e) {
      onError(explain(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mt-4 rounded-xl bg-white p-4 shadow">
      <h3 className="mb-3 font-semibold text-slate-800">Ajouter un seuil pour une parcelle</h3>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm text-slate-500">
          Parcelle
          <select className={`${selectCls} mt-1 block`} value={plotId} onChange={(e) => setPlotId(e.target.value)}>
            <option value="">Choisir...</option>
            {plots.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-500">
          Capteur
          <select className={`${selectCls} mt-1 block`} value={sensorType} onChange={(e) => setSensorType(e.target.value)}>
            {Object.entries(SENSOR_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-500">
          Min
          <input className={`${input} mt-1 block`} type="number" step="any" value={min} onChange={(e) => setMin(e.target.value)} />
        </label>
        <label className="text-sm text-slate-500">
          Max
          <input className={`${input} mt-1 block`} type="number" step="any" value={max} onChange={(e) => setMax(e.target.value)} />
        </label>
        <label className="text-sm text-slate-500">
          Severite
          <select className={`${selectCls} mt-1 block`} value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
        </label>
        <button
          onClick={create}
          disabled={!valid || saving}
          className="rounded-lg bg-emerald-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
        >
          {saving ? '...' : 'Ajouter'}
        </button>
      </div>
      <p className="mt-2 text-xs text-slate-400">
        Un seuil de parcelle est prioritaire sur le seuil global pour le meme type de capteur.
      </p>
    </div>
  )
}

export default function ThresholdsPanel() {
  const { data, error, refresh } = usePolling(fetchThresholds, 10000)
  const [actionError, setActionError] = useState(null)

  const plots = data?.plots ?? []
  const plotName = (id) => plots.find((p) => p.id === id)?.name ?? `Parcelle ${id}`

  return (
    <section>
      <h2 className="mb-1 text-xl font-semibold text-slate-800">Seuils d'alerte</h2>
      <p className="mb-3 text-sm text-slate-500">
        Une modification s'applique aux nouvelles mesures analysees ; les alertes deja creees ne changent pas.
      </p>

      {error && (
        <div className="mb-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-800">
          Analysis Service injoignable ({error}).
        </div>
      )}
      {actionError && <div className="mb-3 rounded-lg bg-red-100 p-3 text-sm text-red-700">{actionError}</div>}

      <div className="overflow-x-auto rounded-xl bg-white shadow">
        {!data ? (
          <div className="p-8 text-center text-slate-400">Chargement...</div>
        ) : (
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">Capteur</th>
                <th className="px-4 py-2 font-medium">Portee</th>
                <th className="px-4 py-2 font-medium">Min</th>
                <th className="px-4 py-2 font-medium">Max</th>
                <th className="px-4 py-2 font-medium">Severite</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.thresholds.map((t) => (
                <ThresholdRow key={t.id} t={t} plotName={plotName} onSaved={refresh} onError={setActionError} />
              ))}
            </tbody>
          </table>
        )}
      </div>

      {data && <NewThresholdForm plots={plots} onCreated={refresh} onError={setActionError} />}
    </section>
  )
}