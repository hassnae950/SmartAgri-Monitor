// Adresses des 3 services (modifiables via un fichier .env : VITE_COLLECTION_URL, etc.)
export const URLS = {
  collection: import.meta.env.VITE_COLLECTION_URL ?? 'http://localhost:8001',
  analysis: import.meta.env.VITE_ANALYSIS_URL ?? 'http://localhost:8002',
  alert: import.meta.env.VITE_ALERT_URL ?? 'http://localhost:8003',
}

// fetch JSON avec timeout (3 s par defaut) : leve une erreur si le service ne repond pas
export async function getJSON(url, { timeoutMs = 3000 } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(url, { signal: controller.signal })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return await res.json()
  } finally {
    clearTimeout(timer)
  }
}