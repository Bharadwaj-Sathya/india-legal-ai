import { ExternalLink } from 'lucide-react'
import type { Section } from '@/lib/api'

/** The law as published, with its amendment notes and where it comes from. */
export default function SectionText({ section }: { section: Section }) {
  return (
    <>
      <p className="whitespace-pre-line font-serif text-base leading-7 wrap-break-word">{section.text}</p>

      {section.footnote && (
        <details className="mt-8 border-t border-border pt-4 text-sm">
          <summary className="cursor-pointer font-medium text-muted-foreground transition hover:text-foreground">Amendment notes</summary>
          <p className="mt-3 whitespace-pre-line leading-6 text-muted-foreground">{section.footnote}</p>
        </details>
      )}

      <p className="mt-6 text-sm text-muted-foreground">
        {section.url ? (
          <a href={section.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline">
            View on India Code <ExternalLink className="h-3.5 w-3.5" />
          </a>
        ) : (
          <>From the official PDF{section.page != null && `, page ${section.page}`}</>
        )}
      </p>
    </>
  )
}
