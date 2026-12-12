import JSZip from "jszip";
import {
  MAP_NAMES,
  type Adjustments,
  type MapName,
  type MaterialJob,
} from "../types";

/* -------------------------------------------------------------------------- */
/* Image / canvas helpers                                                     */
/* -------------------------------------------------------------------------- */

export function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    // Needed to keep the canvas untainted when the API is on another origin.
    if (!src.startsWith("data:") && !src.startsWith("blob:")) {
      img.crossOrigin = "anonymous";
    }
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Could not load image"));
    img.src = src;
  });
}

export function drawImageToCanvas(
  img: HTMLImageElement,
  maxSize?: number,
): HTMLCanvasElement {
  const scale = maxSize
    ? Math.min(1, maxSize / Math.max(img.naturalWidth, img.naturalHeight))
    : 1;
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D is not available");
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas;
}

function clamp01(value: number): number {
  return value < 0 ? 0 : value > 1 ? 1 : value;
}

/**
 * Apply browser-side map tweaks. The server is never called again.
 * - normal: strength on X/Y, optional DirectX (green channel) flip, renormalize
 * - height: contrast around mid-gray
 * - roughness: contrast + bias
 * - metallic: optional clamp for organic materials
 */
export function applyMapAdjustments(
  img: HTMLImageElement,
  map: MapName,
  adj: Adjustments,
): HTMLCanvasElement {
  const canvas = drawImageToCanvas(img);
  if (map === "basecolor") return canvas;

  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas;

  const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const data = image.data;
  const {
    normalStrength,
    heightContrast,
    roughnessBias,
    roughnessContrast,
    metallicClamp,
    directX,
  } = adj;

  for (let i = 0; i < data.length; i += 4) {
    const r = data[i] / 255;
    const g = data[i + 1] / 255;
    const b = data[i + 2] / 255;

    if (map === "normal") {
      let x = (r * 2 - 1) * normalStrength;
      let y = (g * 2 - 1) * normalStrength;
      const z = b * 2 - 1;
      if (directX) y = -y;
      const len = Math.hypot(x, y, z) || 1;
      data[i] = (x / len) * 127.5 + 127.5;
      data[i + 1] = (y / len) * 127.5 + 127.5;
      data[i + 2] = (z / len) * 127.5 + 127.5;
    } else if (map === "height") {
      data[i] = clamp01((r - 0.5) * heightContrast + 0.5) * 255;
      data[i + 1] = clamp01((g - 0.5) * heightContrast + 0.5) * 255;
      data[i + 2] = clamp01((b - 0.5) * heightContrast + 0.5) * 255;
    } else if (map === "roughness") {
      const value = clamp01(
        (r - 0.5) * roughnessContrast + 0.5 + roughnessBias,
      );
      data[i] = value * 255;
      data[i + 1] = value * 255;
      data[i + 2] = value * 255;
    } else if (map === "metallic") {
      if (metallicClamp) {
        data[i] = Math.min(r, 0.2) * 255;
        data[i + 1] = Math.min(g, 0.2) * 255;
        data[i + 2] = Math.min(b, 0.2) * 255;
      }
    }
  }

  ctx.putImageData(image, 0, 0);
  return canvas;
}

export function canvasToDataUrl(canvas: HTMLCanvasElement): string {
  return canvas.toDataURL("image/png");
}

export function buildAdjustedMaps(
  raw: Record<MapName, HTMLImageElement>,
  adj: Adjustments,
): Record<MapName, string> {
  const out = {} as Record<MapName, string>;
  for (const map of MAP_NAMES) {
    out[map] = canvasToDataUrl(applyMapAdjustments(raw[map], map, adj));
  }
  return out;
}

/** Small square JPEG thumbnail (kept short so localStorage stays tiny). */
export function thumbnailFromImage(
  img: HTMLImageElement,
  size = 112,
): string {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";
  const scale = Math.max(size / img.naturalWidth, size / img.naturalHeight);
  const w = img.naturalWidth * scale;
  const h = img.naturalHeight * scale;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, (size - w) / 2, (size - h) / 2, w, h);
  return canvas.toDataURL("image/jpeg", 0.55);
}

/* -------------------------------------------------------------------------- */
/* Download / export helpers                                                  */
/* -------------------------------------------------------------------------- */

export function canvasToBlob(
  canvas: HTMLCanvasElement,
  type = "image/png",
): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Could not encode canvas"));
    }, type);
  });
}

export async function dataUrlToBlob(url: string): Promise<Blob> {
  const res = await fetch(url);
  return res.blob();
}

export function downloadBlob(blob: Blob, filename: string): void {
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}

export async function downloadMapPng(
  map: MapName,
  dataUrl: string,
  jobId: string,
): Promise<void> {
  const blob = await dataUrlToBlob(dataUrl);
  downloadBlob(blob, `${jobId}_${map}.png`);
}

export interface ZipOptions {
  job: MaterialJob;
  maps: Record<MapName, string>;
  adjustments: Adjustments;
  previewPng?: string | null;
  resolution?: string;
}

function yesNo(value: boolean): string {
  return value ? "on" : "off";
}

export function buildEngineReadme({
  job,
  adjustments,
  previewPng,
  resolution,
}: ZipOptions): string {
  const normalConvention = adjustments.directX
    ? "DirectX (Y-) - green channel flipped"
    : "OpenGL (Y+)";

  return [
    "Image-to-PBR texture export",
    "===========================",
    "",
    `Job:            ${job.id}`,
    `Model version:  ${job.model_version}`,
    `Generated:      ${new Date().toISOString()}`,
    `Resolution:     ${resolution ?? "as generated"}`,
    `Normal map:     ${normalConvention}`,
    "",
    "Browser adjustments applied",
    "----------------------------",
    `Normal strength:     ${adjustments.normalStrength.toFixed(2)}`,
    `Height contrast:     ${adjustments.heightContrast.toFixed(2)}`,
    `Height scale hint:   ${adjustments.heightScale.toFixed(2)}`,
    `Roughness bias:      ${adjustments.roughnessBias.toFixed(2)}`,
    `Roughness contrast:  ${adjustments.roughnessContrast.toFixed(2)}`,
    `Metallic clamp:      ${yesNo(adjustments.metallicClamp)}`,
    `DirectX normals:     ${yesNo(adjustments.directX)}`,
    "",
    "Files",
    "-----",
    "basecolor.png  Albedo / base color - sRGB",
    "normal.png     Tangent-space normal map - linear",
    "roughness.png  Roughness - linear",
    "metallic.png   Metalness - linear",
    "height.png     Height / displacement - linear",
    previewPng ? "preview.png    Relit 3D viewport capture" : "",
    "",
    "Engine import settings",
    "----------------------",
    "Unity (URP / HDRP)",
    "  Basecolor -> Base Map, sRGB enabled.",
    "  Normal    -> Normal Map (texture type Normal). If lighting looks",
    "               inverted, re-export with DirectX normals or tick",
    "               'Flip Green Channel' in the importer.",
    "  Metallic  -> Metallic (non-sRGB).",
    "  Roughness -> Smoothness = 1 - roughness (pack into the alpha of the",
    "               mask map) or use the Roughness input where available.",
    "  Height    -> Height map / parallax or use it for a displacement shader.",
    "",
    "Unreal Engine",
    "  Basecolor -> Base Color (sRGB).",
    "  Normal    -> Normal (Unreal expects DirectX / Y-; use DirectX export",
    "               if the surface lighting looks inverted).",
    "  Roughness -> Roughness (non-sRGB).",
    "  Metallic  -> Metallic (non-sRGB).",
    "  Height    -> Used with a displacement/parallax material node.",
    "",
    "Godot 4",
    "  Basecolor -> Albedo (sRGB).",
    "  Normal    -> Normal Map (Godot expects OpenGL / Y+).",
    "  Roughness -> Roughness. Metallic -> Metallic.",
    "  Height    -> Height (or feed a displacement/parallax node).",
    "",
    "three.js",
    "  map           = basecolor (SRGBColorSpace)",
    "  normalMap     = normal",
    "  roughnessMap  = roughness",
    "  metalnessMap  = metallic",
    "  displacementMap = height",
    "  Keep all non-color textures in NoColorSpace / linear encoding.",
    "",
    "Blender (Principled BSDF)",
    "  Base Color <- basecolor, Roughness <- roughness,",
    "  Metallic <- metallic, Normal <- Normal Map node <- normal,",
    "  Height <- Displacement (or Bump) node.",
    "",
    "Tip: these maps are generated from a single photo, so keep the source",
    "shot straight-on, evenly lit and free of hard shadows for best results.",
    "",
  ].join("\n");
}

export async function exportZip(opts: ZipOptions): Promise<void> {
  const zip = new JSZip();
  const folder = zip.folder(`${opts.job.id}_pbr`) ?? zip;

  for (const map of MAP_NAMES) {
    const blob = await dataUrlToBlob(opts.maps[map]);
    folder.file(`${map}.png`, blob);
  }
  if (opts.previewPng) {
    folder.file("preview.png", await dataUrlToBlob(opts.previewPng));
  }
  folder.file("README.txt", buildEngineReadme(opts));

  const blob = await zip.generateAsync({
    type: "blob",
    compression: "DEFLATE",
    compressionOptions: { level: 6 },
  });
  downloadBlob(blob, `${opts.job.id}_pbr.zip`);
}
