import { useDeferredValue, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { ErrorNote, Loading, SearchBox } from '@/components/ui/page'
import { lawLink, sectionCount, useApi, type Law } from '@/lib/api'
import { stagger } from '@/lib/motion'

const MAIN_LAWS = [
  'constitution_of_india', 'bns_2023', 'bnss_2023', 'bsa_2023',
  'consumer_protection_act_2019', 'contract_act', 'information_technology_act', 'motor_vehicles_act_1988',
]

const nameOf = (law: Law) => law.title.replace(/^the\s+/i, '')

export default function BrowsePage() {
  const { data: laws, error } = useApi<Law[]>('/laws')
  const [text, setText] = useState('')
  const search = useDeferredValue(text.trim().toLowerCase())

  const groups = useMemo(() => {
    const words = search.split(/\s+/)
    const byLetter = new Map<string, Law[]>()

    for (const law of laws ?? []) {
      const name = `${law.title} ${law.short_name ?? ''}`.toLowerCase()
      if (!words.every((word) => name.includes(word))) continue
      const letter = nameOf(law).replace(/^\W+/, '')[0].toUpperCase()
      byLetter.set(letter, [...(byLetter.get(letter) ?? []), law])
    }

    return [...byLetter].sort(([a], [b]) => a.localeCompare(b))
  }, [laws, search])

  const count = groups.reduce((total, [, group]) => total + group.length, 0)
  const main = MAIN_LAWS.map((id) => laws?.find((law) => law.id === id)).filter((law) => law !== undefined)

  return (
    <main className="min-h-0 flex-1 animate-fade overflow-y-auto px-8 py-9">
      <div className="mx-auto max-w-[1060px]">
        <h1 className="animate-rise font-serif text-3xl tracking-tight">Browse laws</h1>
        <p className="mt-2 animate-rise text-muted-foreground" style={stagger(1)}>
          {laws ? `${laws.length} central laws from India Code. State laws are not included.` : 'Central laws from India Code.'}
        </p>

        <SearchBox
          value={text}
          onChange={setText}
          placeholder="Find a law by name, such as RTI or marriage"
          className="mt-6 max-w-xl"
        />

        {error && <div className="mt-6"><ErrorNote>{error}</ErrorNote></div>}
        {!laws && !error && <div className="mt-8"><Loading lines={8} /></div>}

        {laws && !search && (
          <>
            <h2 className="mt-9 text-base font-semibold">Most used</h2>
            <div className="mt-3 grid grid-cols-2 gap-3 xl:grid-cols-4">
              {main.map((law, index) => (
                <Link
                  key={law.id}
                  to={lawLink(law.id)}
                  style={stagger(index, 100)}
                  className="flex animate-rise flex-col justify-between rounded-2xl bg-[#0c2034] p-5 text-white transition hover:-translate-y-1 hover:shadow-lg hover:shadow-slate-900/20 active:scale-[0.98] dark:border dark:border-border"
                >
                  <span className="font-serif text-base leading-6">{nameOf(law)}</span>
                  <span className="mt-5 text-sm text-amber-200">{law.short_name ?? sectionCount(law)}</span>
                </Link>
              ))}
            </div>

            <h2 className="mt-10 text-base font-semibold">All laws</h2>
            <nav className="mt-3 flex flex-wrap gap-1" aria-label="Jump to a letter">
              {groups.map(([letter]) => (
                <button
                  key={letter}
                  onClick={() => document.getElementById(`letter-${letter}`)?.scrollIntoView({ behavior: 'smooth' })}
                  className="h-8 w-8 rounded-lg text-sm text-muted-foreground transition hover:bg-card hover:text-primary active:scale-90"
                >
                  {letter}
                </button>
              ))}
            </nav>
          </>
        )}

        {laws && search && (
          <p className="mt-6 text-sm text-muted-foreground" role="status">
            {count ? `${count} ${count === 1 ? 'law' : 'laws'} found` : 'No central law has this name. Try fewer words.'}
          </p>
        )}

        {groups.map(([letter, group]) => (
          <section key={letter} id={`letter-${letter}`} className="mt-5 flex scroll-mt-4 gap-5">
            <h3 className="w-7 pt-3 font-serif text-xl text-muted-foreground">{letter}</h3>
            <ul className="min-w-0 flex-1 divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card">
              {group.map((law) => (
                <li key={law.id}>
                  <Link to={lawLink(law.id)} className="group flex items-center gap-4 px-5 py-3 text-[15px] transition hover:bg-primary/5">
                    <span className="min-w-0 flex-1">
                      {nameOf(law)}
                      {law.short_name && <span className="ml-2 text-sm text-primary">{law.short_name}</span>}
                      {law.replaced_by && <span className="ml-2 text-sm text-amber-700 dark:text-amber-300">Replaced in 2024</span>}
                    </span>
                    <span className="shrink-0 text-sm text-muted-foreground">
                      {sectionCount(law)}
                    </span>
                    <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground transition group-hover:translate-x-1 group-hover:text-primary" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </main>
  )
}
