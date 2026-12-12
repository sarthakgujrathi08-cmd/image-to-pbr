import { useCallback, useEffect, useRef, useState } from "react";
import Uploader from "./components/Uploader";
import Processing from "./components/Processing";
import Results from "./components/Results";
import ThemeToggle, { type Theme } from "./components/ThemeToggle";
import TipsPanel from "./components/TipsPanel";
import {
  ArrowUpRightIcon,
  LayersIcon,
  LoaderIcon,
  TrashIcon,
} from "./components/icons";
import { ApiError, createMaterial, getHealth, getMaterial } from "./lib/api";
import { clearHistory, loadHistory } from "./lib/history";
import type { HistoryEntry, MaterialJob } from "./types";

type Screen =
  | { kind: "upload" }
  | { kind: "processing"; jobId: string; originalSrc: string | null }
  | { kind: "results"; job: MaterialJob; originalSrc: string | null };

interface HealthState {
  online: boolean;
  checked: boolean;
  version?: string;
}

const THEME_KEY = "image-to-pbr.theme";

function initialTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "dark" || stored === "light") return stored;
  } catch {
    // ignore
  }
  return window.matchMedia("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark";
}

const HOW_IT_WORKS = [
  "Upload, paste or shoot a photo of a flat material. Crop it if you like.",
  "The service generates basecolor, normal, roughness, metallic and height maps.",
  "Tune the maps, lighting and tiling in the browser - no server round trips.",
  "Export individual PNGs or a ZIP with a relit preview and engine README.",
];

export default function App() {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [screen, setScreen] = useState<Screen>({ kind: "upload" });
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(() => loadHistory());
  const [historyBusyId, setHistoryBusyId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthState>({
    online: false,
    checked: false,
  });
  const originalRef = useRef<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    document.documentElement.style.colorScheme = theme;
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  useEffect(() => {
    let active = true;
    async function check() {
      try {
        const controller = new AbortController();
        const timer = window.setTimeout(() => controller.abort(), 5000);
        const result = await getHealth(controller.signal).finally(() =>
          window.clearTimeout(timer),
        );
        if (active) {
          setHealth({
            online: result.status === "ok",
            checked: true,
            version: result.model_version,
          });
        }
      } catch {
        if (active) setHealth({ online: false, checked: true });
      }
    }
    void check();
    const interval = window.setInterval(() => void check(), 30000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (originalRef.current) URL.revokeObjectURL(originalRef.current);
    };
  }, []);

  const resetToUpload = useCallback(() => {
    if (originalRef.current) {
      URL.revokeObjectURL(originalRef.current);
      originalRef.current = null;
    }
    setUploadError(null);
    setScreen({ kind: "upload" });
    setHistory(loadHistory());
  }, []);

  const handleUpload = useCallback(
    async (file: File, options: { size: number }) => {
      setUploadBusy(true);
      setUploadError(null);
      try {
        const job = await createMaterial(file, { size: options.size });
        if (originalRef.current) URL.revokeObjectURL(originalRef.current);
        originalRef.current = URL.createObjectURL(file);
        setScreen({
          kind: "processing",
          jobId: job.id,
          originalSrc: originalRef.current,
        });
      } catch (err) {
        setUploadError(
          err instanceof Error ? err.message : "Upload failed. Try again.",
        );
      } finally {
        setUploadBusy(false);
      }
    },
    [],
  );

  const handleProcessingDone = useCallback((job: MaterialJob) => {
    setScreen({
      kind: "results",
      job,
      originalSrc: originalRef.current,
    });
  }, []);

  async function openHistory(entry: HistoryEntry) {
    if (historyBusyId) return;
    setHistoryBusyId(entry.id);
    setUploadError(null);
    try {
      const job = await getMaterial(entry.id);
      if (job.status === "done") {
        if (originalRef.current) {
          URL.revokeObjectURL(originalRef.current);
          originalRef.current = null;
        }
        setScreen({ kind: "results", job, originalSrc: null });
      } else if (job.status === "queued" || job.status === "processing") {
        setScreen({ kind: "processing", jobId: job.id, originalSrc: null });
      } else {
        setUploadError(job.error ?? "That material failed to generate.");
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setUploadError(
          "That material is no longer on the server. History only stores thumbnails.",
        );
      } else {
        setUploadError(
          err instanceof Error
            ? err.message
            : "Couldn't load that history item.",
        );
      }
    } finally {
      setHistoryBusyId(null);
    }
  }

  function handleClearHistory() {
    clearHistory();
    setHistory([]);
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-30 border-b border-zinc-200/80 bg-white/80 backdrop-blur dark:border-zinc-800/80 dark:bg-zinc-950/80">
        <div className="mx-auto flex h-14 w-full max-w-7xl items-center gap-3 px-3 sm:px-5">
          <button
            type="button"
            onClick={resetToUpload}
            className="flex items-center gap-2 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Image-to-PBR home"
          >
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-glow">
              <LayersIcon className="h-4 w-4" />
            </span>
            <span className="text-sm font-semibold tracking-tight">
              Image-to-PBR
            </span>
          </button>
          <span className="badge hidden sm:inline-flex">texture generator</span>

          <div className="ml-auto flex items-center gap-2">
            <span
              className="hidden items-center gap-1.5 rounded-full border border-zinc-200 px-2.5 py-1 text-[11px] text-zinc-600 dark:border-zinc-800 dark:text-zinc-300 sm:inline-flex"
              title={
                health.version
                  ? `Model ${health.version}`
                  : "Checking the PBR API"
              }
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  health.online
                    ? "bg-emerald-500"
                    : health.checked
                      ? "bg-red-500"
                      : "animate-pulse bg-zinc-400"
                }`}
              />
              {health.online
                ? "API online"
                : health.checked
                  ? "API offline"
                  : "Checking…"}
            </span>
            <ThemeToggle theme={theme} onChange={setTheme} />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-3 py-5 sm:px-5 sm:py-8">
        {screen.kind === "processing" ? (
          <Processing
            jobId={screen.jobId}
            originalSrc={screen.originalSrc}
            onDone={handleProcessingDone}
            onCancel={resetToUpload}
          />
        ) : screen.kind === "results" ? (
          <Results
            job={screen.job}
            originalSrc={screen.originalSrc}
            onBack={resetToUpload}
          />
        ) : (
          <div className="mx-auto grid max-w-6xl gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
            <div className="space-y-5">
              <div className="space-y-2">
                <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
                  Turn one photo into five PBR maps.
                </h1>
                <p className="max-w-xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
                  Upload a surface photo and get basecolor, normal, roughness,
                  metallic and height maps - then tune, preview and export them
                  without leaving the browser.
                </p>
              </div>

              <Uploader
                busy={uploadBusy}
                error={uploadError}
                onDismissError={() => setUploadError(null)}
                onUpload={handleUpload}
              />

              <section className="card p-4" aria-labelledby="history-heading">
                <div className="flex items-center justify-between gap-2">
                  <h2 id="history-heading" className="text-sm font-semibold">
                    Recent results
                  </h2>
                  {history.length > 0 ? (
                    <button
                      type="button"
                      className="btn h-7 gap-1 px-2 text-xs"
                      onClick={handleClearHistory}
                    >
                      <TrashIcon className="h-3.5 w-3.5" />
                      Clear
                    </button>
                  ) : null}
                </div>

                {history.length === 0 ? (
                  <p className="mt-2 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
                    Finished materials show up here. Only thumbnails are kept,
                    locally in your browser.
                  </p>
                ) : (
                  <ul className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-5">
                    {history.map((entry) => (
                      <li key={entry.id}>
                        <button
                          type="button"
                          onClick={() => void openHistory(entry)}
                          disabled={historyBusyId !== null}
                          className="group relative w-full overflow-hidden rounded-lg border border-zinc-200 text-left transition hover:border-brand-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-60 dark:border-zinc-800 dark:hover:border-brand-500"
                          aria-label={`Open material from ${new Date(entry.createdAt).toLocaleString()}`}
                        >
                          <img
                            src={entry.thumb}
                            alt=""
                            className="aspect-square w-full object-cover"
                          />
                          <span className="absolute inset-0 grid place-items-center bg-zinc-950/50 opacity-0 transition group-hover:opacity-100 group-focus-visible:opacity-100">
                            {historyBusyId === entry.id ? (
                              <LoaderIcon className="h-4 w-4 animate-spin text-white" />
                            ) : (
                              <ArrowUpRightIcon className="h-4 w-4 text-white" />
                            )}
                          </span>
                          <span className="block truncate px-1.5 py-1 text-[10px] text-zinc-500 dark:text-zinc-400">
                            {new Date(entry.createdAt).toLocaleDateString(
                              undefined,
                              { month: "short", day: "numeric" },
                            )}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>

            <div className="space-y-5">
              <TipsPanel />

              <section className="card p-4" aria-labelledby="how-heading">
                <h2 id="how-heading" className="text-sm font-semibold">
                  How it works
                </h2>
                <ol className="mt-3 space-y-2.5">
                  {HOW_IT_WORKS.map((step, index) => (
                    <li
                      key={step}
                      className="flex gap-2.5 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400"
                    >
                      <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-brand-500/10 text-[10px] font-semibold text-brand-600 dark:text-brand-300">
                        {index + 1}
                      </span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ol>
              </section>

              <section className="card p-4" aria-labelledby="privacy-heading">
                <h2 id="privacy-heading" className="text-sm font-semibold">
                  Local-first tuning
                </h2>
                <p className="mt-1.5 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
                  Adjustments, tiling checks and exports run on canvas in your
                  browser. Only the source image is sent to the generation
                  service.
                </p>
              </section>
            </div>
          </div>
        )}
      </main>

      <footer className="border-t border-zinc-200 py-4 text-center text-[11px] text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
        Image-to-PBR · client-side map tuning · exports stay on your machine
      </footer>
    </div>
  );
}
