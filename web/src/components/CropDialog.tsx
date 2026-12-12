import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import Modal from "./Modal";
import { LoaderIcon } from "./icons";

interface CropDialogProps {
  file: File;
  onCancel: () => void;
  onApply: (file: File) => void;
}

interface Selection {
  x: number;
  y: number;
  w: number;
  h: number;
}

const MIN_SIDE = 256;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export default function CropDialog({
  file,
  onCancel,
  onApply,
}: CropDialogProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dragRef = useRef<{ startX: number; startY: number } | null>(null);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [applying, setApplying] = useState(false);

  useEffect(() => {
    const url = URL.createObjectURL(file);
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (cancelled) return;
      setImage(img);
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const size = Math.round(side * 0.8);
      setSelection({
        x: Math.round((img.naturalWidth - size) / 2),
        y: Math.round((img.naturalHeight - size) / 2),
        w: size,
        h: size,
      });
    };
    img.onerror = () => {
      if (!cancelled) setError("Couldn't decode this image.");
    };
    img.src = url;
    return () => {
      cancelled = true;
      URL.revokeObjectURL(url);
    };
  }, [file]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !image) return;
    if (canvas.width !== image.naturalWidth) {
      canvas.width = image.naturalWidth;
    }
    if (canvas.height !== image.naturalHeight) {
      canvas.height = image.naturalHeight;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const { width, height } = canvas;
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(image, 0, 0);
    if (!selection) return;

    const displayScale = width / (canvas.clientWidth || width);
    ctx.fillStyle = "rgba(9, 10, 12, 0.62)";
    ctx.beginPath();
    ctx.rect(0, 0, width, height);
    ctx.rect(selection.x, selection.y, selection.w, selection.h);
    ctx.fill("evenodd");

    ctx.strokeStyle = "rgba(255,255,255,0.92)";
    ctx.lineWidth = Math.max(1, 2 * displayScale);
    ctx.strokeRect(selection.x, selection.y, selection.w, selection.h);

    ctx.strokeStyle = "rgba(255,255,255,0.28)";
    ctx.lineWidth = Math.max(1, displayScale);
    ctx.beginPath();
    for (let i = 1; i <= 2; i += 1) {
      const x = selection.x + (selection.w * i) / 3;
      const y = selection.y + (selection.h * i) / 3;
      ctx.moveTo(x, selection.y);
      ctx.lineTo(x, selection.y + selection.h);
      ctx.moveTo(selection.x, y);
      ctx.lineTo(selection.x + selection.w, y);
    }
    ctx.stroke();
  }, [image, selection]);

  function pointerPosition(event: PointerEvent<HTMLCanvasElement>) {
    const canvas = event.currentTarget;
    const rect = canvas.getBoundingClientRect();
    return {
      x: clamp(
        ((event.clientX - rect.left) / rect.width) * canvas.width,
        0,
        canvas.width,
      ),
      y: clamp(
        ((event.clientY - rect.top) / rect.height) * canvas.height,
        0,
        canvas.height,
      ),
    };
  }

  function onPointerDown(event: PointerEvent<HTMLCanvasElement>) {
    if (!image) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const point = pointerPosition(event);
    dragRef.current = { startX: point.x, startY: point.y };
    setSelection({ x: point.x, y: point.y, w: 0, h: 0 });
  }

  function onPointerMove(event: PointerEvent<HTMLCanvasElement>) {
    const drag = dragRef.current;
    if (!drag) return;
    const point = pointerPosition(event);
    setSelection({
      x: Math.min(point.x, drag.startX),
      y: Math.min(point.y, drag.startY),
      w: Math.abs(point.x - drag.startX),
      h: Math.abs(point.y - drag.startY),
    });
  }

  function onPointerUp(event: PointerEvent<HTMLCanvasElement>) {
    dragRef.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    setSelection((current) =>
      current && current.w >= 8 && current.h >= 8 ? current : null,
    );
  }

  function onKeyDown(event: KeyboardEvent<HTMLCanvasElement>) {
    if (!image || !selection) return;
    const step = Math.max(
      2,
      event.shiftKey
        ? Math.round(Math.min(image.naturalWidth, image.naturalHeight) / 20)
        : Math.round(Math.min(image.naturalWidth, image.naturalHeight) / 100),
    );
    let dx = 0;
    let dy = 0;
    if (event.key === "ArrowLeft") dx = -step;
    else if (event.key === "ArrowRight") dx = step;
    else if (event.key === "ArrowUp") dy = -step;
    else if (event.key === "ArrowDown") dy = step;
    else return;
    event.preventDefault();

    if (event.altKey) {
      setSelection({
        ...selection,
        w: clamp(selection.w + dx, 8, image.naturalWidth - selection.x),
        h: clamp(selection.h + dy, 8, image.naturalHeight - selection.y),
      });
    } else {
      setSelection({
        ...selection,
        x: clamp(selection.x + dx, 0, image.naturalWidth - selection.w),
        y: clamp(selection.y + dy, 0, image.naturalHeight - selection.h),
      });
    }
  }

  function preset(kind: "square" | "full") {
    if (!image) return;
    const { naturalWidth: width, naturalHeight: height } = image;
    if (kind === "full") {
      setSelection({ x: 0, y: 0, w: width, h: height });
      return;
    }
    const side = Math.min(width, height);
    setSelection({
      x: Math.round((width - side) / 2),
      y: Math.round((height - side) / 2),
      w: side,
      h: side,
    });
  }

  async function apply() {
    if (!image || !selection) return;
    if (Math.min(selection.w, selection.h) < MIN_SIDE) {
      setError(`Selection must be at least ${MIN_SIDE}px on the short side.`);
      return;
    }
    setApplying(true);
    setError(null);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(selection.w);
      canvas.height = Math.round(selection.h);
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas 2D is not available");
      ctx.drawImage(
        image,
        Math.round(selection.x),
        Math.round(selection.y),
        canvas.width,
        canvas.height,
        0,
        0,
        canvas.width,
        canvas.height,
      );
      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((result) => {
          if (result) resolve(result);
          else reject(new Error("Could not encode the crop"));
        }, "image/png");
      });
      const cropped = new File(
        [blob],
        `${file.name.replace(/\.[^.]+$/, "")}-cropped.png`,
        { type: "image/png" },
      );
      onApply(cropped);
    } catch {
      setError("Couldn't crop the image. Try again.");
    } finally {
      setApplying(false);
    }
  }

  const tooSmall = selection
    ? Math.min(selection.w, selection.h) < MIN_SIDE
    : true;

  return (
    <Modal
      title="Crop source image"
      onClose={onCancel}
      wide
      footer={
        <>
          <button type="button" className="btn" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void apply()}
            disabled={!selection || tooSmall || applying}
          >
            {applying ? (
              <LoaderIcon className="h-4 w-4 animate-spin" />
            ) : null}
            Use crop
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Crop presets">
            <button
              type="button"
              className="btn h-7 px-2 text-xs"
              onClick={() => preset("square")}
            >
              Square
            </button>
            <button
              type="button"
              className="btn h-7 px-2 text-xs"
              onClick={() => preset("full")}
            >
              Full image
            </button>
          </div>
          <p className="text-xs tabular-nums text-zinc-600 dark:text-zinc-400">
            {selection
              ? `${Math.round(selection.w)} × ${Math.round(selection.h)} px`
              : "Drag on the image to select"}
          </p>
        </div>

        {error ? (
          <p
            role="alert"
            className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200"
          >
            {error}
          </p>
        ) : null}

        {image ? (
          <canvas
            ref={canvasRef}
            className="mx-auto block max-h-[52vh] w-auto max-w-full cursor-crosshair touch-none rounded-lg bg-zinc-950"
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
            onKeyDown={onKeyDown}
            tabIndex={0}
            role="img"
            aria-label="Crop selection. Drag to select an area. With the canvas focused, arrow keys move the selection and Alt plus arrow keys resize it."
          />
        ) : (
          <div className="skeleton h-64 rounded-lg" aria-hidden="true" />
        )}

        <p className="text-[11px] leading-relaxed text-zinc-500 dark:text-zinc-400">
          Drag a rectangle over the image. Keyboard: arrow keys move the
          selection, Alt + arrows resize, Shift moves faster. Minimum 256px on
          the short side.
        </p>
      </div>
    </Modal>
  );
}
