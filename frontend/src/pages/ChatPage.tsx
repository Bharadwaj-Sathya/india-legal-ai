import { useCallback, useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import { useDispatch } from 'react-redux'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowUp, Check, Copy, ExternalLink, Plus, RotateCcw, Scale, Share2, Square, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { ask, citation, findSource, type Source } from '@/lib/ask'
import { stagger, useFollowScroll, useSmoothText } from '@/lib/motion'
import { cn } from '@/lib/utils'
import { addRecentQuery } from '@/store/slices/uiSlice'

interface Turn {
  id: number
  question: string
  answer: string
  sources: Source[]
  error?: string
}

type OpenSource = (source: Source) => void

const SUGGESTIONS = [
  'What is Section 420?',
  'What are my rights if I am arrested?',
  'Explain Article 21',
  'How do I file a consumer complaint?',
]

// ─── Page ───────────────────────────────────────────────────────────────────

export default function ChatPage() {
  const dispatch = useDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const [turns, setTurns] = useState<Turn[]>([])
  const [busyId, setBusyId] = useState<number | null>(null)
  const [reading, setReading] = useState<Source | null>(null)
  const [readerOpen, setReaderOpen] = useState(false)
  const request = useRef<AbortController | null>(null)
  const nextId = useRef(1)

  const started = turns.length > 0
  const { areaRef, contentRef } = useFollowScroll(busyId !== null && busyId === turns.at(-1)?.id)

  const answer = async (id: number, question: string) => {
    const update = (change: (turn: Turn) => Partial<Turn>) =>
      setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...change(turn) } : turn)))

    const controller = new AbortController()
    request.current = controller
    setBusyId(id)

    try {
      await ask(question, {
        signal: controller.signal,
        onSources: (sources) => update(() => ({ sources })),
        onToken: (token) => update((turn) => ({ answer: turn.answer + token })),
      })
    } catch (error) {
      if (!controller.signal.aborted) {
        const unreachable = error instanceof TypeError
        update(() => ({
          error: unreachable ? 'Could not reach the server. Is the backend running?' : (error as Error).message,
        }))
      }
    } finally {
      if (request.current === controller) setBusyId(null)
    }
  }

  const send = (question: string) => {
    const id = nextId.current++
    setTurns((all) => [...all, { id, question, answer: '', sources: [] }])
    void answer(id, question)
  }

  const sendNew = (question: string) => {
    dispatch(addRecentQuery({ text: question }))
    send(question)
  }

  const regenerate = ({ id, question }: Turn) => {
    setTurns((all) => all.map((turn) => (turn.id === id ? { id, question, answer: '', sources: [] } : turn)))
    void answer(id, question)
  }

  const stop = () => request.current?.abort()

  const startOver = () => {
    stop()
    setTurns([])
    setReaderOpen(false)
  }

  const openSource = useCallback<OpenSource>((source) => {
    setReading(source)
    setReaderOpen(true)
  }, [])

  // A question typed on the home page
  const asked = location.state?.question as string | undefined
  const sendAsked = useEffectEvent((question: string) => {
    navigate('/chat', { replace: true, state: null })
    send(question)
  })

  useEffect(() => {
    if (!asked) return
    const timer = setTimeout(() => sendAsked(asked))
    return () => clearTimeout(timer)
  }, [asked])

  // Leaving the page stops the answer
  useEffect(() => () => request.current?.abort(), [])

  useEffect(() => {
    if (!readerOpen) return
    const close = (event: KeyboardEvent) => event.key === 'Escape' && setReaderOpen(false)
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [readerOpen])

  return (
    <div className="relative flex min-h-0 min-w-0 flex-1 overflow-hidden">
      <main className="flex min-h-0 min-w-0 flex-1 animate-fade flex-col">
        <div ref={areaRef} className="flex min-h-0 flex-1 basis-0 flex-col overflow-y-auto px-6 [scrollbar-gutter:stable_both-edges]">
          <div ref={contentRef} className={cn('mx-auto w-full max-w-[760px]', started ? 'py-10' : 'mt-auto pb-8')}>
            {started ? (
              turns.map((turn) => (
                <TurnView
                  key={turn.id}
                  turn={turn}
                  busy={turn.id === busyId}
                  canRegenerate={busyId === null}
                  onRegenerate={() => regenerate(turn)}
                  onOpenSource={openSource}
                  reading={readerOpen ? reading : null}
                />
              ))
            ) : (
              <div className="text-center">
                <Scale className="mx-auto h-12 w-12 animate-pop text-amber-600 dark:text-amber-200" strokeWidth={1.25} />
                <h1 className="mt-5 animate-rise font-serif text-3xl tracking-tight" style={stagger(1)}>
                  What would you like to know?
                </h1>
                <p className="mt-3 animate-rise text-[15px] text-muted-foreground" style={stagger(2)}>
                  Ask in your own words. Every answer shows the law it comes from.
                </p>
              </div>
            )}
          </div>
        </div>

        <div className="shrink-0 px-6">
          <div className="mx-auto max-w-[760px]">
            <Composer busy={busyId !== null} onSend={sendNew} onStop={stop} onStartOver={started ? startOver : undefined} />
          </div>
        </div>

        {/* This space closes after the first question, so the box glides down */}
        <div
          className={cn('min-h-0 basis-0 overflow-hidden px-6 transition-[flex-grow] duration-700', started ? 'grow-0' : 'grow')}
          inert={started}
        >
          <div className={cn('mx-auto flex max-w-[760px] flex-wrap justify-center gap-2 pt-6 transition', started && 'opacity-0')}>
            {SUGGESTIONS.map((suggestion, index) => (
              <button
                key={suggestion}
                onClick={() => sendNew(suggestion)}
                style={stagger(index, 250)}
                className="animate-rise rounded-full border border-border bg-card px-4 py-2 text-sm text-muted-foreground transition hover:-translate-y-0.5 hover:border-primary/40 hover:text-foreground hover:shadow-md active:scale-95"
              >
                {suggestion}
              </button>
            ))}
          </div>
        </div>

        <p className="shrink-0 px-6 py-3 text-center text-xs text-muted-foreground">
          AI can make mistakes. Check important matters with the official text or a lawyer.
        </p>
      </main>

      <Reader source={reading} open={readerOpen} onClose={() => setReaderOpen(false)} />
    </div>
  )
}

// ─── Question box ───────────────────────────────────────────────────────────

interface ComposerProps {
  busy: boolean
  onSend: (question: string) => void
  onStop: () => void
  onStartOver?: () => void
}

function Composer({ busy, onSend, onStop, onStartOver }: ComposerProps) {
  const [text, setText] = useState('')
  const question = text.trim()

  const submit = () => {
    if (!question || busy) return
    onSend(question)
    setText('')
  }

  return (
    <div className="flex items-end gap-2 rounded-[28px] border border-border bg-card p-2 shadow-lg shadow-slate-900/5 transition focus-within:border-primary/40 focus-within:shadow-xl focus-within:shadow-primary/10">
      {onStartOver && (
        <button
          onClick={onStartOver}
          title="New chat"
          aria-label="New chat"
          className="flex h-10 w-10 shrink-0 animate-pop items-center justify-center rounded-full text-muted-foreground transition hover:bg-muted hover:text-foreground active:scale-90"
        >
          <Plus className="h-5 w-5" />
        </button>
      )}
      <textarea
        autoFocus
        rows={1}
        maxLength={2000}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            submit()
          }
        }}
        placeholder="Ask a legal question..."
        className={cn(
          'field-sizing-content max-h-48 min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2 text-[15px] leading-6 outline-none placeholder:text-muted-foreground',
          !onStartOver && 'pl-4',
        )}
      />
      <button
        onClick={busy ? onStop : submit}
        disabled={!busy && !question}
        aria-label={busy ? 'Stop' : 'Ask'}
        title={busy ? 'Stop' : 'Ask'}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition hover:brightness-110 active:scale-90 disabled:bg-muted disabled:text-muted-foreground"
      >
        {busy
          ? <Square key="stop" className="h-3.5 w-3.5 animate-pop fill-current" />
          : <ArrowUp key="ask" className="h-5 w-5 animate-pop" />}
      </button>
    </div>
  )
}

// ─── One question and its answer ────────────────────────────────────────────

interface TurnViewProps {
  turn: Turn
  busy: boolean
  canRegenerate: boolean
  reading: Source | null
  onRegenerate: () => void
  onOpenSource: OpenSource
}

function TurnView({ turn, busy, canRegenerate, reading, onRegenerate, onOpenSource }: TurnViewProps) {
  return (
    <article className="border-border not-first:mt-12 not-first:border-t not-first:pt-10">
      <h2 className="animate-rise font-serif text-2xl leading-8 tracking-tight wrap-break-word">{turn.question}</h2>

      {turn.sources.length > 0 && (
        <div className="mt-6 grid grid-cols-2 gap-2 lg:grid-cols-4">
          {turn.sources.map((source, index) => (
            <button
              key={`${source.act}|${source.section}`}
              onClick={() => onOpenSource(source)}
              style={stagger(index)}
              className={cn(
                'flex animate-rise flex-col items-start rounded-xl border border-border bg-card p-3 text-left transition hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md active:scale-[0.98]',
                reading === source && 'border-primary bg-primary/5 hover:border-primary',
              )}
            >
              <span className="block text-sm font-semibold text-primary">{citation(source)}</span>
              <span className="mt-1 line-clamp-2 text-xs leading-[18px] text-foreground/80">{source.title || source.act}</span>
              {source.title && <span className="mt-1 block w-full truncate text-xs text-muted-foreground">{source.act}</span>}
            </button>
          ))}
        </div>
      )}

      {busy && !turn.answer && (
        <div className="mt-7 space-y-3.5" role="status" aria-label="Finding the answer">
          <div className="skeleton h-3.5 w-11/12" />
          <div className="skeleton h-3.5 w-full" />
          <div className="skeleton h-3.5 w-3/5" />
        </div>
      )}

      {turn.answer && <Answer turn={turn} writing={busy} onOpenSource={onOpenSource} />}

      {turn.error && (
        <p role="alert" className="mt-6 animate-rise rounded-xl bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {turn.error}
        </p>
      )}

      {!busy && <Actions turn={turn} canRegenerate={canRegenerate} onRegenerate={onRegenerate} />}
    </article>
  )
}

function Answer({ turn, writing, onOpenSource }: { turn: Turn; writing: boolean; onOpenSource: OpenSource }) {
  const { answer, sources } = turn
  const text = useSmoothText(answer, writing)

  const components = useMemo<Components>(() => ({
    p: ({ children }) => <p className="mb-4 animate-fade">{children}</p>,
    ul: ({ children }) => <ul className="mb-4 space-y-3">{children}</ul>,
    ol: ({ children }) => <ol className="mb-4 ml-5 list-decimal space-y-3">{children}</ol>,
    li: ({ children }) => <li className="animate-fade border-l-2 border-border pl-4">{children}</li>,
    blockquote: ({ children }) => (
      <blockquote className="my-5 animate-fade rounded-xl bg-amber-500/10 px-4 py-3 text-sm leading-6 *:mb-0">{children}</blockquote>
    ),
    // Citations open the law they name
    strong: ({ children }) => {
      const source = findSource(String(children), sources)
      if (!source) return <strong className="font-semibold">{children}</strong>

      return (
        <button
          onClick={() => onOpenSource(source)}
          className="inline text-left font-semibold text-primary decoration-primary/40 underline-offset-4 transition hover:underline"
        >
          {children}
        </button>
      )
    },
  }), [sources, onOpenSource])

  return (
    // As tall as the loading lines it replaces, so nothing jumps
    <div className={cn('mt-6 min-h-20 text-[15px] leading-7', (writing || text.length < answer.length) && 'caret')}>
      <ReactMarkdown components={components}>{text}</ReactMarkdown>
    </div>
  )
}

function Actions({ turn, canRegenerate, onRegenerate }: { turn: Turn; canRegenerate: boolean; onRegenerate: () => void }) {
  const [copied, setCopied] = useState(false)
  const [rating, setRating] = useState<'up' | 'down' | null>(null)
  const rate = (value: 'up' | 'down') => setRating((current) => (current === value ? null : value))

  const copy = async () => {
    await navigator.clipboard.writeText(turn.answer)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const share = async () => {
    if (!navigator.share) return copy()
    // Closing the share sheet is not an error
    await navigator.share({ title: turn.question, text: turn.answer }).catch(() => {})
  }

  return (
    <div className="mt-4 -ml-2 flex animate-fade items-center gap-1">
      {turn.answer && (
        <>
          <Action icon={copied ? Check : Copy} label={copied ? 'Copied' : 'Copy'} active={copied} onClick={copy} />
          <Action icon={ThumbsUp} label="Good answer" active={rating === 'up'} onClick={() => rate('up')} />
          <Action icon={ThumbsDown} label="Bad answer" active={rating === 'down'} onClick={() => rate('down')} />
          <Action icon={Share2} label="Share" onClick={share} />
        </>
      )}
      <Action icon={RotateCcw} label="Try again" disabled={!canRegenerate} onClick={onRegenerate} />
    </div>
  )
}

interface ActionProps {
  icon: LucideIcon
  label: string
  active?: boolean
  disabled?: boolean
  onClick: () => void
}

function Action({ icon: Icon, label, active, disabled, onClick }: ActionProps) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      className={cn(
        'flex h-9 w-9 items-center justify-center rounded-full text-muted-foreground transition hover:bg-muted hover:text-foreground active:scale-90 disabled:opacity-40',
        active && 'bg-primary/10 text-primary hover:text-primary',
      )}
    >
      <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
    </button>
  )
}

// ─── The law itself ─────────────────────────────────────────────────────────

function Reader({ source, open, onClose }: { source: Source | null; open: boolean; onClose: () => void }) {
  return (
    <aside
      inert={!open}
      aria-label="Law text"
      className={cn(
        'absolute inset-y-0 right-0 z-10 overflow-hidden border-border bg-card transition-[width] duration-500 xl:static xl:shrink-0',
        open ? 'w-[420px] border-l shadow-2xl xl:shadow-none' : 'w-0',
      )}
    >
      {source && (
        <div key={`${source.act}|${source.section}`} className="flex h-full w-[420px] animate-fade flex-col">
          <div className="flex items-start gap-3 px-7 pt-7">
            <div className="min-w-0 flex-1">
              <p className="text-sm text-muted-foreground">{source.act}</p>
              <h2 className="mt-1 font-serif text-xl text-primary">{citation(source)}</h2>
              {source.title && <p className="mt-1 text-[15px] font-medium">{source.title}</p>}
            </div>
            <button
              onClick={onClose}
              aria-label="Close"
              className="-mr-2 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-muted-foreground transition hover:bg-muted hover:text-foreground active:scale-90"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <p className="mt-5 min-h-0 flex-1 overflow-y-auto whitespace-pre-line border-t border-border px-7 py-6 font-serif text-[15px] leading-7">
            {source.content}
          </p>

          <div className="border-t border-border px-7 py-4 text-sm">
            {source.url ? (
              <a href={source.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 font-medium text-primary hover:underline">
                Read the full section on India Code
                <ExternalLink className="h-4 w-4" />
              </a>
            ) : (
              <span className="text-muted-foreground">From the official PDF{source.page != null && `, page ${source.page}`}</span>
            )}
          </div>
        </div>
      )}
    </aside>
  )
}
