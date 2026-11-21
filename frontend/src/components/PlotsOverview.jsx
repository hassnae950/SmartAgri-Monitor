import { URLS, getJSON } from '../api'
import { usePolling } from '../hooks/usePolling'
import PlotCard from './PlotCard'

async function fetchOverview() {
  const [plots, latest] = await Promise.all([
    getJSON(`${URLS.collection}/plots`),
    getJSON(`${URLS.collection}/measurements/latest`),
  ])
  // Si Analysis est en panne, on affiche quand meme les valeurs (sans couleurs d'anomalie)
  const thresholds = await getJSON(`${URLS.analysis}/thresholds`).catch(() => [])
  return { plots, latest, thresholds }
}

export default function PlotsOverview() {
  const { data, error, updatedAt } = usePolling(fetchOverview, 5000)

  return (
    <section>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-800">Parcelles</h2>
        <span className="text-sm text-slate-500">
          {updatedAt ? `Derniere mise a jour : ${updatedAt.toLocaleTimeString()}` : 'Chargement...'}
        </span>
      </div>

      {error && (
        <div className="mb-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-800">
          Donnees non rafraichies : Data Collection injoignable ({error}).
          {data ? ' Affichage des dernieres valeurs connues.' : ''}
        </div>
      )}

      {data && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.plots.map((plot) => (
            <PlotCard
              key={plot.id}
              plot={plot}
              measurements={data.latest.filter((m) => m.plot_id === plot.id)}
              thresholds={data.thresholds}
            />
          ))}
        </div>
      )}
    </section>
  )
}