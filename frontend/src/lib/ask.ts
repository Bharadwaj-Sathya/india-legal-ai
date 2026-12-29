const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export interface Source {
  content: string
  act: string
  section: string
  title?: string | null
  page?: number | null
  url?: string | null
}

interface Handlers {
  signal: AbortSignal
  onSources: (sources: Source[]) => void
  onToken: (token: string) => void
}

/** Asks the backend and reports the answer as it is written. */
export async function ask(query: string, { signal, onSources, onToken }: Handlers) {
  const response = await fetch(`${API_BASE_URL}/api/v1/rag/query/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ query, k: 4 }),
    signal,
  })

  if (!response.ok || !response.body) {
    const detail = await response.json().then((body) => body.detail, () => null)
    throw new Error(typeof detail === 'string' ? detail : `The server returned an error (${response.status}).`)
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) return

    buffer += value
    const events = buffer.split('\n\n')
    buffer = events.pop() ?? ''

    for (const event of events) {
      const name = event.match(/^event: (.*)$/m)?.[1]
      const data = JSON.parse(event.match(/^data: (.*)$/m)?.[1] ?? 'null')

      if (name === 'sources') onSources(mergeParts(data))
      if (name === 'token') onToken(data)
      if (name === 'error') throw new Error(data)
    }
  }
}

/** A long section arrives in several parts; show it as one source. */
export function mergeParts(parts: Source[]): Source[] {
  const merged = new Map<string, Source>()

  for (const part of parts) {
    const key = `${part.act}|${part.section}`
    const known = merged.get(key)
    merged.set(key, known ? { ...known, content: `${known.content}\n\n${part.content}` } : part)
  }

  return [...merged.values()]
}

/** "Article 21", "Section 103" or "Seventh Schedule". */
export function citation({ act, section }: Source) {
  if (!/^\d/.test(section)) return section
  return `${act.includes('Constitution of India') ? 'Article' : 'Section'} ${section}`
}

/** The source that text such as "Section 318 (4), The Bharatiya..." refers to. */
export function findSource(text: string, sources: Source[]) {
  const number = text.match(/(?:Section|Article)\s+(\d+[A-Z]*)/)?.[1]
  const matches = sources.filter((source) => source.section === number)
  return matches.find((source) => text.includes(source.act.replace(/^The /, ''))) ?? matches[0]
}
