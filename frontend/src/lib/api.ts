import { useEffect, useState } from 'react'

export const API_URL = `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/v1`

export interface Law {
  id: string
  title: string
  short_name: string | null
  sections: number
  in_force_from: string | null
  ministry: string | null
  url: string | null
  replaced_by: string | null
}

export interface LawWithContents extends Law {
  contents: { number: string; title: string }[]
}

export interface Section {
  act: string
  act_title: string
  number: string
  title: string
  text: string
  footnote: string
  url: string | null
  page: number | null
  previous: string | null
  next: string | null
  counterpart: { relation: 'replaced_by' | 'replaces'; act: string; act_title: string; number: string } | null
}

export interface Comparison {
  old: Pick<Law, 'id' | 'title' | 'short_name'>
  new: Pick<Law, 'id' | 'title' | 'short_name'>
  pairs: { old: string; new: string; title: string }[]
}

const cache = new Map<string, unknown>()

/** Loads something from the backend and remembers it. No path, no request. */
export function useApi<T>(path: string | null) {
  const [result, setResult] = useState<{ path: string; error?: string } | null>(null)

  useEffect(() => {
    if (!path || cache.has(path)) return
    const controller = new AbortController()

    fetch(`${API_URL}${path}`, { signal: controller.signal })
      .then(async (response) => {
        const body = await response.json().catch(() => null)
        if (!response.ok) throw new Error(body?.detail ?? `The server returned an error (${response.status}).`)
        cache.set(path, body)
        setResult({ path })
      })
      .catch((error) => {
        if (controller.signal.aborted) return
        const unreachable = error instanceof TypeError
        setResult({ path, error: unreachable ? 'Could not reach the server. Is the backend running?' : error.message })
      })

    return () => controller.abort()
  }, [path])

  return {
    data: path ? (cache.get(path) as T | undefined) : undefined,
    error: result?.path === path ? result?.error : undefined,
  }
}

export const sectionPath = (act: string, number: string) =>
  `/laws/${act}/section?number=${encodeURIComponent(number)}`

export const lawLink = (act: string, number?: string) =>
  `/laws/${act}${number ? `?section=${encodeURIComponent(number)}` : ''}`

export function sectionCount({ id, sections }: Law) {
  if (id === 'constitution_of_india') return `${sections} articles and schedules`
  return `${sections} ${sections === 1 ? 'section' : 'sections'}`
}

/** "Article 21", "Section 103" or "Seventh Schedule". */
export function provision(actTitle: string, number: string) {
  if (!/^\d/.test(number)) return number
  return `${actTitle.includes('Constitution of India') ? 'Article' : 'Section'} ${number}`
}
