# The backend freeze of 7 Dec 2026

## What was seen

The page could not load or upload anything. Its requests to port 8000 piled up unanswered, then all
failed at 20:14:27 when the backend was stopped and started again.

## Cause

1. At 15:41 a question was answered. Its charts were then saved to MLflow in the background. Three
   images were exported (15:41:46, 15:41:59, 15:42:11), the next export never returned, and the run
   is still marked RUNNING. The chart library, kaleido, now and then does this.
2. At 15:57 a Python file changed, so `uvicorn --reload` told the server process to stop.
3. A Python process does not exit while a `ThreadPoolExecutor` job is running. The reloader waits for
   the old process with no time limit, while keeping the port open. Every later request queued there.

Nothing was recorded between 15:41 and 20:15. Steps 2 and 3 for that afternoon are inferred from
these times, since the backend's own terminal output was not kept.

## Reproduced

A small throwaway server, changed on disk while a background job was in each state:

| Background job | After the change |
|---|---|
| none | new server answered after 1 s |
| never returns (the code before `ba55dc5`) | silent, did not recover within 30 s |
| given up after a time limit (the code now) | silent briefly, then the new server answered |

## Fix

`ba55dc5` gives each chart export 30 s in a daemon thread, then saves the chart as JSON instead. It
was committed while the old backend was already frozen, so it took effect at the 20:14 restart.

## What can still happen

- A reload waits for work in progress, so it can pause for 30 s per stuck export, or while a model
  trains.
- `--reload` watches the whole repository, so editing a test or a script also restarts the backend.
  `uvicorn backend.main:app --reload --reload-dir backend --reload-dir orchestration` avoids that.
- Chart exports can still time out. The run is then saved with the chart as JSON, not an image.
