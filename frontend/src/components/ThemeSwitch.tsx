type Props = { dark: boolean; onToggle: (button: HTMLButtonElement) => void }

const icon = 'relative z-10 grid size-8 place-items-center transition-colors duration-300'

export function ThemeSwitch({ dark, onToggle }: Props) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      aria-label="Dark theme"
      title={dark ? 'Switch to light theme' : 'Switch to dark theme'}
      onClick={(event) => onToggle(event.currentTarget)}
      className="relative flex cursor-pointer rounded-full border border-line bg-card p-1 hover:border-accent"
    >
      <span
        aria-hidden
        className={`absolute top-1 left-1 size-8 rounded-full bg-accent transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none ${dark ? 'translate-x-8' : ''}`}
      />
      <span className={`${icon} ${dark ? 'text-muted' : 'text-on-accent'}`}>
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.500 1.500M17.500 17.500 19 19M5 19l1.500-1.500M17.500 6.500 19 5" />
        </svg>
      </span>
      <span className={`${icon} ${dark ? 'text-on-accent' : 'text-muted'}`}>
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden>
          <path d="M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500Z" />
        </svg>
      </span>
    </button>
  )
}
