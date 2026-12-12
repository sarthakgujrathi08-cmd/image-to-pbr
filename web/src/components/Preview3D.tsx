import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type MutableRefObject,
} from "react";
import * as THREE from "three";
import {
  MAP_NAMES,
  type AdjustedMaps,
  type LightSettings,
  type MapName,
  type MeshKind,
} from "../types";
import { LoaderIcon } from "./icons";

interface Preview3DProps {
  maps: AdjustedMaps;
  shape: MeshKind;
  onShapeChange: (shape: MeshKind) => void;
  light: LightSettings;
  heightScale: number;
  captureRef: MutableRefObject<(() => string | null) | null>;
}

const SHAPES: Array<{ value: MeshKind; label: string }> = [
  { value: "sphere", label: "Sphere" },
  { value: "plane", label: "Plane" },
  { value: "cube", label: "Cube" },
  { value: "cylinder", label: "Cylinder" },
];

function configureTexture(texture: THREE.Texture, map: MapName): void {
  texture.colorSpace =
    map === "basecolor" ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.anisotropy = 4;
  texture.needsUpdate = true;
}

function useMapTextures(maps: AdjustedMaps): {
  textures: Record<MapName, THREE.Texture> | null;
  error: boolean;
} {
  const [textures, setTextures] = useState<Record<
    MapName,
    THREE.Texture
  > | null>(null);
  const [error, setError] = useState(false);
  const currentRef = useRef<Record<MapName, THREE.Texture> | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(false);
    const loader = new THREE.TextureLoader();
    loader.setCrossOrigin("anonymous");

    Promise.all(
      MAP_NAMES.map(async (name) => {
        const texture = await loader.loadAsync(maps[name]);
        return [name, texture] as const;
      }),
    )
      .then((entries) => {
        if (cancelled) {
          entries.forEach(([, texture]) => texture.dispose());
          return;
        }
        const next = Object.fromEntries(entries) as Record<
          MapName,
          THREE.Texture
        >;
        for (const name of MAP_NAMES) configureTexture(next[name], name);
        if (currentRef.current) {
          for (const name of MAP_NAMES) currentRef.current[name].dispose();
        }
        currentRef.current = next;
        setTextures(next);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });

    return () => {
      cancelled = true;
    };
  }, [maps]);

  useEffect(() => {
    return () => {
      if (currentRef.current) {
        for (const name of MAP_NAMES) currentRef.current[name].dispose();
        currentRef.current = null;
      }
    };
  }, []);

  return { textures, error };
}

function createGeometry(shape: MeshKind): THREE.BufferGeometry {
  switch (shape) {
    case "sphere":
      return new THREE.SphereGeometry(1, 96, 64);
    case "plane":
      return new THREE.PlaneGeometry(2.2, 2.2, 160, 160);
    case "cube":
      return new THREE.BoxGeometry(1.7, 1.7, 1.7, 64, 64, 64);
    case "cylinder":
      return new THREE.CylinderGeometry(0.9, 0.9, 1.8, 96, 64);
  }
}

function Model({
  textures,
  shape,
  heightScale,
}: {
  textures: Record<MapName, THREE.Texture>;
  shape: MeshKind;
  heightScale: number;
}) {
  const geometry = useMemo(() => createGeometry(shape), [shape]);

  useEffect(() => {
    return () => geometry.dispose();
  }, [geometry]);

  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial
        map={textures.basecolor}
        normalMap={textures.normal}
        roughnessMap={textures.roughness}
        metalnessMap={textures.metallic}
        displacementMap={textures.height}
        displacementScale={heightScale}
        roughness={1}
        metalness={1}
      />
    </mesh>
  );
}

function Lights({ light }: { light: LightSettings }) {
  const position = useMemo<[number, number, number]>(() => {
    const azimuth = THREE.MathUtils.degToRad(light.azimuth);
    const elevation = THREE.MathUtils.degToRad(light.elevation);
    const radius = 5;
    return [
      Math.cos(elevation) * Math.sin(azimuth) * radius,
      Math.sin(elevation) * radius,
      Math.cos(elevation) * Math.cos(azimuth) * radius,
    ];
  }, [light.azimuth, light.elevation]);

  const ambient =
    light.environment === "studio"
      ? 0.55
      : light.environment === "sunset"
        ? 0.3
        : 0.05;
  const keyColor = light.environment === "sunset" ? "#ffb07a" : "#ffffff";
  const fill =
    light.environment === "none"
      ? 0
      : light.environment === "sunset"
        ? 0.35
        : 0.5;
  const hemisphere = light.environment === "none" ? 0 : 0.4;

  return (
    <>
      <ambientLight intensity={ambient} />
      <hemisphereLight
        color="#eef2ff"
        groundColor="#1e1b16"
        intensity={hemisphere}
      />
      <directionalLight
        position={position}
        intensity={light.intensity}
        color={keyColor}
      />
      <directionalLight
        position={[-position[0], position[1] * 0.5, -position[2]]}
        intensity={fill}
        color={light.environment === "sunset" ? "#7a8cff" : "#cfe0ff"}
      />
    </>
  );
}

export default function Preview3D({
  maps,
  shape,
  onShapeChange,
  light,
  heightScale,
  captureRef,
}: Preview3DProps) {
  const { textures, error } = useMapTextures(maps);

  useEffect(() => {
    return () => {
      captureRef.current = null;
    };
  }, [captureRef]);

  return (
    <section className="card overflow-hidden" aria-labelledby="preview-heading">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 px-3 py-2 dark:border-zinc-800">
        <h2
          id="preview-heading"
          className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400"
        >
          3D preview
        </h2>
        <div className="seg" role="group" aria-label="Preview mesh">
          {SHAPES.map((item) => (
            <button
              key={item.value}
              type="button"
              aria-pressed={shape === item.value}
              onClick={() => onShapeChange(item.value)}
              className={`seg-btn ${
                shape === item.value ? "seg-btn-active" : ""
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="preview-stage relative h-[320px] sm:h-[380px]">
        <Canvas
          dpr={[1, 2]}
          gl={{ antialias: true, preserveDrawingBuffer: true, alpha: false }}
          camera={{ position: [0, 0.7, 3.4], fov: 42 }}
          onCreated={({ gl }) => {
            captureRef.current = () =>
              gl.domElement.toDataURL("image/png");
          }}
        >
          <color attach="background" args={["#0f1115"]} />
          {textures ? (
            <Model
              textures={textures}
              shape={shape}
              heightScale={heightScale}
            />
          ) : null}
          <Lights light={light} />
          <OrbitControls
            enableDamping
            enablePan={false}
            minDistance={2}
            maxDistance={9}
            makeDefault
          />
        </Canvas>

        {!textures ? (
          <div className="pointer-events-none absolute inset-0 grid place-items-center bg-zinc-950/40">
            <div className="flex items-center gap-2 rounded-full border border-white/10 bg-zinc-900/80 px-3 py-1.5 text-xs text-zinc-300">
              {error ? (
                <span>Couldn't load the preview textures.</span>
              ) : (
                <>
                  <LoaderIcon className="h-3.5 w-3.5 animate-spin" />
                  Loading textures…
                </>
              )}
            </div>
          </div>
        ) : null}

        <p className="pointer-events-none absolute bottom-2 left-1/2 -translate-x-1/2 whitespace-nowrap text-[10px] text-zinc-400">
          Drag to orbit · scroll to zoom
        </p>
      </div>
    </section>
  );
}
