import { useEffect, useRef, type ComponentProps } from 'react'

// Marks the section once it scrolls into view; the animations in index.css key off that mark.
// Nothing is hidden beforehand, so content stays readable if this never runs.
export function Reveal(props: ComponentProps<'section'>) {
  const ref = useRef<HTMLElement>(null)

  useEffect(() => {
    const section = ref.current!
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return
        section.dataset.seen = ''
        observer.disconnect()
      },
      { rootMargin: '0px 0px -12% 0px' },
    )
    observer.observe(section)
    return () => observer.disconnect()
  }, [])

  return <section ref={ref} {...props} />
}
