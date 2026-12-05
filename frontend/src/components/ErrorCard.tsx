export function ErrorCard({ title, message }: { title: string; message: string }) {
  return (
    <div role="alert" className="card mt-2 max-h-40 overflow-y-auto p-3 text-xs leading-relaxed break-words">
      <p className="font-bold">{title}</p>
      <p className="mt-1 text-muted">{message}</p>
    </div>
  )
}
