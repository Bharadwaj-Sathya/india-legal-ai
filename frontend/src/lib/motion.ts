import { useEffect, useRef, useState } from 'react'

export const prefersReducedMotion = () =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

/** Delay for the nth item of a group, so items arrive one after another. */
export const stagger = (index: number, start = 0) => ({
  animationDelay: `${start + index * 70}ms`,
})

/** Reveals text at an even pace, although the model sends it in bursts. */
export function useSmoothText(text: string, streaming: boolean) {
  const [shown, setShown] = useState(streaming ? 0 : text.length)

  useEffect(() => {
    if (shown === text.length) return

    const frame = requestAnimationFrame(() => {
      const waiting = text.length - shown
      const jump = waiting < 0 || prefersReducedMotion()
      setShown(jump ? text.length : shown + Math.ceil(waiting / 14))
    })

    return () => cancelAnimationFrame(frame)
  }, [shown, text])

  return text.slice(0, shown)
}

/**
 * Glides a scroll area along with its growing content while `active`.
 * Scrolling up stops it; returning to the bottom resumes it.
 */
export function useFollowScroll(active: boolean) {
  const areaRef = useRef<HTMLDivElement>(null)
  const contentRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const area = areaRef.current
    const content = contentRef.current
    if (!active || !area || !content) return

    let following = true
    let lastTop = area.scrollTop
    let frame = 0

    const distance = () => area.scrollHeight - area.clientHeight - area.scrollTop

    const glide = () => {
      frame = 0
      if (!following || distance() < 1) return
      area.scrollTop += prefersReducedMotion() ? distance() : Math.ceil(distance() * 0.12)
      frame = requestAnimationFrame(glide)
    }

    const start = () => {
      if (!frame) frame = requestAnimationFrame(glide)
    }

    const handleScroll = () => {
      if (area.scrollTop < lastTop) following = false
      if (distance() < 24) following = true
      lastTop = area.scrollTop
    }

    const observer = new ResizeObserver(start)
    observer.observe(content)
    area.addEventListener('scroll', handleScroll, { passive: true })

    return () => {
      observer.disconnect()
      area.removeEventListener('scroll', handleScroll)
      cancelAnimationFrame(frame)
    }
  }, [active])

  return { areaRef, contentRef }
}
