// Opens Studio for a dataset in a new tab; if the browser blocks the new window, in this one.
export function openStudio(datasetId: string, open: (url: string, target: string) => unknown = (u, t) => window.open(u, t), assign: (url: string) => void = (u) => location.assign(u)) {
  const url = `/studio?dataset=${encodeURIComponent(datasetId)}`
  if (!open(url, '_blank')) assign(url)
}
