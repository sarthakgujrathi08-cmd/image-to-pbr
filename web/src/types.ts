export type JobStatus = "queued" | "processing" | "done" | "error";

export const MAP_NAMES = [
  "basecolor",
  "normal",
  "roughness",
  "metallic",
  "height",
] as const;

export type MapName = (typeof MAP_NAMES)[number];

export interface MaterialJob {
  id: string;
  status: JobStatus;
  model_version: string;
  maps?: Partial<Record<MapName, string>>;
  preview?: string;
  error?: string;
}

/** Client-side post-processing applied to the generated maps. */
export interface Adjustments {
  normalStrength: number;
  heightContrast: number;
  heightScale: number;
  roughnessBias: number;
  roughnessContrast: number;
  metallicClamp: boolean;
  directX: boolean;
}

export const DEFAULT_ADJUSTMENTS: Adjustments = {
  normalStrength: 1,
  heightContrast: 1,
  heightScale: 0.12,
  roughnessBias: 0,
  roughnessContrast: 1,
  metallicClamp: true,
  directX: false,
};

export type MeshKind = "sphere" | "plane" | "cube" | "cylinder";

export type EnvironmentPreset = "studio" | "sunset" | "none";

export interface LightSettings {
  azimuth: number;
  elevation: number;
  intensity: number;
  environment: EnvironmentPreset;
}

export const DEFAULT_LIGHT: LightSettings = {
  azimuth: 135,
  elevation: 40,
  intensity: 2.5,
  environment: "studio",
};

export type AdjustedMaps = Record<MapName, string>;

export interface HistoryEntry {
  id: string;
  createdAt: number;
  thumb: string;
  modelVersion?: string;
}
