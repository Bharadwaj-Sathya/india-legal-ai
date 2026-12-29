import { useRef, useEffect } from 'react'
import { flushSync } from 'react-dom'
import { useTheme } from 'next-themes'
import { useNavigate } from 'react-router-dom'
import { Search, Sun, Moon, Bell, BellOff, ChevronDown, UserRound, Settings, Bookmark, History, LogOut } from 'lucide-react'
import Avatar from '@/components/Avatar'
import { prefersReducedMotion } from '@/lib/motion'
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from '@/components/ui/dropdown-menu'

const ICON_BUTTON =
  'flex h-11 w-11 items-center justify-center rounded-full text-muted-foreground outline-none transition ' +
  'hover:bg-muted hover:text-foreground focus-visible:ring-4 focus-visible:ring-ring/20 active:scale-90 ' +
  'data-[state=open]:bg-muted data-[state=open]:text-foreground'

export default function Header() {
  const searchRef = useRef<HTMLInputElement>(null)
  const { theme, setTheme } = useTheme()
  const navigate = useNavigate()
  const dark = theme === 'dark'

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === 'k') {
        e.preventDefault()
        searchRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  const toggleTheme = () => {
    const change = () => flushSync(() => setTheme(dark ? 'light' : 'dark'))

    if (!document.startViewTransition || prefersReducedMotion()) change()
    else document.startViewTransition(change)
  }

  return (
    <header className="flex h-20 shrink-0 items-center justify-between gap-6 border-b border-border bg-card px-8">
      <div className="relative max-w-[640px] flex-1">
        <input
          ref={searchRef}
          type="text"
          placeholder="Search sections, acts, keywords..."
          className="h-11 w-full rounded-full border border-transparent bg-muted pl-12 pr-20 text-sm transition placeholder:text-muted-foreground hover:border-border focus:border-primary/50 focus:bg-card focus:outline-none focus:ring-4 focus:ring-ring/15"
        />
        <Search className="pointer-events-none absolute left-4 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-muted-foreground" />
        <kbd className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 rounded-md border border-border bg-card px-1.5 py-0.5 font-sans text-[11px] text-muted-foreground">
          Ctrl K
        </kbd>
      </div>

      <div className="flex items-center gap-1">
        <button onClick={toggleTheme} className={ICON_BUTTON} aria-label="Toggle theme" title={dark ? 'Light mode' : 'Dark mode'}>
          {dark
            ? <Sun key="sun" className="h-[22px] w-[22px] animate-turn" strokeWidth={1.75} />
            : <Moon key="moon" className="h-[22px] w-[22px] animate-turn" strokeWidth={1.75} />}
        </button>

        <DropdownMenu>
          <DropdownMenuTrigger className={ICON_BUTTON} aria-label="Notifications" title="Notifications">
            <Bell className="h-[22px] w-[22px]" strokeWidth={1.75} />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-72 p-6 text-center">
            <BellOff className="mx-auto h-7 w-7 text-muted-foreground" strokeWidth={1.5} />
            <p className="mt-3 text-sm font-medium">No notifications yet</p>
            <p className="mt-1 text-xs text-muted-foreground">Updates will show up here.</p>
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger
            className="group ml-3 flex items-center gap-2 rounded-full p-1 pr-3 outline-none transition hover:bg-muted focus-visible:ring-4 focus-visible:ring-ring/20 data-[state=open]:bg-muted"
            aria-label="Account"
          >
            <Avatar className="h-10 w-10 rounded-full ring-2 ring-card transition group-hover:scale-105" />
            <ChevronDown className="h-4 w-4 text-muted-foreground transition group-data-[state=open]:rotate-180" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <div className="flex items-center gap-3 px-3 py-3">
              <Avatar className="h-11 w-11 shrink-0 rounded-full" />
              <div>
                <p className="text-sm font-semibold">My Account</p>
                <p className="text-xs text-muted-foreground">Indian Legal AI</p>
              </div>
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem><UserRound />Profile</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => navigate('/saved')}><Bookmark />Saved answers</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => navigate('/history')}><History />History</DropdownMenuItem>
            <DropdownMenuItem><Settings />Settings</DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem className="text-red-600 focus:bg-red-500/10 focus:text-red-600 dark:text-red-400 dark:focus:text-red-400 [&_svg]:text-current">
              <LogOut />Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  )
}
