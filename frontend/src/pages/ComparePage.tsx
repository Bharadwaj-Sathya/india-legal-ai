import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import SectionText from '@/components/SectionText'
import { ErrorNote, Loading, SearchBox } from '@/components/ui/page'
import { lawLink, provision, sectionPath, useApi, type Comparison, type Section } from '@/lib/api'
import { cn } from '@/lib/utils'

const nameOf = (law: Comparison['old']) => law.short_name ?? law.title.replace(/^The Indian |, \d+$/g, '')

export default function ComparePage() {
  const { data: comparisons, error } = useApi<Comparison[]>('/laws/comparisons')
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState('')
  const current = useRef<HTMLButtonElement>(null)

  // Arriving from a link: bring the chosen section into view
  useEffect(() => {
    current.current?.scrollIntoView({ block: 'nearest' })
  }, [comparisons, params])

  if (error) return <main className="flex-1 p-8"><ErrorNote>{error}</ErrorNote></main>
  if (!comparisons) return <main className="flex-1 p-8"><Loading lines={8} /></main>

  const chosen = comparisons.find((item) => item.old.id === params.get('law')) ?? comparisons[0]
  const pair = chosen.pairs.find((item) => item.old === params.get('section')) ?? chosen.pairs[0]
  const words = filter.trim().toLowerCase()
  const shown = chosen.pairs.filter((item) =>
    /^\d/.test(words) ? [item.old, item.new].some((n) => n.toLowerCase().startsWith(words)) : item.title.toLowerCase().includes(words),
  )

  const chooseLaw = (law: string) => {
    setFilter('')
    setParams({ law }, { replace: true })
  }

  return (
    <main className="flex min-h-0 min-w-0 flex-1 animate-fade flex-col">
      <div className="flex flex-wrap items-end justify-between gap-4 px-8 pb-5 pt-7">
        <div>
          <h1 className="font-serif text-2xl tracking-tight">Compare old and new law</h1>
          <p className="mt-1 text-sm text-muted-foreground">The old laws were replaced on 1 July 2024. They still apply to earlier offences.</p>
        </div>

        <div className="flex rounded-full border border-border bg-card p-1" role="group" aria-label="Laws to compare">
          {comparisons.map((item) => (
            <button
              key={item.old.id}
              onClick={() => chooseLaw(item.old.id)}
              aria-pressed={item === chosen}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium text-muted-foreground transition hover:text-foreground',
                item === chosen && 'bg-[#0c2034] text-white hover:text-white dark:bg-primary',
              )}
            >
              {nameOf(item.old)} <ArrowRight className="h-3.5 w-3.5" /> {nameOf(item.new)}
            </button>
          ))}
        </div>
      </div>

      <div className="flex min-h-0 flex-1 border-t border-border">
        <div className="flex w-[300px] shrink-0 flex-col border-r border-border">
          <SearchBox value={filter} onChange={setFilter} placeholder="Find by number or topic" className="m-4 mb-2" />
          <nav className="min-h-0 flex-1 overflow-y-auto px-3 pb-4" aria-label="Matching sections">
            {shown.map((item) => (
              <button
                key={item.old}
                ref={item === pair ? current : undefined}
                onClick={() => setParams({ law: chosen.old.id, section: item.old }, { replace: true })}
                aria-current={item === pair || undefined}
                className={cn('w-full rounded-xl px-3 py-2.5 text-left text-sm transition hover:bg-card', item === pair && 'bg-card shadow-sm')}
              >
                <span className={cn('flex items-center gap-2 font-medium tabular-nums', item === pair && 'text-primary')}>
                  {item.old} <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" /> {item.new}
                </span>
                <span className="mt-0.5 line-clamp-2 leading-5 text-muted-foreground">{item.title}</span>
              </button>
            ))}
            <p className="px-3 py-4 text-xs leading-5 text-muted-foreground">
              {shown.length === 0 && 'Not in this list. '}
              These are the {chosen.pairs.length} most used sections, not every one. For others, ask in the chat.
            </p>
          </nav>
        </div>

        <div key={`${chosen.old.id}-${pair.old}`} className="grid min-w-0 flex-1 auto-rows-max overflow-y-auto bg-card xl:auto-rows-auto xl:grid-cols-2 xl:divide-x xl:divide-border xl:overflow-hidden">
          <Side label="Old law" law={chosen.old} number={pair.old} />
          <Side label="In force now" law={chosen.new} number={pair.new} current />
        </div>
      </div>
    </main>
  )
}

function Side({ label, law, number, current }: { label: string; law: Comparison['old']; number: string; current?: boolean }) {
  const { data: section, error } = useApi<Section>(sectionPath(law.id, number))

  return (
    <section className="min-w-0 animate-rise px-8 py-7 xl:overflow-y-auto">
      <p className={cn('text-sm font-medium', current ? 'text-emerald-700 dark:text-emerald-300' : 'text-amber-700 dark:text-amber-300')}>{label}</p>
      <h2 className="mt-1 font-serif text-xl">
        <Link to={lawLink(law.id, number)} className="transition hover:text-primary">{provision(law.title, number)}, {nameOf(law)}</Link>
      </h2>
      {section?.title && <p className="mt-1 text-sm text-muted-foreground">{section.title}</p>}
      <div className="mt-6">
        {error ? <ErrorNote>{error}</ErrorNote> : section ? <SectionText section={section} /> : <Loading lines={6} />}
      </div>
    </section>
  )
}
