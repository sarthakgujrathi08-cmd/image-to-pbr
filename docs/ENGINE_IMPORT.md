# Engine Import Guide

How to load the five maps produced by Image-to-PBR into Blender, Unity, Unreal Engine and
three.js/glTF. The model outputs **OpenGL (+Y up)** normals by default; the CLI `--directx`
flag (or the UI toggle) inverts the green channel for engines that expect DirectX normals.

## 1. Files, color spaces and bit depths

| File | Channels | Bit depth | Color space | Notes |
| --- | --- | --- | --- | --- |
| `basecolor.png` | RGB | 8-bit | sRGB | Albedo, no lighting |
| `normal.png` | RGB | 8-bit | Linear (non-color) | OpenGL (+Y up) by default |
| `roughness.png` | Gray | 8-bit | Linear (non-color) | R = G = B |
| `metallic.png` | Gray | 8-bit | Linear (non-color) | R = G = B |
| `height.png` | Gray | 8-bit (16-bit planned v1.1) | Linear (non-color) | Midlevel 0.5 |
| `preview_relit.png` | RGB | 8-bit | sRGB | Preview only, not a material input |

Rules that apply everywhere:

- **Base color is the only sRGB texture.** Every other map is data and must be imported as
  non-color/linear. Importing a normal or roughness map as sRGB is the most common mistake.
- Keep maps at their native resolution; do not let an engine generate mipmaps for normal maps
  without the correct normal-map import type.
- The tool exports separate maps in v1. ORM packing is a v1.1 feature (PRD section 9.1); the
  recipes below show how to pack manually if an engine wants it.

## 2. OpenGL vs DirectX normals

A tangent-space normal map stores a unit vector in RGB. Each component is remapped from
[-1, 1] to [0, 1]. The **green channel** encodes the Y (up/down) direction in tangent space:

| Convention | Green channel | Used by |
| --- | --- | --- |
| OpenGL ("Y+", green up) | +Y points up | Blender, Unity, three.js, glTF |
| DirectX ("Y-", green down) | +Y points down | Unreal Engine, some DirectX tools |

If the convention is wrong the map still looks like a normal map, but lighting is inverted
vertically: bumps read as dents. Fix it by inverting the green channel (`g' = 1 - g`) once,
either at export (`--directx`) or in the importing engine. Do not invert red or blue for this
reason; a red flip is only for mirrored UVs.

The model predicts OpenGL normals internally. Export DirectX only for engines that need it.

## 3. Blender (Principled BSDF)

1. Add a material and open the Shader Editor. Keep the default Principled BSDF.
2. **Base color:** add an Image Texture node with `basecolor.png`, Color Space **sRGB**.
   Connect Color -> Principled **Base Color**.
3. **Normal:** add an Image Texture node with `normal.png`, Color Space **Non-Color**.
   Add a **Normal Map** node and connect Texture Color -> Normal Map Color, then
   Normal Map Normal -> Principled **Normal**. Blender's Normal Map node assumes OpenGL;
   for a DirectX map, invert green first (Separate Color -> Invert G -> Combine Color) or
   re-export with `--directx` disabled.
4. **Roughness:** Image Texture (`roughness.png`, Non-Color) -> Principled **Roughness**.
5. **Metallic:** Image Texture (`metallic.png`, Non-Color) -> Principled **Metallic**.
6. **Height:** Image Texture (`height.png`, Non-Color) -> **Displacement** node Height,
   set **Midlevel** to `0.5` and adjust **Scale** for strength. Connect Displacement ->
   Material Output **Displacement**. Enable material settings -> Surface -> Displacement
   (Displacement and Bump, or Displacement Only in Cycles). EEVEE treats it as a bump-like
   effect; true displacement needs Cycles.
7. Set the material's viewport color to the base color average for a better solid preview.

## 4. Unity (URP Lit / HDRP Lit)

### URP Lit

1. **Base Map:** `basecolor.png`, sRGB enabled.
2. **Normal Map:** import `normal.png` with Texture Type **Normal Map** (sRGB off). Unity
   expects OpenGL-style normals. If you have a DirectX map, use the importer's
   **Flip Green Channel** option (recent Unity versions) or invert green in an image editor.
3. **Metallic/Smoothness:** Unity uses **smoothness = 1 - roughness**. Pack a texture with
   Metallic in **R** and Smoothness in **A**, assign it to Metallic Map, and set the
   Smoothness slider to 1. (A grayscale metallic map alone works if you leave smoothness as
   a slider.)
4. **Height:** URP Lit has no height input. Use a Shader Graph with parallax occlusion
   mapping, or feed the height into the normal (bump). Do not expect a built-in slot.

### HDRP Lit

1. **Base Color:** `basecolor.png`, sRGB.
2. **Normal Map:** `normal.png` as a normal map (OpenGL).
3. **Mask Map:** HDRP packs **R = Metallic, G = Ambient Occlusion, B = Detail Mask,
   A = Smoothness**. v1 has no AO map, so put white (1.0) in G. Put `1 - roughness` in A.
4. **Height Map:** assign `height.png`, enable Height Map, and tune the amplitude.
5. Alternatively use separate metallic/roughness sliders for a quick look.

## 5. Unreal Engine

1. **Base Color:** `basecolor.png` imported with sRGB enabled. Compression: Default (DXT).
2. **Normal:** Unreal expects **DirectX** normals. Export with `--directx`, or invert the
   green channel of `normal.png`. Import as Texture Type **Normalmap** (sRGB off,
   Compression TC_Normalmap).
3. **ORM:** Unreal's standard packing is **R = Ambient Occlusion, G = Roughness,
   B = Metallic**. v1 has no AO, so set R to white (1.0), copy roughness into G and metallic
   into B. Import with sRGB off. In the material, a Texture Sample's R goes to AO, G to
   Roughness, B to Metallic.
4. **Height:** there is no standard height slot. Use it for Nanite displacement (UE5),
   World Position Offset, Bump Offset/parallax, or ignore it and rely on the normal map.
5. For simple materials you can skip ORM and wire separate grayscale maps into the
   Roughness and Metallic inputs (a grayscale sample reads correctly).

## 6. three.js / glTF

glTF's metallic-roughness model expects:

| Slot | Texture | Channel use |
| --- | --- | --- |
| `map` | base color | RGB, sRGB |
| `normalMap` | normal | RGB, OpenGL (+Y up), linear |
| `roughnessMap` / `metalnessMap` | ORM or separate gray | three.js reads roughness from **G**, metalness from **B** |
| `aoMap` | occlusion | **R** (v1 has no AO) |
| `displacementMap` | height | three.js reads the **R** channel; not part of glTF |

Example with `MeshStandardMaterial`:

```js
const loader = new THREE.TextureLoader();
const base = loader.load("basecolor.png");
base.colorSpace = THREE.SRGBColorSpace;

const normal = loader.load("normal.png");          // OpenGL, no color space
const roughness = loader.load("roughness.png");    // grayscale: G channel = value
const metallic = loader.load("metallic.png");      // grayscale: B channel = value

const material = new THREE.MeshStandardMaterial({
  map: base,
  normalMap: normal,
  roughnessMap: roughness,
  metalnessMap: metallic,
  roughness: 1.0,
  metalness: 1.0,
});
```

For glTF, pack roughness into G and metallic into B of one texture (R can hold AO or 1.0).
glTF has no displacement/height texture; use `height.png` only for three.js
`displacementMap` with `displacementScale` and `displacementBias = -0.5 * scale` (midlevel
0.5), or bake it into the normal. Keep all non-color textures at `THREE.NoColorSpace`.

## 7. Quick checklist

- Base color sRGB; everything else linear/non-color.
- Normal green channel matches the engine (OpenGL for Blender/Unity/three.js,
  DirectX for Unreal).
- Unity smoothness = 1 - roughness; Unreal/glTF ORM = R AO, G roughness, B metallic.
- Height midlevel 0.5 when used as displacement.
- No engine needs the file names changed; keep them for reproducibility.
