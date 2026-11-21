const LABELS = {
  TEMPERATURE: 'Temperature',
  AIR_HUMIDITY: 'Humidite air',
  SOIL_MOISTURE: 'Humidite sol',
}
const ORDER = ['TEMPERATURE', 'AIR_HUMIDITY', 'SOIL_MOISTURE']

// Seuil propre a la parcelle s'il existe, sinon seuil global (plot_id null)
function pickThreshold(thresholds, plotId, sensorType) {
  const candidates = thresholds.filter((t) => t.sensor_type === sensorType)
  return (
    candidates.find((t) => t.plot_id === plotId) ||
    candidates.find((t) => t.plot_id === null) ||
    null
  )
}

function ago(timestamp) {
  const s = Math.max(0, Math.round((Date.now() - new Date(timestamp).getTime()) / 1000))
  if (s < 60) return `il y a ${s} s`
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`
  return `il y a ${Math.round(s / 3600)} h`
}

export default function PlotCard({ plot, measurements, thresholds }) {
  const bySensorType = Object.fromEntries(measurements.map((m) => [m.sensor_type, m]))
  const anomalies = ORDER.filter((type) => {
    const m = bySensorType[type]
    const th = m && pickThreshold(thresholds, plot.id, type)
    return th && (m.value < th.min_value || m.value > th.max_value)
  }).length

  return (
    <div className="rounded-xl bg-white p-5 shadow">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-800">{plot.name}</h2>
          <p className="text-sm text-slate-500">
            {plot.crop_type} - {plot.location}
          </p>
        </div>
        <span
          className={`rounded-full px-2 py-1 text-xs font-medium ${
            anomalies > 0 ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-700'
          }`}
        >
          {anomalies > 0 ? `${anomalies} anomalie(s)` : 'Normal'}
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {ORDER.map((type) => {
          const m = bySensorType[type]
          if (!m) {
            return (
              <div key={type} className="flex justify-between text-sm text-slate-400">
                <span>{LABELS[type]}</span>
                <span>pas de mesure</span>
              </div>
            )
          }
          const th = pickThreshold(thresholds, plot.id, type)
          const out = th && (m.value < th.min_value || m.value > th.max_value)
          return (
            <div key={type} className="flex items-center justify-between">
              <div>
                <div className="text-sm text-slate-600">{LABELS[type]}</div>
                <div className="text-xs text-slate-400">
                  capteur {m.sensor_id} - {ago(m.timestamp)}
                </div>
              </div>
              <div className="text-right">
                <div className={`text-xl font-bold ${out ? 'text-red-600' : 'text-slate-800'}`}>
                  {m.value} {m.unit}
                </div>
                {out && (
                  <span className="text-xs font-semibold text-red-600">
                    {th.severity} (seuils {th.min_value} a {th.max_value})
                  </span>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}