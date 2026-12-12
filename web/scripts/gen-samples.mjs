// Generates three small, fully procedural sample photos for the uploader.
// No external assets and no copyrighted material - just deterministic noise.
// Run with: npm run samples
import { deflateSync } from "node:zlib";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const WIDTH = 512;
const HEIGHT = 512;

/* ------------------------------- PNG encoder ------------------------------ */

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(buffer) {
  let crc = 0xffffffff;
  for (let i = 0; i < buffer.length; i += 1) {
    crc = CRC_TABLE[(crc ^ buffer[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type, data) {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length, 0);
  const typeBuffer = Buffer.from(type, "ascii");
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([typeBuffer, data])), 0);
  return Buffer.concat([length, typeBuffer, data, crc]);
}

function encodePng(rgba, width, height) {
  const stride = width * 4;
  const raw = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y += 1) {
    raw[y * (stride + 1)] = 0; // filter: none
    Buffer.from(rgba.buffer, rgba.byteOffset + y * stride, stride).copy(
      raw,
      y * (stride + 1) + 1,
    );
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 6; // RGBA
  ihdr[10] = 0;
  ihdr[11] = 0;
  ihdr[12] = 0;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", ihdr),
    chunk("IDAT", deflateSync(raw, { level: 9 })),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

/* ------------------------------ Noise helpers ----------------------------- */

function hash2(x, y, seed) {
  let h =
    Math.imul(x, 374761393) +
    Math.imul(y, 668265263) +
    Math.imul(seed, 1442695041);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
}

function smoothNoise(x, y, seed) {
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const fx = x - x0;
  const fy = y - y0;
  const u = fx * fx * (3 - 2 * fx);
  const v = fy * fy * (3 - 2 * fy);
  const a = hash2(x0, y0, seed);
  const b = hash2(x0 + 1, y0, seed);
  const c = hash2(x0, y0 + 1, seed);
  const d = hash2(x0 + 1, y0 + 1, seed);
  return a * (1 - u) * (1 - v) + b * u * (1 - v) + c * (1 - u) * v + d * u * v;
}

function fbm(x, y, seed, octaves = 5) {
  let sum = 0;
  let amplitude = 0.5;
  let frequency = 1;
  for (let i = 0; i < octaves; i += 1) {
    sum += amplitude * smoothNoise(x * frequency, y * frequency, seed + i * 17);
    frequency *= 2;
    amplitude *= 0.5;
  }
  return sum;
}

const clamp = (value, min = 0, max = 1) =>
  Math.min(max, Math.max(min, value));

/* -------------------------------- Materials ------------------------------- */

function brick(u, v) {
  const x = u * WIDTH;
  const y = v * HEIGHT;
  const brickW = 128;
  const brickH = 64;
  const mortar = 7;
  const row = Math.floor(y / brickH);
  const offset = row % 2 === 0 ? 0 : brickW / 2;
  const bx = (((x + offset) % brickW) + brickW) % brickW;
  const by = y % brickH;
  const inMortar = bx < mortar || by < mortar;
  const noise = fbm(x * 0.02, y * 0.02, 11, 5);
  const grain = fbm(x * 0.14, y * 0.14, 23, 3);

  if (inMortar) {
    const m = 148 + noise * 34 + grain * 6;
    return [m, m - 5, m - 11];
  }

  const column = Math.floor((x + offset) / brickW);
  const tint = hash2(column, row, 5);
  const variation = 0.74 + noise * 0.34 + grain * 0.16;
  return [
    (136 + tint * 44) * variation,
    (62 + tint * 24) * variation,
    (48 + tint * 20) * variation,
  ];
}

function metal(u, v) {
  const x = u * WIDTH;
  const y = v * HEIGHT;
  const streak = fbm(x * 0.004, y * 0.3, 31, 4);
  const fine = fbm(x * 0.02, y * 1.7, 47, 3);
  const scratchWave = Math.abs(
    Math.sin(x * 0.011 + fbm(x * 0.01, y * 0.02, 9) * 12),
  );
  const scratch = scratchWave > 0.988 ? -34 : 0;
  const base = 142 + streak * 58 + fine * 18 + scratch;
  return [base, base, base + 3];
}

function stone(u, v) {
  const x = u * WIDTH;
  const y = v * HEIGHT;
  const n = fbm(x * 0.008, y * 0.008, 71, 6);
  const grain = fbm(x * 0.09, y * 0.09, 83, 3);
  const vein = Math.pow(
    Math.abs(Math.sin((x * 0.012 + n * 8) * 3.2)),
    14,
  );
  const warm = 0.45 + n * 0.55;
  const base = [
    112 + warm * 54 + grain * 10,
    108 + warm * 50 + grain * 9,
    102 + warm * 46 + grain * 8,
  ];
  return base.map((channel, index) => channel - vein * 32 + (index === 0 ? 5 : 0));
}

/* --------------------------------- Render --------------------------------- */

function render(shader) {
  const rgba = new Uint8Array(WIDTH * HEIGHT * 4);
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) {
      const u = x / WIDTH;
      const v = y / HEIGHT;
      const [r, g, b] = shader(u, v);

      // Photo-like falloff so the samples don't look perfectly flat.
      const vignette =
        1 - 0.3 * (((u - 0.5) ** 2 + (v - 0.5) ** 2) * 2);
      const light = 0.88 + 0.2 * (1 - v);
      const index = (y * WIDTH + x) * 4;
      rgba[index] = clamp(r * vignette * light, 0, 255);
      rgba[index + 1] = clamp(g * vignette * light, 0, 255);
      rgba[index + 2] = clamp(b * vignette * light, 0, 255);
      rgba[index + 3] = 255;
    }
  }
  return encodePng(rgba, WIDTH, HEIGHT);
}

const here = dirname(fileURLToPath(import.meta.url));
const outDir = join(here, "..", "public", "samples");
mkdirSync(outDir, { recursive: true });

const samples = [
  ["brick.png", brick],
  ["metal.png", metal],
  ["stone.png", stone],
];

for (const [name, shader] of samples) {
  const png = render(shader);
  writeFileSync(join(outDir, name), png);
  console.log(
    `wrote public/samples/${name} (${(png.length / 1024).toFixed(1)} kB)`,
  );
}
