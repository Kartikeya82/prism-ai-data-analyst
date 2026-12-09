// Resolves with the response body, or throws a sentence that can be shown to the user.
export async function request(url: string, init?: RequestInit) {
  const response = await fetch(url, init).catch(() => null)
  const body = await response?.json().catch(() => null)
  if (response?.ok && body) return body
  const message = typeof body?.detail === 'string' ? body.detail : 'The backend did not respond. Start it with: uvicorn backend.main:app --reload'
  throw Object.assign(new Error(message), { status: response?.status, suggestion: typeof body?.suggestion === 'string' ? body.suggestion : undefined, declined: body?.declined === true })
}

export const postJson = (url: string, body: unknown) =>
  request(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
