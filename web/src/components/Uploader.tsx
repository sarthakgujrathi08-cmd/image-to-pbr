import { useCallback, useEffect, useRef, useState } from "react";
import CropDialog from "./CropDialog";
import {
  AlertTriangleIcon,
  CameraIcon,
  ClipboardIcon,
  CropIcon,
  ImageIcon,
  LayersIcon,
  LoaderIcon,
  UploadIcon,
  XIcon,
} from "./icons";

interface SelectedImage {
  file: File;
  previewUrl: string;
  width: number;
  height: number;
}

export interface UploaderProps {
  busy: boolean;
  error: string | null;
  onDismissError: () => void;
  onUpload: (file: File, options: { size: number }) => Promise<void>;
}

const ACCEPT = "image/jpeg,image/png,image/webp";
const MAX_BYTES = 20 * 1024 * 1024;
const MIN_SIDE = 256;
const SIZES = [512, 1024, 2048] as const;

const SAMPLE_IMAGES = [
  { file: "brick.png", label: "Brick wall" },
  { file: "metal.png", label: "Brushed metal" },
  { file: "stone.png", label: "Stone surface" },
];

function sampleUrl(file: string): string {
  return `${import.meta.env.BASE_URL}samples/${file}`;
}

function readImageSize(
  url: string,
): Promise<{ width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () =>
      resolve({ width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => reject(new Error("Could not decode image"));
    img.src = url;
  });
}

export default function Uploader({
  busy,
  error,
  onDismissError,
  onUpload,
}: UploaderProps) {
  const [selected, setSelected] = useState<SelectedImage | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [cropOpen, setCropOpen] = useState(false);
  const [size, setSize] = useState<number>(512);
  const [sampleLoading, setSampleLoading] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!selected) return;
    const url = selected.previewUrl;
    return () => URL.revokeObjectURL(url);
  }, [selected]);

  const acceptFile = useCallback(
    async (file: File) => {
      setLocalError(null);
      onDismissError();

      const type = file.type.toLowerCase();
      const supported =
        ["image/jpeg", "image/png", "image/webp"].includes(type) ||
        /\.(jpe?g|png|webp)$/i.test(file.name);
      if (!supported) {
        setLocalError("Unsupported file type. Use a JPG, PNG or WebP image.");
        return;
      }
      if (file.size > MAX_BYTES) {
        setLocalError(
          `That image is ${(file.size / (1024 * 1024)).toFixed(1)} MB. The limit is 20 MB.`,
        );
        return;
      }

      const url = URL.createObjectURL(file);
      try {
        const { width, height } = await readImageSize(url);
        if (Math.min(width, height) < MIN_SIDE) {
          URL.revokeObjectURL(url);
          setLocalError(
            `Image is ${width}×${height}px. The short side must be at least ${MIN_SIDE}px.`,
          );
          return;
        }
        setSelected({ file, previewUrl: url, width, height });
      } catch {
        URL.revokeObjectURL(url);
        setLocalError("Couldn't read that image. Try another file.");
      }
    },
    [onDismissError],
  );

  useEffect(() => {
    const onPaste = (event: ClipboardEvent) => {
      const files = Array.from(event.clipboardData?.files ?? []);
      const file = files.find((item) => item.type.startsWith("image/"));
      if (file) {
        event.preventDefault();
        void acceptFile(file);
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [acceptFile]);

  function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (file) void acceptFile(file);
  }

  async function pasteFromClipboard() {
    type ClipboardReader = {
      read?: () => Promise<
        Array<{
          types: string[];
          getType: (type: string) => Promise<Blob>;
        }>
      >;
    };
    const clipboard = navigator.clipboard as unknown as
      | ClipboardReader
      | undefined;
    if (!clipboard?.read) {
      setLocalError("Clipboard images aren't exposed here. Press Ctrl+V instead.");
      return;
    }
    try {
      const items = await clipboard.read();
      for (const item of items) {
        const type = item.types.find((value) => value.startsWith("image/"));
        if (type) {
          const blob = await item.getType(type);
          const extension = type.split("/")[1] || "png";
          await acceptFile(
            new File([blob], `clipboard.${extension}`, { type }),
          );
          return;
        }
      }
      setLocalError("No image found on the clipboard.");
    } catch {
      setLocalError("Clipboard access was blocked. Press Ctrl+V instead.");
    }
  }

  async function loadSample(file: string, label: string) {
    setSampleLoading(file);
    setLocalError(null);
    try {
      const res = await fetch(sampleUrl(file));
      if (!res.ok) throw new Error("Sample not found");
      const blob = await res.blob();
      await acceptFile(
        new File([blob], `sample-${label.toLowerCase().replace(/\s+/g, "-")}.png`, {
          type: "image/png",
        }),
      );
    } catch {
      setLocalError(
        "Couldn't load that sample. Run `npm run samples` to regenerate them.",
      );
    } finally {
      setSampleLoading(null);
    }
  }

  async function submit() {
    if (!selected || busy) return;
    await onUpload(selected.file, { size });
  }

  const message = localError ?? error;
  const canRetry = Boolean(error && selected);

  return (
    <section className="card p-4 sm:p-5" aria-labelledby="upload-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="upload-heading" className="text-sm font-semibold">
          Source image
        </h2>
        <span className="badge">JPG · PNG · WebP · 20 MB</span>
      </div>

      {message ? (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2.5 rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200"
        >
          <AlertTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <p className="flex-1 leading-relaxed">{message}</p>
          {canRetry ? (
            <button
              type="button"
              onClick={() => void submit()}
              className="shrink-0 font-semibold underline underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            >
              Retry
            </button>
          ) : null}
          <button
            type="button"
            aria-label="Dismiss error"
            className="shrink-0 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            onClick={() => {
              setLocalError(null);
              onDismissError();
            }}
          >
            <XIcon className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {selected ? (
        <div className="mt-3 animate-fade-in space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="min-w-0 flex-1 overflow-hidden rounded-xl border border-zinc-200 bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-950">
              <img
                src={selected.previewUrl}
                alt="Selected source"
                className="mx-auto max-h-72 w-full object-contain"
              />
            </div>
            <div className="flex shrink-0 flex-row gap-2 sm:w-36 sm:flex-col">
              <button
                type="button"
                className="btn flex-1"
                onClick={() => setCropOpen(true)}
                disabled={busy}
              >
                <CropIcon className="h-4 w-4" />
                Crop
              </button>
              <button
                type="button"
                className="btn flex-1"
                onClick={() => fileInputRef.current?.click()}
                disabled={busy}
              >
                <ImageIcon className="h-4 w-4" />
                Replace
              </button>
              <button
                type="button"
                className="btn btn-ghost flex-1"
                onClick={() => setSelected(null)}
                disabled={busy}
              >
                <XIcon className="h-4 w-4" />
                Remove
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium">
                {selected.file.name}
              </p>
              <p className="text-[11px] tabular-nums text-zinc-500 dark:text-zinc-400">
                {selected.width} × {selected.height}px ·{" "}
                {(selected.file.size / (1024 * 1024)).toFixed(2)} MB
              </p>
            </div>
            <div>
              <span className="field-label" id="output-size-label">
                Output size
              </span>
              <div
                className="seg mt-1 flex"
                role="group"
                aria-labelledby="output-size-label"
              >
                {SIZES.map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={size === value}
                    onClick={() => setSize(value)}
                    disabled={busy}
                    className={`seg-btn flex-1 ${
                      size === value ? "seg-btn-active" : ""
                    }`}
                  >
                    {value}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-primary w-full"
            onClick={() => void submit()}
            disabled={busy}
          >
            {busy ? (
              <LoaderIcon className="h-4 w-4 animate-spin" />
            ) : (
              <LayersIcon className="h-4 w-4" />
            )}
            {busy ? "Starting generator…" : "Generate PBR maps"}
          </button>
          <p className="text-center text-[11px] text-zinc-500 dark:text-zinc-400">
            Tuning and exports happen locally in your browser after generation.
          </p>
        </div>
      ) : (
        <>
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={(event) => {
              const next = event.relatedTarget as Node | null;
              if (!next || !event.currentTarget.contains(next)) {
                setDragging(false);
              }
            }}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              handleFiles(event.dataTransfer.files);
            }}
            className={`mt-3 rounded-xl border-2 border-dashed p-5 text-center transition sm:p-7 ${
              dragging
                ? "border-brand-500 bg-brand-500/5"
                : "border-zinc-300 hover:border-zinc-400 dark:border-zinc-700 dark:hover:border-zinc-600"
            }`}
          >
            <div className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-brand-500/10 text-brand-600 dark:text-brand-300">
              <UploadIcon className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-medium">
              Drop an image here, or paste with Ctrl+V
            </p>
            <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              JPG, PNG or WebP · up to 20 MB · min 256px short side
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => fileInputRef.current?.click()}
                disabled={busy}
              >
                <ImageIcon className="h-4 w-4" />
                Choose image
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => void pasteFromClipboard()}
                disabled={busy}
              >
                <ClipboardIcon className="h-4 w-4" />
                Paste
              </button>
              <button
                type="button"
                className="btn sm:hidden"
                onClick={() => cameraInputRef.current?.click()}
                disabled={busy}
              >
                <CameraIcon className="h-4 w-4" />
                Camera
              </button>
              <button
                type="button"
                className="btn hidden sm:inline-flex"
                onClick={() => cameraInputRef.current?.click()}
                disabled={busy}
                title="On mobile this opens the rear camera; on desktop it opens a file picker."
              >
                <CameraIcon className="h-4 w-4" />
                Camera
              </button>
            </div>
          </div>

          <div className="mt-4">
            <p className="field-label">Or try a sample</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {SAMPLE_IMAGES.map((sample) => (
                <button
                  key={sample.file}
                  type="button"
                  onClick={() => void loadSample(sample.file, sample.label)}
                  disabled={sampleLoading !== null || busy}
                  className="group flex items-center gap-2 rounded-xl border border-zinc-200 bg-white p-1.5 pr-3 text-left transition hover:border-brand-400 hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-brand-500"
                >
                  <img
                    src={sampleUrl(sample.file)}
                    alt=""
                    loading="lazy"
                    className="h-10 w-10 rounded-lg object-cover"
                  />
                  <span className="text-xs font-medium">{sample.label}</span>
                  {sampleLoading === sample.file ? (
                    <LoaderIcon className="h-3.5 w-3.5 animate-spin text-zinc-500" />
                  ) : null}
                </button>
              ))}
            </div>
          </div>
        </>
      )}

      <input
        ref={fileInputRef}
        type="file"
        accept={ACCEPT}
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          handleFiles(event.target.files);
          event.target.value = "";
        }}
      />
      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          handleFiles(event.target.files);
          event.target.value = "";
        }}
      />

      {cropOpen && selected ? (
        <CropDialog
          file={selected.file}
          onCancel={() => setCropOpen(false)}
          onApply={(file) => {
            setCropOpen(false);
            void acceptFile(file);
          }}
        />
      ) : null}
    </section>
  );
}
