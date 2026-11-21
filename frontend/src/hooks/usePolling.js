import { useEffect, useRef, useState } from 'react'

// Appelle fetcher() tout de suite puis toutes les intervalMs.
// En cas d'erreur on GARDE les dernieres donnees (data) et on remplit error.
export function usePolling(fetcher, intervalMs = 5000) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [updatedAt, setUpdatedAt] = useState(null)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  useEffect(() => {
    let cancelled = false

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
  }, [intervalMs])

  return { data, error, updatedAt }
}