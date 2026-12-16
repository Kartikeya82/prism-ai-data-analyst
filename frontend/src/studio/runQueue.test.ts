import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRunQueue, type RunApi } from './runQueue'
import type { Run, StudioState } from './types'

const done = (tag: string): Run => ({ status: 'done', tiles: {}, engine: 'duckdb', dataset_version: tag })

function setup() {
  const started: StudioState[] = []
  const cancelled: string[] = []
  const api: RunApi = {
    start: async (state) => { started.push(state); return { run_id: `run${started.length}` } },
    get: async (id) => done(id),
    cancel: async (id) => { cancelled.push(id) },
  }
  const seen: string[] = []
  const hooks = { pending: vi.fn(), update: (run: Run) => seen.push(run.dataset_version), fail: vi.fn() }
  return { started, cancelled, seen, hooks, queue: createRunQueue(api, hooks, 300, 250) }
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('run queue', () => {
  it('ten rapid changes make one run, for the last state', async () => {
    const { queue, started, hooks, seen } = setup()
    for (let n = 0; n < 10; n++) {
      queue.schedule({ filters: { f: [`v${n}`] }, selections: {} })
      await vi.advanceTimersByTimeAsync(100)
    }
    expect(started).toHaveLength(0)  // each change inside the 300 ms window pushed the run back
    await vi.advanceTimersByTimeAsync(400)
    expect(started).toEqual([{ filters: { f: ['v9'] }, selections: {} }])
    expect(seen).toEqual(['run1'])
    expect(hooks.pending).toHaveBeenCalledTimes(10)
  })

  it('a change after a run has finished starts a new run', async () => {
    const { queue, started, seen } = setup()
    queue.schedule({ filters: {}, selections: { a: ['x'] } })
    await vi.advanceTimersByTimeAsync(300)
    expect(started).toHaveLength(1)
    queue.schedule({ filters: {}, selections: { a: ['y'] } })
    await vi.advanceTimersByTimeAsync(300)
    expect(started).toHaveLength(2)
    expect(seen).toEqual(['run1', 'run2'])
  })

  it('a run that is still going when the state changes is cancelled and its results are dropped', async () => {
    const started: string[] = []
    const cancelled: string[] = []
    const seen: string[] = []
    let release: (run: Run) => void = () => {}
    const api: RunApi = {
      start: async () => { started.push(`run${started.length + 1}`); return { run_id: started.at(-1)! } },
      get: (id) => (id === 'run1' ? new Promise<Run>((r) => { release = r }) : Promise.resolve(done(id))),
      cancel: async (id) => { cancelled.push(id) },
    }
    const queue = createRunQueue(api, { pending: () => {}, update: (r) => seen.push(r.dataset_version), fail: () => {} }, 300, 250)
    queue.schedule({ filters: {}, selections: {} })
    await vi.advanceTimersByTimeAsync(300)
    queue.schedule({ filters: { f: ['b'] }, selections: {} })  // the first run is still waiting on the engine
    expect(cancelled).toEqual(['run1'])
    release(done('stale'))
    await vi.advanceTimersByTimeAsync(300)
    expect(seen).toEqual(['run2'])
  })

  it('stop cancels what is running and starts nothing', async () => {
    const { queue, started } = setup()
    queue.schedule({ filters: {}, selections: {} })
    queue.stop()
    await vi.advanceTimersByTimeAsync(1000)
    expect(started).toHaveLength(0)
  })
})
