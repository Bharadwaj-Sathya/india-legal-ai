import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, GitCompare, MessageCircle } from 'lucide-react'
import SectionText from '@/components/SectionText'
import { ErrorNote, Loading, SearchBox } from '@/components/ui/page'
import { lawLink, provision, sectionCount, sectionPath, useApi, type LawWithContents, type Section } from '@/lib/api'
import { cn } from '@/lib/utils'

export default function LawPage() {
  const { id = '' } = useParams()
  // A new law starts fresh, with an empty filter and the list at the top
  return <LawView key={id} id={id} />
}

function LawView({ id }: { id: string }) {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState('')
  const { data: law, error } = useApi<LawWithContents>(`/laws/${id}`)
  const number = params.get('section') ?? law?.contents[0]?.number ?? null
  const { data: section, error: sectionError } = useApi<Section>(law && number ? sectionPath(id, number) : null)
  const readingArea = useRef<HTMLDivElement>(null)
  const current = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    readingArea.current?.scrollTo({ top: 0 })
    current.current?.scrollIntoView({ block: 'nearest' })
  }, [number, law])

  if (error) return <main className="flex-1 p-8"><ErrorNote>{error}</ErrorNote></main>
  if (!law) return <main className="flex-1 p-8"><Loading lines={8} /></main>

  const open = (next: string) => setParams({ section: next }, { replace: true })
  const words = filter.trim().toLowerCase()
  const shown = law.contents.filter((entry) =>
    /^\d/.test(words) ? entry.number.toLowerCase().startsWith(words) : `${entry.number} ${entry.title}`.toLowerCase().includes(words),
  )

  return (
    <main className="flex min-h-0 min-w-0 flex-1 animate-fade">
      <div className="flex w-[320px] shrink-0 flex-col border-r border-border">
        <div className="p-5 pb-3">
          <Link to="/browse-laws" className="text-sm text-muted-foreground transition hover:text-primary">All laws</Link>
          <h1 className="mt-2 font-serif text-lg leading-6">{law.title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {sectionCount(law)}{law.in_force_from && `, in force from ${law.in_force_from}`}
          </p>
          <SearchBox value={filter} onChange={setFilter} placeholder="Find a section" className="mt-4" />
        </div>

        <nav className="min-h-0 flex-1 overflow-y-auto px-3 pb-5" aria-label="Sections">
          {shown.map((entry) => (
            <button
              key={entry.number}
              ref={entry.number === number ? current : undefined}
              onClick={() => open(entry.number)}
              aria-current={entry.number === number || undefined}
              className={cn(
                'flex w-full gap-3 rounded-xl px-3 py-2.5 text-left text-sm leading-5 transition hover:bg-card',
                entry.number === number && 'bg-card font-medium text-primary shadow-sm',
              )}
            >
              <span className={cn('shrink-0 tabular-nums', /^\d/.test(entry.number) && 'min-w-9 text-muted-foreground')}>{entry.number}</span>
              <span className="line-clamp-2">{entry.title}</span>
            </button>
          ))}
          {shown.length === 0 && <p className="px-3 py-4 text-sm text-muted-foreground">No section matches.</p>}
        </nav>
      </div>

      <div ref={readingArea} className="min-w-0 flex-1 overflow-y-auto bg-card px-10 py-9">
        <div className="mx-auto max-w-[720px]">
          {sectionError && <ErrorNote>{sectionError}</ErrorNote>}
          {!section && !sectionError && <Loading lines={7} />}

          {section && (
            <article key={section.number} className="animate-rise">
              <p className="font-serif text-base text-primary">{provision(law.title, section.number)}</p>
              {section.title && <h2 className="mt-1 font-serif text-2xl leading-8 tracking-tight">{section.title}</h2>}

              <Counterpart section={section} />

              <div className="mt-7"><SectionText section={section} /></div>

              <button
                onClick={() => navigate('/chat', { state: { question: `Explain ${provision(law.title, section.number)} of ${law.title}` } })}
                className="mt-8 inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground transition hover:brightness-110 active:scale-95"
              >
                <MessageCircle className="h-4 w-4" /> Explain this simply
              </button>

              <div className="mt-10 flex justify-between border-t border-border pt-5 text-sm">
                <Step number={section.previous} law={law} onOpen={open} back />
                <Step number={section.next} law={law} onOpen={open} />
              </div>
            </article>
          )}
        </div>
      </div>
    </main>
  )
}

function Counterpart({ section }: { section: Section }) {
  const other = section.counterpart
  if (!other) return null

  const old = other.relation === 'replaced_by' ? section : other
  const label = `${provision(other.act_title, other.number)} of ${other.act_title}`

  return (
    <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-amber-500/15 px-4 py-3 text-sm leading-6">
      <span className="min-w-0 flex-1">
        {other.relation === 'replaced_by' ? 'Replaced on 1 July 2024 by ' : 'This replaced '}
        <Link to={lawLink(other.act, other.number)} className="font-medium text-primary hover:underline">{label}</Link>
      </span>
      <Link to={`/compare-laws?law=${old.act}&section=${old.number}`} className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline">
        <GitCompare className="h-4 w-4" /> Compare
      </Link>
    </div>
  )
}

function Step({ number, law, onOpen, back }: { number: string | null; law: LawWithContents; onOpen: (number: string) => void; back?: boolean }) {
  if (!number) return <span />

  return (
    <button onClick={() => onOpen(number)} className="group inline-flex items-center gap-2 text-muted-foreground transition hover:text-primary">
      {back && <ArrowLeft className="h-4 w-4 transition group-hover:-translate-x-1" />}
      {provision(law.title, number)}
      {!back && <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />}
    </button>
  )
}
