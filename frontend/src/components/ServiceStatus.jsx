import { URLS, getJSON } from '../api'
import { usePolling } from '../hooks/usePolling'

const SERVICES = [
  { key: 'collection', label: 'Data Collection', url: URLS.collection },
  { key: 'analysis', label: 'Analysis', url: URLS.analysis },
  { key: 'alert', label: 'Alert', url: URLS.alert },
]

async function checkAll() {
  const results = await Promise.all(
    SERVICES.map(async (s) => {
      try {
        await getJSON(`${s.url}/health`)
        return [s.key, true]
      } catch {
        return [s.key, false]
      }
    }),
  )
  return Object.fromEntries(results)
}

export default function ServiceStatus() {
  const { data: health } = usePolling(checkAll, 5000)

  return (
    <div className="grid gap-4 sm:grid-cols-3">
      {SERVICES.map((s) => {
        const known = health && s.key in health
        const up = known && health[s.key]
        return (
          <div key={s.key} className="rounded-xl bg-white p-4 shadow">
            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-500">{s.label}</span>
              <span
                className={`text-sm font-semibold ${
                  !known ? 'text-slate-400' : up ? 'text-emerald-600' : 'text-red-600'
                }`}
              >
                {!known ? '...' : up ? 'UP' : 'DOWN'}
              </span>
            </div>
            <div className="mt-1 text-xs text-slate-400">{s.url}</div>
          </div>
        )
      })}
    </div>
  )
}