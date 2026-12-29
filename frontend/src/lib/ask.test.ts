import { afterEach, describe, expect, it, vi } from 'vitest'
import { ask, citation, findSource, mergeParts, type Source } from './ask'

const BNS = 'The Bharatiya Nyaya Sanhita, 2023'
const source = (section: string, act = BNS, content = 'text'): Source => ({ act, section, content })

afterEach(() => vi.unstubAllGlobals())

function reply(chunks: string[]) {
  const encoder = new TextEncoder()
  vi.stubGlobal('fetch', async () => new Response(new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)))
      controller.close()
    },
  })))
}

describe('ask', () => {
  it('reads events even when they arrive split across chunks', async () => {
    reply([`event: sources\ndata: ${JSON.stringify([source('103')])}\n\neve`, 'nt: token\ndata: "Hel', 'lo\\n"\n\nevent: done\ndata: {}\n\n'])
    const onSources = vi.fn(), onToken = vi.fn()
    await ask('q', { signal: new AbortController().signal, onSources, onToken })
    expect(onSources.mock.calls[0][0]).toHaveLength(1)
    expect(onToken.mock.calls).toEqual([['Hello\n']])
  })

  it('reports an error sent in the stream', async () => {
    reply(['event: error\ndata: "Is Ollama running?"\n\n'])
    const handlers = { signal: new AbortController().signal, onSources: vi.fn(), onToken: vi.fn() }
    await expect(ask('q', handlers)).rejects.toThrow('Is Ollama running?')
  })
})

describe('sources', () => {
  it('joins the parts of one section', () => {
    const merged = mergeParts([source('103', BNS, 'a'), source('104'), source('103', BNS, 'b')])
    expect(merged.map((s) => [s.section, s.content])).toEqual([['103', 'a\n\nb'], ['104', 'text']])
  })

  it('names provisions', () => {
    expect(citation(source('21', 'The Constitution of India'))).toBe('Article 21')
    expect(citation(source('103'))).toBe('Section 103')
    expect(citation(source('Seventh Schedule'))).toBe('Seventh Schedule')
  })

  it('finds the source a citation refers to', () => {
    const sources = [source('420', 'The Indian Penal Code, 1860'), source('318'), source('420')]
    expect(findSource('Section 318 (4), The Bharatiya Nyaya Sanhita, 2023', sources)).toBe(sources[1])
    expect(findSource('Section 420, The Bharatiya Nyaya Sanhita, 2023', sources)).toBe(sources[2])
    expect(findSource('Section 999', sources)).toBeUndefined()
    expect(findSource('Important', sources)).toBeUndefined()
  })
})
