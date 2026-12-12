import type {
  Adjustments,
  EnvironmentPreset,
  LightSettings,
} from "../types";
import { RotateCcwIcon } from "./icons";

interface ControlsPanelProps {
  adjustments: Adjustments;
  onAdjustmentsChange: (patch: Partial<Adjustments>) => void;
  onResetAdjustments: () => void;
  light: LightSettings;
  onLightChange: (patch: Partial<LightSettings>) => void;
}

interface SliderProps {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
  format?: (value: number) => string;
}

function Slider({
  id,
  label,
  value,
  min,
  max,
  step,
  onChange,
  format,
}: SliderProps) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="field-label">
          {label}
        </label>
        <output
          htmlFor={id}
          className="text-[11px] tabular-nums text-zinc-500 dark:text-zinc-400"
        >
          {format ? format(value) : value.toFixed(2)}
        </output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className="range mt-1.5"
      />
    </div>
  );
}

interface SegmentedProps {
  label: string;
  value: string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
}

function Segmented({ label, value, options, onChange }: SegmentedProps) {
  return (
    <div
      className="seg mt-1.5 flex w-full"
      role="group"
      aria-label={label}
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`seg-btn flex-1 ${
            option.value === value ? "seg-btn-active" : ""
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

interface SwitchProps {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

function Switch({ label, hint, checked, onChange }: SwitchProps) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-3">
      <span>
        <span className="field-label block">{label}</span>
        {hint ? (
          <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
            {hint}
          </span>
        ) : null}
      </span>
      <span className="relative inline-flex shrink-0">
        <input
          type="checkbox"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          className="peer sr-only"
        />
        <span className="h-5 w-9 rounded-full bg-zinc-300 transition peer-checked:bg-brand-500 peer-focus-visible:ring-2 peer-focus-visible:ring-brand-500 peer-focus-visible:ring-offset-2 dark:bg-zinc-700 dark:peer-focus-visible:ring-offset-zinc-900" />
        <span className="pointer-events-none absolute left-0.5 top-0.5 h-4 w-4 rounded-full bg-white shadow transition peer-checked:translate-x-4" />
      </span>
    </label>
  );
}

export default function ControlsPanel({
  adjustments,
  onAdjustmentsChange,
  onResetAdjustments,
  light,
  onLightChange,
}: ControlsPanelProps) {
  return (
    <>
      <section className="card p-4" aria-labelledby="adjustments-heading">
        <div className="flex items-center justify-between gap-2">
          <h2 id="adjustments-heading" className="text-sm font-semibold">
            Map adjustments
          </h2>
          <button
            type="button"
            className="btn h-7 gap-1 px-2 text-xs"
            onClick={onResetAdjustments}
            title="Reset map adjustments"
          >
            <RotateCcwIcon className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>

        <div className="mt-3 space-y-3.5">
          <Slider
            id="normal-strength"
            label="Normal strength"
            value={adjustments.normalStrength}
            min={0}
            max={2}
            step={0.05}
            onChange={(value) => onAdjustmentsChange({ normalStrength: value })}
          />
          <Slider
            id="height-contrast"
            label="Height contrast"
            value={adjustments.heightContrast}
            min={0}
            max={3}
            step={0.05}
            onChange={(value) => onAdjustmentsChange({ heightContrast: value })}
          />
          <Slider
            id="height-scale"
            label="Height scale (preview)"
            value={adjustments.heightScale}
            min={0}
            max={0.5}
            step={0.01}
            onChange={(value) => onAdjustmentsChange({ heightScale: value })}
          />
          <Slider
            id="roughness-bias"
            label="Roughness bias"
            value={adjustments.roughnessBias}
            min={-0.5}
            max={0.5}
            step={0.01}
            onChange={(value) => onAdjustmentsChange({ roughnessBias: value })}
          />
          <Slider
            id="roughness-contrast"
            label="Roughness contrast"
            value={adjustments.roughnessContrast}
            min={0}
            max={2}
            step={0.05}
            onChange={(value) =>
              onAdjustmentsChange({ roughnessContrast: value })
            }
          />
        </div>

        <div className="mt-4 space-y-3 border-t border-zinc-200 pt-3 dark:border-zinc-800">
          <Switch
            label="Clamp metallic"
            hint="Keeps organic surfaces from turning metallic"
            checked={adjustments.metallicClamp}
            onChange={(value) =>
              onAdjustmentsChange({ metallicClamp: value })
            }
          />
          <div>
            <span className="field-label" id="normal-convention-label">
              Normal convention
            </span>
            <Segmented
              label="Normal map convention"
              value={adjustments.directX ? "directx" : "opengl"}
              options={[
                { value: "opengl", label: "OpenGL (Y+)" },
                { value: "directx", label: "DirectX (Y−)" },
              ]}
              onChange={(value) =>
                onAdjustmentsChange({ directX: value === "directx" })
              }
            />
          </div>
        </div>
      </section>

      <section className="card p-4" aria-labelledby="lighting-heading">
        <h2 id="lighting-heading" className="text-sm font-semibold">
          Lighting
        </h2>
        <div className="mt-3 space-y-3.5">
          <Slider
            id="light-azimuth"
            label="Azimuth"
            value={light.azimuth}
            min={0}
            max={360}
            step={1}
            onChange={(value) => onLightChange({ azimuth: value })}
            format={(value) => `${Math.round(value)}°`}
          />
          <Slider
            id="light-elevation"
            label="Elevation"
            value={light.elevation}
            min={0}
            max={90}
            step={1}
            onChange={(value) => onLightChange({ elevation: value })}
            format={(value) => `${Math.round(value)}°`}
          />
          <Slider
            id="light-intensity"
            label="Intensity"
            value={light.intensity}
            min={0}
            max={5}
            step={0.1}
            onChange={(value) => onLightChange({ intensity: value })}
            format={(value) => value.toFixed(1)}
          />
          <div>
            <span className="field-label" id="environment-label">
              Environment
            </span>
            <Segmented
              label="Lighting environment"
              value={light.environment}
              options={[
                { value: "studio", label: "Studio" },
                { value: "sunset", label: "Sunset" },
                { value: "none", label: "None" },
              ]}
              onChange={(value) =>
                onLightChange({ environment: value as EnvironmentPreset })
              }
            />
          </div>
        </div>
      </section>
    </>
  );
}
