import { useEffect, useRef, useState } from 'react'

// Appelle fetcher() tout de suite puis toutes les intervalMs.
// En cas d'erreur on GARDE les dernieres donnees (data) et on remplit error.
// deps : valeurs qui, si elles changent, relancent immediatement un chargement
// (ex. parcelle / capteur / fenetre choisis) et vident les anciennes donnees.
export function usePolling(fetcher, intervalMs = 5000, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [updatedAt, setUpdatedAt] = useState(null)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher
  const depsKey = JSON.stringify(deps)

  useEffect(() => {
    let cancelled = false
    setData(null)
    setError(null)

    async function run() {
      try {
        const result = await fetcherRef.current()
        if (cancelled) return
        setData(result)
        setError(null)
        setUpdatedAt(new Date())
      } catch (e) {
        if (!cancelled) setError(e.message || 'erreur')
      }
    }

    run()
    const timer = setInterval(run, intervalMs)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [intervalMs, depsKey])

  return { data, error, updatedAt }
}