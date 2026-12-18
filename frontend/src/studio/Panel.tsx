import type { ReactNode } from 'react'

// A section of the Studio page that can be minimised: a card whose header says what it holds and whether it is
// open ("Hide") or closed ("Show"). Closed unless `open`; `onToggle` lets a panel load its content when first opened.
export default function Panel({ title, note, open, onToggle, children }: { title: string; note?: string; open?: boolean; onToggle?: (open: boolean) => void; children: ReactNode }) {
  return (
    <details {...(open ? { open: true } : {})} className="group card p-4 text-sm" onToggle={onToggle ? (e) => onToggle((e.currentTarget as HTMLDetailsElement).open) : undefined}>
      <summary className="flex cursor-pointer items-center justify-between gap-3">
        <span>
          <span className="font-semibold">{title}</span>
          {note && <span className="ml-2 text-[var(--muted)]">{note}</span>}
        </span>
        <span className="shrink-0 text-xs text-[var(--muted)]">
          <span className="group-open:hidden">Show</span>
          <span className="hidden group-open:inline">Hide</span>
        </span>
      </summary>
      {children}
    </details>
  )
}
