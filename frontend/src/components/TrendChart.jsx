import { useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { URLS, getJSON } from '../api'
import { usePolling } from '../hooks/usePolling'

const TYPES = [
  { key: 'TEMPERATURE', label: 'Temperature', color: '#ea580c' },
  { key: 'AIR_HUMIDITY', label: 'Humidite air', color: '#0284c7' },
  { key: 'SOIL_MOISTURE', label: 'Humidite sol', color: '#16a34a' },
]
const RANGES = [
  { minutes: 5, label: '5 min' },
  { minutes: 15, label: '15 min' },
  { minutes: 60, label: '1 h' },
]

function pickThreshold(thresholds, plotId, sensorType) {
  const candidates = thresholds.filter((t) => t.sensor_type === sensorType)
  return (
    candidates.find((t) => t.plot_id === plotId) ||
    candidates.find((t) => t.plot_id === null) ||
    null
  )
}

async function fetchTrend({ plotId, type, minutes }) {
  const [plots, latest] = await Promise.all([
    getJSON(`${URLS.collection}/plots`),
    getJSON(`${URLS.collection}/measurements/latest?plot_id=${plotId}`),
  ])
  const thresholds = await getJSON(`${URLS.analysis}/thresholds`).catch(() => [])
  const th = pickThreshold(thresholds, plotId, type)

  const sensor = latest.find((m) => m.sensor_type === type)
  if (!sensor) return { plots, th, points: [], unit: '' }

  const since = new Date(Date.now() - minutes * 60 * 1000).toISOString()
  const url =
    `${URLS.collection}/measurements?sensor_id=${sensor.sensor_id}` +
    `&since=${encodeURIComponent(since)}&limit=1000&order=desc`
  const rows = await getJSON(url, { timeoutMs: 5000 })

  const points = rows
    .map((m) => {
      const out = th && (m.value < th.min_value || m.value > th.max_value)
      return {
        t: new Date(m.timestamp).getTime(),
        value: m.value,
        anomaly: out ? m.value : null,
      }
    })
    .reverse() // ordre chronologique
  return { plots, th, points, unit: sensor.unit }
}

export default function TrendChart() {
  const [plotId, setPlotId] = useState(1)
  const [type, setType] = useState('TEMPERATURE')
  const [minutes, setMinutes] = useState(15)

  const { data, error } = usePolling(
    () => fetchTrend({ plotId, type, minutes }),
    5000,
    [plotId, type, minutes],
  )

  const typeInfo = TYPES.find((t) => t.key === type)
  const points = data?.points ?? []
  const th = data?.th ?? null
  const values = points.map((p) => p.value)
  const nbAnomalies = points.filter((p) => p.anomaly !== null).length
  const min = values.length ? Math.min(...values) : null
  const max = values.length ? Math.max(...values) : null
  const avg = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null

  const fmtTime = (ms) =>
    new Date(ms).toLocaleTimeString('fr-FR', {
      hour: '2-digit',
      minute: '2-digit',
      second: minutes <= 15 ? '2-digit' : undefined,
    })

  const pill = (active) =>
    `rounded-full px-3 py-1 text-sm font-medium transition ${
      active ? 'bg-emerald-600 text-white' : 'bg-white text-slate-600 shadow hover:bg-slate-50'
    }`

  return (
    <section>
      <h2 className="mb-3 text-xl font-semibold text-slate-800">Evolution des mesures</h2>

      <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-2">
        <div className="flex flex-wrap gap-2">
          {(data?.plots ?? [{ id: 1, name: 'Parcelle 1' }]).map((p) => (
            <button key={p.id} className={pill(p.id === plotId)} onClick={() => setPlotId(p.id)}>
              {p.name}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          {TYPES.map((t) => (
            <button key={t.key} className={pill(t.key === type)} onClick={() => setType(t.key)}>
              {t.label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          {RANGES.map((r) => (
            <button
              key={r.minutes}
              className={pill(r.minutes === minutes)}
              onClick={() => setMinutes(r.minutes)}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="mb-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-800">
          Impossible de charger les mesures ({error}).
        </div>
      )}

      <div className="rounded-xl bg-white p-4 shadow">
        {!data ? (
          <div className="flex h-80 items-center justify-center text-slate-400">Chargement...</div>
        ) : points.length === 0 ? (
          <div className="flex h-80 items-center justify-center text-slate-400">
            Aucune mesure sur cette fenetre (le simulateur tourne-t-il ?)
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={points} margin={{ top: 10, right: 20, bottom: 5, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                dataKey="t"
                type="number"
                scale="time"
                domain={['dataMin', 'dataMax']}
                tickFormatter={fmtTime}
                tick={{ fontSize: 12 }}
              />
              <YAxis
                unit={` ${data.unit}`}
                tick={{ fontSize: 12 }}
                domain={[
                  (dMin) => Math.floor(Math.min(dMin, th ? th.min_value : dMin) - 1),
                  (dMax) => Math.ceil(Math.max(dMax, th ? th.max_value : dMax) + 1),
                ]}
              />
              <Tooltip
                labelFormatter={fmtTime}
                formatter={(v) => `${v} ${data.unit}`}
              />
              {th && (
                <ReferenceLine
                  y={th.min_value}
                  stroke="#dc2626"
                  strokeDasharray="5 5"
                  label={{ value: `min ${th.min_value}`, fontSize: 11, fill: '#dc2626', position: 'insideBottomLeft' }}
                />
              )}
              {th && (
                <ReferenceLine
                  y={th.max_value}
                  stroke="#dc2626"
                  strokeDasharray="5 5"
                  label={{ value: `max ${th.max_value}`, fontSize: 11, fill: '#dc2626', position: 'insideTopLeft' }}
                />
              )}
              <Line
                type="monotone"
                dataKey="value"
                name={typeInfo.label}
                stroke={typeInfo.color}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                dataKey="anomaly"
                name="Anomalie"
                stroke="none"
                dot={{ r: 4, fill: '#dc2626', stroke: '#dc2626' }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        )}

        {points.length > 0 && (
          <div className="mt-3 grid grid-cols-2 gap-3 text-center text-sm sm:grid-cols-5">
            <Stat label="Mesures" value={points.length} />
            <Stat label="Min" value={`${min.toFixed(2)} ${data.unit}`} />
            <Stat label="Moyenne" value={`${avg.toFixed(2)} ${data.unit}`} />
            <Stat label="Max" value={`${max.toFixed(2)} ${data.unit}`} />
            <Stat label="Anomalies" value={nbAnomalies} danger={nbAnomalies > 0} />
          </div>
        )}
      </div>
    </section>
  )
}

function Stat({ label, value, danger }) {
  return (
    <div className="rounded-lg bg-slate-50 p-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`font-semibold ${danger ? 'text-red-600' : 'text-slate-800'}`}>{value}</div>
    </div>
  )
}