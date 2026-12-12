import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DEFAULT_ADJUSTMENTS,
  DEFAULT_LIGHT,
  MAP_NAMES,
  type Adjustments,
  type LightSettings,
  type MapName,
  type MaterialJob,
  type MeshKind,
} from "../types";
import { mapUrl, resolveAssetUrl } from "../lib/api";
import {
  buildAdjustedMaps,
  downloadMapPng,
  exportZip,
  loadImage,
  thumbnailFromImage,
} from "../lib/maps";
import { addHistory } from "../lib/history";
import MapGallery from "./MapGallery";
import Preview3D from "./Preview3D";
import ControlsPanel from "./ControlsPanel";
import TilingPreview from "./TilingPreview";
import {
  AlertTriangleIcon,
  ArrowLeftIcon,
  LoaderIcon,
  PackageIcon,
} from "./icons";

interface ResultsProps {
  job: MaterialJob;
  originalSrc: string | null;
  onBack: () => void;
}

function ResultsSkeleton({ onBack }: { onBack: () => void }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <button type="button" className="btn" onClick={onBack}>
          <ArrowLeftIcon className="h-4 w-4" />
          New image
        </button>
        <div className="skeleton h-8 w-40 rounded-lg" aria-hidden="true" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
        <div className="card p-4">
          <div className="skeleton h-44 w-full rounded-lg" />
          <div className="mt-3 grid grid-cols-2 gap-2">
            {MAP_NAMES.map((name) => (
              <div key={name} className="skeleton aspect-square rounded-lg" />
            ))}
          </div>
        </div>
        <div className="card p-4">
          <div className="skeleton h-[320px] w-full rounded-lg" />
        </div>
        <div className="card space-y-3 p-4">
          {Array.from({ length: 5 }).map((_, index) => (
            <div key={index} className="skeleton h-6 w-full rounded" />
          ))}
        </div>
      </div>
      <p className="flex items-center justify-center gap-2 text-xs text-zinc-500 dark:text-zinc-400">
        <LoaderIcon className="h-3.5 w-3.5 animate-spin" />
        Loading generated maps…
      </p>
    </div>
  );
}

export default function Results({ job, originalSrc, onBack }: ResultsProps) {
  const [raw, setRaw] = useState<Record<
    MapName,
    HTMLImageElement
  > | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [adjusted, setAdjusted] = useState<Record<MapName, string> | null>(
    null,
  );
  const [adjustments, setAdjustments] =
    useState<Adjustments>(DEFAULT_ADJUSTMENTS);
  const [light, setLight] = useState<LightSettings>(DEFAULT_LIGHT);
  const [shape, setShape] = useState<MeshKind>("sphere");
  const [exporting, setExporting] = useState(false);
  const [exportMessage, setExportMessage] = useState<string | null>(null);
  const captureRef = useRef<(() => string | null) | null>(null);
  const savedRef = useRef(false);

  const rawUrls = useMemo(() => {
    const urls = {} as Record<MapName, string>;
    for (const name of MAP_NAMES) {
      const fromJob = job.maps?.[name];
      urls[name] = fromJob
        ? resolveAssetUrl(fromJob)
        : mapUrl(job.id, name);
    }
    return urls;
  }, [job]);

  useEffect(() => {
    let cancelled = false;
    setLoadError(null);
    setRaw(null);
    setAdjusted(null);

    Promise.all(
      MAP_NAMES.map(async (name) => {
        const image = await loadImage(rawUrls[name]);
        return [name, image] as const;
      }),
    )
      .then((entries) => {
        if (cancelled) return;
        setRaw(
          Object.fromEntries(entries) as Record<MapName, HTMLImageElement>,
        );
      })
      .catch(() => {
        if (cancelled) return;
        setLoadError(
          "Couldn't load the generated maps. The backend may be unreachable or the job may have expired.",
        );
      });

    return () => {
      cancelled = true;
    };
  }, [rawUrls, reloadKey]);

  useEffect(() => {
    if (!raw) return;
    const timer = window.setTimeout(() => {
      setAdjusted(buildAdjustedMaps(raw, adjustments));
    }, 120);
    return () => window.clearTimeout(timer);
  }, [raw, adjustments]);

  useEffect(() => {
    if (!raw || savedRef.current) return;
    savedRef.current = true;
    const thumb = thumbnailFromImage(raw.basecolor, 112);
    if (thumb) {
      addHistory({
        id: job.id,
        createdAt: Date.now(),
        thumb,
        modelVersion: job.model_version,
      });
    }
  }, [raw, job.id, job.model_version]);

  const updateAdjustments = useCallback(
    (patch: Partial<Adjustments>) =>
      setAdjustments((current) => ({ ...current, ...patch })),
    [],
  );
  const resetAdjustments = useCallback(
    () => setAdjustments(DEFAULT_ADJUSTMENTS),
    [],
  );
  const updateLight = useCallback(
    (patch: Partial<LightSettings>) =>
      setLight((current) => ({ ...current, ...patch })),
    [],
  );

  const handleDownloadMap = useCallback(
    async (map: MapName) => {
      if (!adjusted) return;
      try {
        await downloadMapPng(map, adjusted[map], job.id);
      } catch {
        setExportMessage("Couldn't encode that map for download.");
      }
    },
    [adjusted, job.id],
  );

  const handleExportZip = useCallback(async () => {
    if (!adjusted || exporting) return;
    setExporting(true);
    setExportMessage(null);
    try {
      const previewPng = captureRef.current?.() ?? null;
      await exportZip({
        job,
        maps: adjusted,
        adjustments,
        previewPng,
        resolution: raw
          ? `${raw.basecolor.naturalWidth} × ${raw.basecolor.naturalHeight}`
          : undefined,
      });
      setExportMessage(
        "ZIP downloaded: 5 maps, relit preview and engine README.",
      );
    } catch (err) {
      setExportMessage(
        err instanceof Error
          ? `Export failed: ${err.message}`
          : "Export failed. Try again.",
      );
    } finally {
      setExporting(false);
    }
  }, [adjusted, adjustments, exporting, job, raw]);

  if (loadError) {
    return (
      <div className="card mx-auto max-w-lg space-y-3 p-6 text-center">
        <AlertTriangleIcon className="mx-auto h-6 w-6 text-red-500" />
        <h1 className="text-base font-semibold">Maps unavailable</h1>
        <p className="text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
          {loadError}
        </p>
        <div className="flex flex-wrap justify-center gap-2">
          <button
            type="button"
            className="btn"
            onClick={() => setReloadKey((value) => value + 1)}
          >
            Retry
          </button>
          <button type="button" className="btn btn-primary" onClick={onBack}>
            Back to upload
          </button>
        </div>
      </div>
    );
  }

  if (!raw || !adjusted) {
    return <ResultsSkeleton onBack={onBack} />;
  }

  return (
    <div className="animate-fade-in space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn" onClick={onBack}>
          <ArrowLeftIcon className="h-4 w-4" />
          New image
        </button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-base font-semibold">
            Material{" "}
            <span className="font-mono">{job.id.slice(0, 10)}</span>
          </h1>
          <p className="text-[11px] text-zinc-500 dark:text-zinc-400">
            {job.model_version} · 5 maps · tuned locally in your browser
          </p>
        </div>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1.2fr)_minmax(0,0.9fr)]">
        <div className="space-y-4">
          <section className="card overflow-hidden" aria-labelledby="source-heading">
            <div className="flex items-center justify-between gap-2 px-3 pt-2.5">
              <h2
                id="source-heading"
                className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400"
              >
                Source
              </h2>
              <span className="badge">original</span>
            </div>
            <div className="p-3">
              {originalSrc ? (
                <img
                  src={originalSrc}
                  alt="Original uploaded photo"
                  className="mx-auto max-h-52 w-full rounded-lg object-contain"
                />
              ) : (
                <div className="space-y-1.5">
                  <img
                    src={adjusted.basecolor}
                    alt="Basecolor map (the original photo isn't stored for history items)"
                    className="mx-auto max-h-52 w-full rounded-lg object-contain"
                  />
                  <p className="text-center text-[10px] text-zinc-500 dark:text-zinc-400">
                    Original photo isn't stored for history items
                  </p>
                </div>
              )}
            </div>
          </section>

          <MapGallery
            maps={adjusted}
            rawMaps={rawUrls}
            originalSrc={originalSrc}
            onDownload={(map) => void handleDownloadMap(map)}
          />
        </div>

        <div className="space-y-4">
          <Preview3D
            maps={adjusted}
            shape={shape}
            onShapeChange={setShape}
            light={light}
            heightScale={adjustments.heightScale}
            captureRef={captureRef}
          />
          <TilingPreview maps={adjusted} />
        </div>

        <div className="space-y-4">
          <ControlsPanel
            adjustments={adjustments}
            onAdjustmentsChange={updateAdjustments}
            onResetAdjustments={resetAdjustments}
            light={light}
            onLightChange={updateLight}
          />

          <section className="card p-4" aria-labelledby="export-heading">
            <h2 id="export-heading" className="text-sm font-semibold">
              Export
            </h2>
            <button
              type="button"
              className="btn btn-primary mt-3 w-full"
              onClick={() => void handleExportZip()}
              disabled={exporting}
            >
              {exporting ? (
                <LoaderIcon className="h-4 w-4 animate-spin" />
              ) : (
                <PackageIcon className="h-4 w-4" />
              )}
              {exporting ? "Building ZIP…" : "Download ZIP (all maps)"}
            </button>
            <p className="mt-2 text-[11px] leading-relaxed text-zinc-500 dark:text-zinc-400">
              Includes all five PNGs, a relit preview and a README with Unity,
              Unreal, Godot, three.js and Blender import settings. Individual
              maps can be downloaded from the gallery.
            </p>
            {exportMessage ? (
              <p
                role="status"
                className="mt-2 text-[11px] font-medium text-brand-600 dark:text-brand-300"
              >
                {exportMessage}
              </p>
            ) : null}
          </section>
        </div>
      </div>
    </div>
  );
}
