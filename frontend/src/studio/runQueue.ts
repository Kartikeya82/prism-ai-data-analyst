import type { Run, StudioState } from './types'

// Runs the dashboard for the state the page is in. Changes are held for 300 ms so that a burst
// (typing in a filter, ticking several values) makes one run; a new state cancels the run before it,
// and nothing from a run that has been replaced reaches the page.

export type RunApi = {
  start: (state: StudioState) => Promise<{ run_id: string }>
  get: (id: string) => Promise<Run>
  cancel: (id: string) => Promise<unknown>
}

export type Hooks = {
  pending: () => void // the state changed: what is on screen is out of date
  update: (run: Run) => void // the newest run's results so far
  fail: (message: string) => void
}

export function createRunQueue(api: RunApi, hooks: Hooks, wait = 300, poll = 250) {
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let current: string | undefined

  const stopCurrent = () => {
    if (current) void api.cancel(current).catch(() => {}) // best effort: the run may be over already
    current = undefined
  }

  const go = async (state: StudioState, mine: number) => {
    try {
      const started = await api.start(state)
      if (mine !== generation) return void api.cancel(started.run_id).catch(() => {})
      current = started.run_id
      for (;;) {
        const got = await api.get(started.run_id)
        if (mine !== generation) return
        hooks.update(got)
        if (got.status !== 'running') break
        await new Promise((r) => setTimeout(r, poll))
        if (mine !== generation) return
      }
      current = undefined
    } catch (e) {
      if (mine === generation) hooks.fail((e as Error).message)
    }
  }

  return {
    schedule(state: StudioState) {
      generation += 1
      const mine = generation
      clearTimeout(timer)
      stopCurrent()
      hooks.pending()
      timer = setTimeout(() => void go(state, mine), wait)
    },
    stop() {
      generation += 1
      clearTimeout(timer)
      stopCurrent()
    },
  }
}
