import { Search } from 'lucide-react'
import { cn } from '@/lib/utils'

interface SearchBoxProps {
  value: string
  onChange: (value: string) => void
  placeholder: string
  className?: string
}

export function SearchBox({ value, onChange, placeholder, className }: SearchBoxProps) {
  return (
    <div className={cn('relative', className)}>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-11 w-full rounded-xl border border-border bg-card pl-10 pr-3 text-sm transition placeholder:text-muted-foreground focus:border-primary/50 focus:outline-none focus:ring-4 focus:ring-ring/15"
      />
    </div>
  )
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="animate-rise rounded-xl bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {children}
    </p>
  )
}

export function Loading({ lines = 4 }: { lines?: number }) {
  return (
    <div className="space-y-3.5 py-2" role="status" aria-label="Loading">
      {Array.from({ length: lines }, (_, index) => (
        <div key={index} className="skeleton h-3.5" style={{ width: `${[95, 100, 88, 60][index % 4]}%` }} />
      ))}
    </div>
  )
}
