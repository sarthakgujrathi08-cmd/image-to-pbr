import { useState } from "react";
import { MAP_NAMES, type MapName } from "../types";
import Modal from "./Modal";
import { DownloadIcon } from "./icons";

const MAP_LABELS: Record<MapName, { label: string; hint: string }> = {
  basecolor: { label: "Basecolor", hint: "Albedo / diffuse color · sRGB" },
  normal: { label: "Normal", hint: "Tangent-space normals · linear" },
  roughness: { label: "Roughness", hint: "Micro-surface roughness · linear" },
  metallic: { label: "Metallic", hint: "Metalness mask · linear" },
  height: { label: "Height", hint: "Displacement / bump · linear" },
};

interface MapGalleryProps {
  maps: Record<MapName, string>;
  rawMaps: Record<MapName, string>;
  originalSrc: string | null;
  onDownload: (map: MapName) => void;
}

interface MapCardProps {
  name: MapName;
  adjustedSrc: string;
  rawSrc: string;
  originalSrc: string | null;
  onOpen: (map: MapName) => void;
  onDownload: (map: MapName) => void;
}

function MapCard({
  name,
  adjustedSrc,
  rawSrc,
  originalSrc,
  onOpen,
  onDownload,
}: MapCardProps) {
  const [comparing, setComparing] = useState(false);
  const meta = MAP_LABELS[name];
  const compareSrc =
    name === "basecolor" ? (originalSrc ?? rawSrc) : rawSrc;
  const compareLabel =
    name === "basecolor" && originalSrc ? "original" : "raw";

  return (
    <div
      className="group relative overflow-hidden rounded-xl border border-zinc-200 bg-white transition hover:border-brand-400 hover:shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-brand-500"
      onMouseEnter={() => setComparing(true)}
      onMouseLeave={() => setComparing(false)}
    >
      <button
        type="button"
        className="block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500"
        onClick={() => onOpen(name)}
        onFocus={() => setComparing(true)}
        onBlur={() => setComparing(false)}
        aria-label={`Enlarge ${meta.label} map`}
      >
        <div className="checker relative aspect-square overflow-hidden">
          <img
            src={comparing ? compareSrc : adjustedSrc}
            alt={`${meta.label} map preview`}
            className="h-full w-full object-cover"
            loading="lazy"
          />
          <span className="absolute left-1.5 top-1.5 rounded-full bg-zinc-950/70 px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide text-white">
            {comparing ? compareLabel : "adjusted"}
          </span>
        </div>
        <div className="px-2 py-1.5">
          <p className="text-[11px] font-medium">{meta.label}</p>
          <p className="truncate text-[10px] text-zinc-500 dark:text-zinc-400">
            {meta.hint}
          </p>
        </div>
      </button>
      <button
        type="button"
        className="absolute right-1.5 top-1.5 grid h-7 w-7 place-items-center rounded-lg bg-zinc-950/60 text-white opacity-0 backdrop-blur transition hover:bg-zinc-950/80 focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white group-hover:opacity-100"
        onClick={() => onDownload(name)}
        aria-label={`Download ${meta.label} map as PNG`}
      >
        <DownloadIcon className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export default function MapGallery({
  maps,
  rawMaps,
  originalSrc,
  onDownload,
}: MapGalleryProps) {
  const [enlarged, setEnlarged] = useState<MapName | null>(null);

  return (
    <>
      <section aria-labelledby="gallery-heading">
        <div className="mb-2 flex items-center justify-between gap-2">
          <h2
            id="gallery-heading"
            className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400"
          >
            Generated maps
          </h2>
          <span className="text-[10px] text-zinc-500 dark:text-zinc-400">
            Hover to compare
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-2">
          {MAP_NAMES.map((name) => (
            <MapCard
              key={name}
              name={name}
              adjustedSrc={maps[name]}
              rawSrc={rawMaps[name]}
              originalSrc={originalSrc}
              onOpen={setEnlarged}
              onDownload={onDownload}
            />
          ))}
        </div>
      </section>

      {enlarged ? (
        <Modal
          title={`${MAP_LABELS[enlarged].label} map`}
          onClose={() => setEnlarged(null)}
          wide
          footer={
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onDownload(enlarged)}
            >
              <DownloadIcon className="h-4 w-4" />
              Download PNG
            </button>
          }
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <figure>
              <div className="checker overflow-hidden rounded-lg border border-zinc-200 dark:border-zinc-800">
                <img
                  src={
                    enlarged === "basecolor"
                      ? (originalSrc ?? rawMaps[enlarged])
                      : rawMaps[enlarged]
                  }
                  alt={`${MAP_LABELS[enlarged].label} map, raw server output`}
                  className="aspect-square w-full object-contain"
                />
              </div>
              <figcaption className="mt-1.5 text-[11px] text-zinc-500 dark:text-zinc-400">
                {enlarged === "basecolor" && originalSrc
                  ? "Original photo"
                  : "Raw server output"}
              </figcaption>
            </figure>
            <figure>
              <div className="checker overflow-hidden rounded-lg border border-zinc-200 dark:border-zinc-800">
                <img
                  src={maps[enlarged]}
                  alt={`${MAP_LABELS[enlarged].label} map, adjusted`}
                  className="aspect-square w-full object-contain"
                />
              </div>
              <figcaption className="mt-1.5 text-[11px] text-zinc-500 dark:text-zinc-400">
                Adjusted with current settings
              </figcaption>
            </figure>
          </div>
          <p className="mt-3 text-[11px] text-zinc-500 dark:text-zinc-400">
            {MAP_LABELS[enlarged].hint}. Exports use the adjusted version.
          </p>
        </Modal>
      ) : null}
    </>
  );
}
