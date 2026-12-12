/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Image-to-PBR backend, e.g. https://api.example.com */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
