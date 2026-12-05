// A fine-line rosette, like the security printing on a certificate.
const ROSETTE = Array.from({ length: 721 }, (_, i) => {
  const t = (i / 720) * Math.PI * 2
  const r = 24 + 4.5 * Math.sin(18 * t)
  return `${(32 + r * Math.cos(t)).toFixed(2)},${(32 + r * Math.sin(t)).toFixed(2)}`
}).join(' ')

export function Seal({ passed }: { passed: boolean }) {
  return (
    <svg
      viewBox="0 0 64 64"
      className={`size-16 shrink-0 ${passed ? 'text-pass' : 'text-muted'}`}
      fill="none"
      stroke="currentColor"
      aria-hidden
    >
      <polygon points={ROSETTE} strokeWidth="0.6" />
      <polygon points={ROSETTE} strokeWidth="0.6" transform="rotate(10 32 32)" />
      <circle cx="32" cy="32" r="17" strokeWidth="1" />
      {passed ? (
        <path d="m24 32.5 5.5 5.5L41 26.5" strokeWidth="3" strokeLinecap="round" />
      ) : (
        <path d="M25 32h14" strokeWidth="2.500" strokeLinecap="round" />
      )}
    </svg>
  )
}
