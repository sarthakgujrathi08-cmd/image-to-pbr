import { useEffect, useRef, useState } from "react";
import { ApiError, pollMaterial } from "../lib/api";
import { MAP_NAMES, type MaterialJob, type MapName } from "../types";
import { LoaderIcon, XIcon } from "./icons";

interface ProcessingProps {
  jobId: string;
  originalSrc: string | null;
  onDone: (job: MaterialJob) => void;
  onCancel: () => void;
}

const MAP_LABELS: Record<MapName, string> = {
  basecolor: "Basecolor",
  normal: "Normal",
  roughness: "Roughness",
  metallic: "Metallic",
  height: "Height",
};

interface PollError {
  message: string;
  retryable: boolean;
}

export default function Processing({
  jobId,
  originalSrc,
  onDone,
  onCancel,
}: ProcessingProps) {
  const [job, setJob] = useState<MaterialJob | null>(null);
  const [error, setError] = useState<PollError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const startedAt = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    }, 500);
    return () => window.clearInterval(timer);
  }, [attempt]);

  useEffect(() => {
    const controller = new AbortController();
    abortRef.current = controller;
    let active = true;
    setError(null);

    pollMaterial(jobId, {
      signal: controller.signal,
      onUpdate: (update) => {
        if (active) setJob(update);
      },
    })
      .then((final) => {
        if (!active) return;
        if (final.status === "done") {
          onDone(final);
        } else {
          setError({
            message:
              final.error ?? "The generator reported an error for this job.",
            retryable: false,
          });
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof ApiError && err.code === "aborted") return;
        setError({
          message:
            err instanceof Error
              ? err.message
              : "Something went wrong while waiting for the generator.",
          retryable: true,
        });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [jobId, attempt, onDone]);

  function handleCancel() {
    abortRef.current?.abort();
    onCancel();
  }

  const status = job?.status ?? "queued";
  const progress =
    status === "done"
      ? 100
      : Math.min(95, 8 + Math.round((elapsed / 120) * 87));
  const statusLabel =
    status === "queued"
      ? "Queued – waiting for a worker"
      : status === "processing"
        ? "Generating PBR maps…"
        : "Starting…";

  return (
    <section
      className="card mx-auto max-w-3xl p-4 sm:p-6"
      aria-labelledby="processing-heading"
      aria-busy="true"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 id="processing-heading" className="text-lg font-semibold">
            Generating your material
          </h1>
          <p className="mt-1 text-xs text-zinc-600 dark:text-zinc-400">
            Job <span className="font-mono">{jobId.slice(0, 12)}</span>
            {job?.model_version ? ` · ${job.model_version}` : ""}
          </p>
        </div>
        <button type="button" className="btn" onClick={handleCancel}>
          <XIcon className="h-4 w-4" />
          Cancel
        </button>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <div className="overflow-hidden rounded-xl border border-zinc-200 bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-950">
          {originalSrc ? (
            <img
              src={originalSrc}
              alt="Source photo being processed"
              className="h-full max-h-60 w-full object-contain"
            />
          ) : (
            <div className="skeleton h-44 w-full" aria-hidden="true" />
          )}
        </div>

        <div>
          <div className="grid grid-cols-5 gap-1.5" aria-hidden="true">
            {MAP_NAMES.map((map) => (
              <div key={map} className="space-y-1">
                <div className="skeleton aspect-square rounded-md" />
                <p className="truncate text-center text-[9px] text-zinc-500 dark:text-zinc-400">
                  {MAP_LABELS[map]}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-4">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span
                className="flex items-center gap-1.5 font-medium"
                aria-live="polite"
              >
                {!error ? (
                  <LoaderIcon className="h-3.5 w-3.5 animate-spin text-brand-500" />
                ) : null}
                {statusLabel}
              </span>
              <span className="tabular-nums text-zinc-500 dark:text-zinc-400">
                {elapsed}s
              </span>
            </div>
            <div
              className="mt-2 h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
              role="progressbar"
              aria-label="Generation progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progress}
            >
              <div
                className="h-full rounded-full bg-brand-500 transition-[width] duration-700"
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="mt-2 text-[11px] text-zinc-500 dark:text-zinc-400">
              Usually 10–30 seconds. You can cancel at any time and return to
              the upload screen.
            </p>
          </div>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200"
        >
          <p className="font-medium">Generation stopped</p>
          <p className="mt-1 leading-relaxed">{error.message}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {error.retryable ? (
              <button
                type="button"
                className="btn h-8 px-2.5 text-xs"
                onClick={() => setAttempt((value) => value + 1)}
              >
                Retry
              </button>
            ) : null}
            <button
              type="button"
              className="btn h-8 px-2.5 text-xs"
              onClick={onCancel}
            >
              Start over
            </button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
