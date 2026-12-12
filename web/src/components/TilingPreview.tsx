import { useState } from "react";
import { MAP_NAMES, type AdjustedMaps, type MapName } from "../types";

const MAP_LABELS: Record<MapName, string> = {
  basecolor: "Basecolor",
  normal: "Normal",
  roughness: "Roughness",
  metallic: "Metallic",
  height: "Height",
};

const TILE_OPTIONS = [1, 2, 4] as const;
type TileCount = (typeof TILE_OPTIONS)[number];

interface TilingPreviewProps {
  maps: AdjustedMaps;
}

export default function TilingPreview({ maps }: TilingPreviewProps) {
  const [tiles, setTiles] = useState<TileCount>(2);
  const [map, setMap] = useState<MapName>("basecolor");

  return (
    <section className="card p-3" aria-labelledby="tiling-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="tiling-heading"
          className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400"
        >
          Tiling check
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={map}
            onChange={(event) => setMap(event.target.value as MapName)}
            className="input h-7 py-0 text-xs"
            aria-label="Map to tile"
          >
            {MAP_NAMES.map((name) => (
              <option key={name} value={name}>
                {MAP_LABELS[name]}
              </option>
            ))}
          </select>
          <div className="seg" role="group" aria-label="Tiling amount">
            {TILE_OPTIONS.map((count) => (
              <button
                key={count}
                type="button"
                aria-pressed={tiles === count}
                onClick={() => setTiles(count)}
                className={`seg-btn ${tiles === count ? "seg-btn-active" : ""}`}
              >
                {count}×{count}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="mt-3 flex justify-center">
        <div
          className="checker aspect-square w-full max-w-[280px] overflow-hidden rounded-lg border border-zinc-200 dark:border-zinc-800"
          role="img"
          aria-label={`${MAP_LABELS[map]} map tiled ${tiles} by ${tiles}`}
          style={{
            backgroundImage: `url(${maps[map]})`,
            backgroundSize: `${100 / tiles}% ${100 / tiles}%`,
            backgroundRepeat: "repeat",
          }}
        />
      </div>
      <p className="mt-2 text-[11px] text-zinc-500 dark:text-zinc-400">
        Look for seams at the tile borders. 2×2 and 4×4 expose repetition
        early.
      </p>
    </section>
  );
}
