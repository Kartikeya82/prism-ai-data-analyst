import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";

type Phase = {
  name: string;
  goal: string;
  summary: string;
  weeks: [string, string][];
};

const DETAILS: Phase[] = [
  {
    name: "Foundation",
    goal: "“show me total revenue by region”",
    summary:
      "Load a file, ask about it in plain words, and get an answer with its method and a check.",
    weeks: [
      ["Project skeleton", "The app, the server and the test setup."],
      [
        "File loading and schema",
        "CSV, Excel, Parquet and JSON; column types found by rules, not by a model.",
      ],
      [
        "Queries and databases",
        "DuckDB queries in a sandbox, and read-only connections to SQLite and PostgreSQL.",
      ],
      [
        "The first question",
        "A question becomes one SQL query through the orchestrator.",
      ],
      [
        "Answer format and checkpoint",
        "Every answer carries the finding, the method, the code and a check.",
      ],
    ],
  },
  {
    name: "Exploratory analysis",
    goal: "“perform EDA on this dataset”",
    summary:
      "Statistics, outliers, correlations and distributions, each recomputed by independent code, with charts and a report.",
    weeks: [
      [
        "Descriptive statistics",
        "Summaries per column, and outliers by the IQR rule or z-scores.",
      ],
      [
        "Correlation and distributions",
        "Pearson or Spearman chosen by a normality test; distribution fits and category counts.",
      ],
      [
        "Charts",
        "Histograms, box plots, scatter plots, heatmaps and bars, chosen by rule and checked against the data.",
      ],
      [
        "The full report",
        "One question runs every analysis; the report downloads as a single file that works offline.",
      ],
    ],
  },
  {
    name: "Cleaning, statistics and models",
    goal: "“predict whether an order will be returned”",
    summary:
      "From raw data to a trained, explained model, with every figure checked.",
    weeks: [
      ["Data cleaning", "Missing values, duplicates and type fixes."],
      [
        "Encoding and scaling",
        "Turning categories and ranges into model-ready columns.",
      ],
      [
        "Hypothesis testing",
        "Tests with the p-value, effect size and sample size shown.",
      ],
      ["Regression", "Linear regression with its coefficients and fit."],
      [
        "Training and comparison",
        "Logistic regression, random forest and XGBoost for yes/no and category columns; linear regression for numbers. Compared fairly, with clusters found by k-means.",
      ],
      ["Explaining models", "Which columns mattered, and why."],
      ["Integration checkpoint", "Raw file to trained model in one flow."],
    ],
  },
  {
    name: "Tracking, live data and streaming",
    goal: "MLflow runs, watched folders, live APIs and Kafka",
    summary:
      "Every answer is tracked, new data can arrive by itself, and a live stream can be summarised as it comes in.",
    weeks: [
      [
        "MLflow logging",
        "Every answer is recorded as a run, with its method, checks and plots.",
      ],
      [
        "Comparing runs",
        "Two runs side by side in Prism, with badges taken from the run's tags.",
      ],
      [
        "Folder watcher",
        "A file dropped in a chosen folder is loaded, and the schema changes are shown.",
      ],
      [
        "API polling",
        "A JSON endpoint is read on a schedule, and column changes raise an alert.",
      ],
      ["Kafka producer", "A local Kafka with a simulated stream of events."],
      [
        "Streaming consumer",
        "Spark reads the stream in ten-second batches and writes a Delta table.",
      ],
      [
        "Live summary",
        "A panel that updates as batches arrive, each batch logged to MLflow.",
      ],
    ],
  },
  {
    name: "Polish and final video",
    goal: "Reports, demos, the write-up and a film",
    summary: "Making it ready to show. Planned, not built.",
    weeks: [
      [
        "Reports and history",
        "Downloadable reports of any analysis, and a history of past runs.",
      ],
      ["Demo flows", "Three demonstrations, polished and rehearsed."],
      [
        "Write-up",
        "The README, the technical write-up and the final submission.",
      ],
      ["Final video", "A three-minute film with a voiceover."],
    ],
  },
];

// Where each phase ends, in weeks from the start of the plan: the bar lights up to here.
export const phaseEnd = (p: number) =>
  DETAILS.slice(0, p + 1).reduce((sum, phase) => sum + phase.weeks.length, 0);

// The details of the phase under the pointer, in a glass panel. Its space is always reserved,
// so the page does not move when the pointer does.
export function PhasePanel({
  phase,
  built,
  lit,
}: {
  phase: number | null;
  built: number;
  lit: number;
}) {
  const detail = phase === null ? null : DETAILS[phase];
  const start =
    phase === null ? 0 : phaseEnd(phase) - DETAILS[phase].weeks.length;
  return (
    <div
      aria-live="polite"
      className="glass-panel h-full min-h-[26rem] rounded-3xl p-6 sm:p-8"
    >
      {detail === null || phase === null ? (
        <div className="flex h-full min-h-[20rem] w-full flex-col items-center justify-center">
          <RoutePath lit={lit} />
          <p className="mt-2 text-center text-sm text-muted">
            Point at a phase to see what it covers. {built} of{" "}
            {DETAILS.reduce((sum, d) => sum + d.weeks.length, 0)} weeks are
            built.
          </p>
        </div>
      ) : (
        <div key={phase} className="panel-swap">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h3 className="text-2xl font-semibold tracking-tight">
              Phase {phase + 1}: {detail.name}
            </h3>
            <span className="text-sm text-muted">
              Weeks {start + 1} to {phaseEnd(phase)}
            </span>
          </div>
          <p className="mt-2 max-w-[60ch] text-muted">{detail.summary}</p>
          <p className="mt-3 font-mono text-[0.8125rem]">{detail.goal}</p>
          <ol className="mt-5 grid gap-x-10 gap-y-3 sm:grid-cols-2">
            {detail.weeks.map(([title, text], w) => {
              const done = start + w < built;
              return (
                <li key={title} className="flex gap-3">
                  <span
                    aria-hidden
                    className={`mt-1.5 size-2.5 shrink-0 rounded-full ${done ? "bg-accent" : "border border-muted"}`}
                  />
                  <span>
                    <span className="font-semibold">
                      Week {start + w + 1}: {title}
                    </span>
                    <span className="sr-only">
                      {done ? " (built)" : " (planned)"}
                    </span>
                    <span className="block text-sm text-muted">{text}</span>
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </div>
  );
}

// A winding road from phase 1 to phase 4. Its dotted line lights up and glows as the weeks bar fills,
// so the two travel together, and it starts over with the tour. Each phase sits where its last week falls.
const ROAD =
  "M70 30 C 300 30, 330 120, 200 165 S 30 225, 140 285 S 330 350, 250 400";
const SVG = "http://www.w3.org/2000/svg";
function RoutePath({ lit }: { lit: number }) {
  const total = phaseEnd(DETAILS.length - 1);
  const road = useMemo(() => {
    const element = document.createElementNS(SVG, "path");
    element.setAttribute("d", ROAD);
    const length = element.getTotalLength();
    return {
      length,
      at: (fraction: number) => element.getPointAtLength(fraction * length),
    };
  }, []);
  const progress = Math.min(lit / total, 1);
  const head = road.at(progress);
  return (
    <div className="relative min-h-[18rem] w-full flex-1">
      <svg
        viewBox="30 10 340 420"
        role="img"
        aria-label="The route from phase 1 to phase 5"
        className="absolute inset-0 size-full overflow-visible"
      >
        <defs>
          <mask
            id="road-lit"
            maskUnits="userSpaceOnUse"
            x="-20"
            y="-20"
            width="440"
            height="480"
          >
            <path
              d={ROAD}
              fill="none"
              stroke="white"
              strokeWidth="24"
              strokeLinecap="round"
              strokeDasharray={`${progress * road.length} ${road.length}`}
            />
          </mask>
        </defs>
        <path
          d={ROAD}
          fill="none"
          className="stroke-line"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray="1 11"
        />
        <g mask="url(#road-lit)" className="route-glow">
          <path
            d={ROAD}
            fill="none"
            className="stroke-accent"
            strokeWidth="4"
            strokeLinecap="round"
            strokeDasharray="1 11"
          />
        </g>
        {progress > 0 && (
          <circle
            cx={head.x}
            cy={head.y}
            r="6"
            className="route-head fill-accent"
          />
        )}
        {DETAILS.map((phase, p) => {
          const end = phaseEnd(p);
          const spot = road.at(end / total);
          const reached = lit >= end - 0.01;
          const left = spot.x > 200;
          return (
            <g key={phase.name}>
              <circle
                cx={spot.x}
                cy={spot.y}
                r="13"
                className={`${reached ? "fill-accent route-glow" : "fill-card stroke-line"}`}
                strokeWidth="2"
              />
              <text
                x={spot.x}
                y={spot.y + 4.5}
                textAnchor="middle"
                className={`text-[12px] font-bold ${reached ? "fill-on-accent" : "fill-muted"}`}
              >
                {p + 1}
              </text>
              <foreignObject
                x={left ? spot.x - 26 - 150 : spot.x + 26}
                y={spot.y - 24}
                width="150"
                height="64"
                style={{ overflow: "visible" }}
              >
                <div
                  className={`flex ${left ? "justify-end text-right" : "justify-start text-left"}`}
                >
                  <div
                    className="road-label"
                    style={{ "--p": p } as CSSProperties}
                  >
                    <span className="block text-[14px] leading-tight font-semibold text-ink">
                      Phase {p + 1}
                    </span>
                    <span className="mt-0.5 block text-[12px] leading-snug text-muted">
                      {phase.name}
                    </span>
                  </div>
                </div>
              </foreignObject>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// Moves a number toward its target smoothly, so a bar neither jumps nor lingers.
function useSmooth(target: number) {
  const [value, setValue] = useState(target);
  const now = useRef(target);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  useEffect(() => {
    if (still) return;
    let frame = 0;
    let last = performance.now();
    const tick = (time: number) => {
      const step = Math.min(time - last, 50);
      last = time;
      // Exponential easing, with a floor so that it arrives rather than creeping up to the target.
      const gap = target - now.current;
      const tau = gap < -8 ? 650 : 320; // a long drain, such as the tour starting over, is gentler
      const move =
        gap * (1 - Math.exp(-step / tau)) + Math.sign(gap) * step * 0.0008;
      now.current =
        Math.abs(move) >= Math.abs(gap) ? target : now.current + move;
      setValue(now.current);
      if (now.current !== target) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, still]);
  return still ? target : value;
}

// Pointed at nothing, the bar travels the route by itself: start, then each phase to the last.
const STOPS = [null, 0, 1, 2, 3, 4] as const;
const STOP_MS = [1400, 2600, 2600, 2600, 2600, 2600];

type Row = { name: string; weeks: number; when: string; status: string };

export function RoadmapTrack({
  phases,
  built,
}: {
  phases: Row[];
  built: number;
}) {
  const total = phases.reduce((sum, p) => sum + p.weeks, 0);
  const [hover, setHover] = useState<number | null>(null); // under the pointer or focus
  const [pinned, setPinned] = useState<number | null>(null); // a tap, for screens without a pointer
  const [stop, setStop] = useState(0);
  const touring =
    hover === null &&
    pinned === null &&
    !matchMedia("(prefers-reduced-motion: reduce)").matches;

  useEffect(() => {
    if (!touring) return;
    const timer = setTimeout(
      () => setStop((stop + 1) % STOPS.length),
      STOP_MS[stop],
    );
    return () => clearTimeout(timer);
  }, [touring, stop]);

  const shown = hover ?? pinned ?? (touring ? STOPS[stop] : null);
  const target = shown === null ? (touring ? 0 : built) : phaseEnd(shown);
  const lit = useSmooth(target);
  const starts = phases.map((_, p) =>
    phases.slice(0, p).reduce((sum, x) => sum + x.weeks, 0),
  );

  return (
    <>
      <div
        role="img"
        aria-label={`${built} of ${total} weeks built`}
        className="mt-14"
      >
        <div className="flex gap-3">
          {phases.map((phase, p) => (
            <div
              key={phase.name}
              className="flex gap-1"
              style={{ flex: phase.weeks }}
            >
              {Array.from({ length: phase.weeks }, (_, w) => {
                const week = starts[p] + w;
                const fill = Math.min(Math.max(lit - week, 0), 1); // how much of this week the bar has reached
                return (
                  <span
                    key={w}
                    style={{ "--i": week } as CSSProperties}
                    className="week relative h-10 flex-1 overflow-hidden rounded-sm border border-line bg-card"
                  >
                    <span
                      className={`week-fill absolute inset-y-0 left-0 ${week < built ? "bg-accent" : "bg-accent/35"}`}
                      style={{
                        width: `${fill * 100}%`,
                        opacity: fill > 0 ? 1 : 0,
                      }}
                    />
                  </span>
                );
              })}
            </div>
          ))}
        </div>
        <div aria-hidden className="mt-2 flex gap-3">
          {phases.map((phase, p) => (
            <span
              key={phase.name}
              style={{ flex: phase.weeks }}
              className={`truncate text-xs transition-colors duration-300 ${shown === p ? "font-semibold text-ink" : "text-muted"}`}
            >
              {p + 1}. {phase.name}
            </span>
          ))}
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-12 lg:items-stretch">
        <ol className="lg:col-span-5">
          {phases.map((phase, i) => (
            <li
              key={phase.name}
              data-anim
              style={{ "--i": i } as CSSProperties}
              className="py-1"
            >
              <button
                type="button"
                data-touring={(touring && shown === i) || undefined}
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                onClick={() => setPinned(pinned === i ? null : i)}
                aria-pressed={pinned === i}
                className="phase-card flex w-full cursor-pointer gap-5 rounded-2xl px-5 py-6 text-left"
              >
                <span className="font-display text-4xl leading-none text-accent">
                  {i + 1}
                </span>
                <span>
                  <span className="block text-lg font-semibold">
                    {phase.name}
                  </span>
                  <span className="block text-sm text-muted">{phase.when}</span>
                  <span className="mt-2 block text-muted">{phase.status}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
        <div className="lg:col-span-7">
          <PhasePanel phase={hover ?? pinned} built={built} lit={lit} />
        </div>
      </div>
    </>
  );
}
