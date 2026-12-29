import heroImg from '@/assets/supreme_court_of_india.webp'
import { useState } from 'react'
import { useDispatch, useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { Paperclip, Send, RefreshCw, ArrowRight, ChevronDown, ShieldCheck, FileText, Lightbulb, BookOpen, Scale, GitCompare, Bookmark } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Textarea } from '@/components/ui/textarea'
import { setChatInput, addRecentQuery } from '@/store/slices/uiSlice'
import type { RootState } from '@/store/store'
import { cn } from '@/lib/utils'
import { stagger } from '@/lib/motion'

// ─── Constants ──────────────────────────────────────────────────────────────

interface QuickActionCardData {
  title: string
  description: string
  icon: LucideIcon
  iconClass: string
}

const QUICK_ACTIONS: QuickActionCardData[] = [
  { title: 'What is Section 420?', description: 'Explain IPC Section 420 and its current equivalent', icon: BookOpen, iconClass: 'bg-rose-500/15 text-rose-700 dark:text-rose-300' },
  { title: 'My rights if I am arrested', description: 'Understand your legal rights and relevant sections', icon: Scale, iconClass: 'bg-blue-500/15 text-blue-700 dark:text-blue-300' },
  { title: 'Explain Article 21', description: 'Get a simple explanation with examples', icon: FileText, iconClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
  { title: 'Compare IPC and BNS', description: 'See the corresponding sections', icon: GitCompare, iconClass: 'bg-blue-500/15 text-blue-700 dark:text-blue-300' },
]

interface FeatureCardData {
  title: string
  description: string
  route: string
  icon: LucideIcon
  iconClass: string
}

const FEATURE_CARDS: FeatureCardData[] = [
  { title: 'Browse Laws', description: 'Explore all Acts, chapters and sections', route: '/browse-laws', icon: FileText, iconClass: 'bg-violet-500/15 text-violet-700 dark:text-violet-300' },
  { title: 'Compare Sections', description: 'Find old to new section mappings (e.g., IPC → BNS)', route: '/compare-laws', icon: GitCompare, iconClass: 'bg-amber-500/15 text-amber-700 dark:text-amber-300' },
  { title: 'Save & Organize', description: 'Save important answers for later', route: '/saved', icon: Bookmark, iconClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
]

const CHIP_SET_A = [
  'What is Section 420?',
  'Difference between BNS and IPC?',
  'Explain Article 14',
  'Bail procedure under BNSS',
  'Rights of a consumer',
]

const CHIP_SET_B = [
  'What is Article 21?',
  'Explain POCSO Act',
  'Rights during police interrogation',
  'Consumer forum vs civil court',
  'Property rights under Hindu law',
]

// ─── HeroSection ─────────────────────────────────────────────────────────────

function HeroSection() {
  return (
    <section className="relative mb-5 h-80 w-full overflow-hidden rounded-2xl bg-[#0c2034] text-white shadow-lg shadow-slate-900/10">
      {/* Background image */}
      <img
        src={heroImg}
        alt="Supreme Court of India"
        className="absolute inset-y-0 right-0 h-full origin-right animate-settle w-full max-w-none object-cover object-[62%_top] sm:w-[70%] sm:object-center sm:mask-[linear-gradient(to_right,transparent,rgb(0_0_0/0.08)_18%,#000_55%)]"
      />
      <div className="absolute inset-0 bg-linear-to-r from-[#0c2034] via-[#0c2034]/85 via-75% to-[#0c2034]/40 sm:via-[#0c2034]/90 sm:via-45% sm:to-[#0c2034]/10" />
      {/* Watermark */}
      <p className="absolute top-14 right-7 hidden w-26 text-xs text-white/85 text-shadow-md sm:block font-semibold leading-6 tracking-widest uppercase text-right select-none">
        JUSTICE LIBERTY EQUALITY FOR ALL
      </p>
      {/* Content */}
      <div className="relative z-10 flex h-full flex-col justify-center px-7 py-8">
        <p className="text-sm text-amber-200 font-semibold tracking-[0.18em] uppercase mb-3 animate-rise">
          YOUR AI LEGAL ASSISTANT
        </p>
        <h1 className="text-3xl font-bold tracking-tight mb-3 leading-[1.15] lg:text-[42px] animate-rise" style={stagger(1)}>
          Understand Indian Laws<br />with Confidence
        </h1>
        <p className="text-base text-slate-200 leading-7 mb-7 max-w-2xl animate-rise" style={stagger(2)}>
          Get clear, accurate and easy-to-understand answers from the Constitution, criminal laws, and major Indian Acts.
        </p>
        <div className="flex flex-wrap gap-7 text-sm animate-rise" style={stagger(3)}>
          <span className="flex items-center gap-2"><ShieldCheck className="h-7 w-7 rounded-full bg-white/10 p-1.5 text-emerald-300" />Cited from official sources</span>
          <span className="flex items-center gap-2"><FileText className="h-7 w-7 rounded-full bg-white/10 p-1.5 text-sky-300" />Includes latest &amp; historical laws</span>
          <span className="flex items-center gap-2"><Lightbulb className="h-7 w-7 rounded-full bg-white/10 p-1.5 text-amber-300" />Simple explanations</span>
        </div>
      </div>
    </section>
  )
}

// ─── QuickActionGrid ──────────────────────────────────────────────────────────

function QuickActionGrid() {
  const dispatch = useDispatch()
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mb-6">
      {QUICK_ACTIONS.map((card, index) => (
        <div
          key={card.title}
          onClick={() => dispatch(setChatInput(card.title))}
          className="group cursor-pointer min-h-[110px] rounded-xl border border-border bg-card p-4 shadow-sm animate-rise transition hover:-translate-y-1 hover:border-primary/40 hover:shadow-lg hover:shadow-primary/10 active:translate-y-0 active:scale-[0.98]"
          style={stagger(index, 200)}
        >
          <div className="flex items-start gap-3">
            <div className={cn('rounded-xl p-2 transition group-hover:scale-110', card.iconClass)}><card.icon className="h-5 w-5" /></div>
            <div><p className="text-sm font-medium text-foreground mb-2">{card.title}</p><p className="text-xs leading-5 text-muted-foreground">{card.description}</p></div>
          </div>
        </div>
      ))}
    </div>
  )
}

// ─── ChatInput ────────────────────────────────────────────────────────────────

function ChatInput() {
  const dispatch = useDispatch()
  const navigate = useNavigate()
  const chatInput = useSelector((state: RootState) => state.ui?.chatInput ?? '')
  const [chipSet, setChipSet] = useState<0 | 1>(0)
  const [validationMsg, setValidationMsg] = useState('')

  const chips = chipSet === 0 ? CHIP_SET_A : CHIP_SET_B
  const overLimit = chatInput.length > 2000

  const handleSubmit = () => {
    if (chatInput.trim() === '') {
      setValidationMsg('Please enter a question')
      return
    }
    if (overLimit) return
    dispatch(addRecentQuery({ text: chatInput.trim() }))
    dispatch(setChatInput(''))
    setValidationMsg('')
    navigate('/chat', { state: { question: chatInput.trim() } })
  }

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    dispatch(setChatInput(e.target.value))
    if (validationMsg) setValidationMsg('')
  }

  return (
    <div className="rounded-xl border border-border bg-card p-3 mb-6 shadow-sm animate-rise" style={stagger(0, 450)}>
      <Textarea
        placeholder="Ask a legal question..."
        value={chatInput}
        onChange={handleChange}
        className={cn(
          'resize-none mb-2 min-h-[104px] border-input bg-muted/40 px-3 py-3 focus-visible:bg-card dark:bg-background',
          overLimit && 'border-red-500 focus-visible:ring-red-500'
        )}
        rows={3}
      />
      {/* Char counter */}
      {chatInput.length > 0 && (
        <p className={cn('text-[10px] text-right mb-1', overLimit ? 'text-red-500' : 'text-muted-foreground')}>
          {chatInput.length}/2000
        </p>
      )}
      {/* Validation message */}
      {validationMsg && (
        <p className="text-xs text-red-500 mb-2 animate-pop">{validationMsg}</p>
      )}
      {/* Toolbar */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition px-2 py-1 rounded border border-border">
            <Paperclip className="h-3 w-3" />
            <span>Attach file (PDF)</span>
          </button>
          <button className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition px-2 py-1 rounded border border-border">
            <span>All Laws</span>
            <ChevronDown className="h-3 w-3" />
          </button>
        </div>
        <button
          onClick={handleSubmit}
          disabled={overLimit}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-800 text-white text-sm font-medium shadow-sm hover:bg-slate-700 transition active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <Send className="h-3.5 w-3.5" />
          Ask AI
        </button>
      </div>
      {/* Suggestion chips */}
      <p className="text-sm font-medium text-foreground mt-3 mb-2">Try asking:</p>
      <div className="flex flex-wrap gap-2">
        {chips.map((chip, index) => (
          <button
            key={chip}
            style={stagger(index)}
            onClick={() => dispatch(setChatInput(chip))}
            className="text-xs px-2.5 py-1 rounded-full border border-border text-muted-foreground hover:text-foreground hover:border-primary/50 hover:bg-primary/5 animate-rise transition active:scale-95"
          >
            {chip}
          </button>
        ))}
        <button
          onClick={() => setChipSet((prev) => (prev === 0 ? 1 : 0))}
          className="text-xs px-2 py-1 rounded-full border border-border text-muted-foreground hover:text-foreground transition active:scale-90"
          aria-label="Refresh suggestions"
        >
          <RefreshCw className="h-3 w-3 transition duration-500" style={{ rotate: `${chipSet * 180}deg` }} />
        </button>
      </div>
    </div>
  )
}

// ─── FeatureCards ─────────────────────────────────────────────────────────────

function FeatureCards() {
  const navigate = useNavigate()
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-5 pb-4">
      {FEATURE_CARDS.map((card, index) => (
        <div
          key={card.title}
          onClick={() => navigate(card.route)}
          className="group cursor-pointer rounded-xl border border-border bg-card p-5 shadow-sm animate-rise transition hover:-translate-y-1 hover:border-primary/40 hover:shadow-lg hover:shadow-primary/10 active:translate-y-0 active:scale-[0.98]"
          style={stagger(index, 550)}
        >
          <div className="flex items-start gap-3">
            <div className={cn('rounded-xl p-2.5 transition group-hover:scale-110', card.iconClass)}><card.icon className="h-6 w-6" /></div>
            <div className="min-w-0 flex-1"><p className="text-[15px] font-semibold text-foreground mb-2">{card.title}</p>
            <p className="text-xs leading-5 text-muted-foreground">{card.description}</p></div>
            <ArrowRight className="mt-3 h-5 w-5 text-muted-foreground shrink-0 transition group-hover:translate-x-1 group-hover:text-primary" />
          </div>
        </div>
      ))}
    </div>
  )
}

// ─── HomePage ─────────────────────────────────────────────────────────────────

export default function HomePage() {
  return (
    <main className="scrollbar-hidden min-h-0 flex-1 overflow-y-auto p-6 xl:p-7">
      <HeroSection />
      <QuickActionGrid />
      <ChatInput />
      <FeatureCards />
    </main>
  )
}
