import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";

/** Landing 3D: metres, +Y up, plan x → world X, plan y → world Z (front of a model is +Z). */

export const GOLD = new THREE.Color("#d4af7c");
export const LOW_POWER =
  typeof window !== "undefined" &&
  (window.matchMedia("(max-width: 760px), (pointer: coarse)").matches ||
    (navigator.hardwareConcurrency ?? 8) <= 4);

export interface ModelInfo {
  file: string;
  width_mm: number;
  depth_mm: number;
  height_mm: number;
  outline_mm?: [number, number][][];
  top?: string;
  material_variants?: { id: string; name: string; color: string; roughness: number }[];
}
export type Manifest = Record<string, ModelInfo>;

let manifestPromise: Promise<Manifest> | undefined;
export function loadManifest() {
  manifestPromise ??= fetch("/models/manifest.json").then((r) => {
    if (!r.ok) throw Error("manifest");
    return r.json() as Promise<Manifest>;
  });
  return manifestPromise;
}

/** Manifest paths may be absolute ("/models/x.glb") or relative to /models/. */
export const modelUrl = (path: string) => (path.startsWith("/") ? path : `/models/${path}`);

// decode meshopt buffers off the main thread
if (typeof window !== "undefined" && "Worker" in window) MeshoptDecoder.useWorkers?.(2);
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
const models = new Map<string, Promise<THREE.Group>>();
export function loadModel(id: string): Promise<THREE.Group> {
  if (!models.has(id))
    models.set(
      id,
      loadManifest().then(async (m) => {
        const info = m[id];
        if (!info) throw Error(`Unknown model ${id}`);
        const gltf = await loader.loadAsync(modelUrl(info.file));
        return gltf.scene;
      }),
    );
  return models.get(id)!;
}

const textures = new Map<string, THREE.Texture>();
const pending = new Set<Promise<unknown>>();
/** Resolves once every texture requested so far has loaded (or failed). */
export function texturesSettled() {
  return Promise.allSettled([...pending]);
}
export function texture(url: string, color = false, repeat?: number) {
  const key = `${url}:${repeat}`;
  if (!textures.has(key)) {
    let done: () => void = () => {};
    const p = new Promise<void>((r) => (done = r));
    pending.add(p);
    const settle = () => {
      done();
      pending.delete(p);
    };
    const t = new THREE.TextureLoader().load(url, settle, undefined, settle);
    if (color) t.colorSpace = THREE.SRGBColorSpace;
    if (repeat) {
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.repeat.set(1 / repeat, 1 / repeat);
    }
    t.anisotropy = 4;
    textures.set(key, t);
  }
  return textures.get(key)!;
}

/* ------------------------------------------------------------------ reveal */

/**
 * The "blueprint comes alive" boundary: an arc expanding from `origin`.
 * Fragments farther than `radius` are discarded, a gold band glows at the edge,
 * walls rise behind it.
 */
export interface Reveal {
  radius: { value: number };
  origin: { value: THREE.Vector2 };
  band: { value: number };
  rise: { value: number };
  gold: { value: THREE.Color };
}
export function createReveal(): Reveal {
  return {
    radius: { value: -1 },
    origin: { value: new THREE.Vector2() },
    band: { value: 0.28 },
    rise: { value: 1.1 },
    gold: { value: GOLD.clone().multiplyScalar(2.2) },
  };
}

export function revealMaterial<T extends THREE.Material>(
  material: T,
  reveal: Reveal,
  { rise = false, glow = true } = {},
): T {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, {
      uRadius: reveal.radius,
      uOrigin: reveal.origin,
      uBand: reveal.band,
      uRise: reveal.rise,
      uGold: reveal.gold,
    });
    const head =
      "uniform float uRadius; uniform vec2 uOrigin; uniform float uBand; uniform float uRise; uniform vec3 uGold; varying vec3 vRW;\n";
    shader.vertexShader = head + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace(
      "#include <begin_vertex>",
      `#include <begin_vertex>
      vec4 rwp = modelMatrix * vec4(transformed, 1.0);
      ${
        rise
          ? `float rd = distance(rwp.xz, uOrigin);
      transformed.y *= max(smoothstep(uRadius, uRadius - uRise, rd), 0.002);
      rwp = modelMatrix * vec4(transformed, 1.0);`
          : ""
      }
      vRW = rwp.xyz;`,
    );
    shader.fragmentShader = head + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "void main() {",
        `void main() {
        float rDist = distance(vRW.xz, uOrigin);
        if (rDist > uRadius) discard;`,
      )
      .replace(
        "#include <emissivemap_fragment>",
        `#include <emissivemap_fragment>
        ${glow ? "totalEmissiveRadiance += uGold * pow(1.0 - smoothstep(0.0, uBand, uRadius - rDist), 2.0);" : ""}`,
      );
  };
  material.customProgramCacheKey = () => `reveal:${rise}:${glow}`;
  return material;
}

/* ------------------------------------------------------------------- lines */

export interface DrawLine {
  object: LineSegments2;
  material: LineMaterial;
  length: number;
  /** 0..1 of the timeline when this line starts and ends drawing. */
  from: number;
  to: number;
  /** fade the line out once the reveal arc passes it */
  fade: boolean;
}

/** Gold blueprint line segments; `points` are pairs [a,b,a,b...] in world space. */
export function goldLines(
  points: THREE.Vector3[],
  { width = 1.4, opacity = 0.95, color = GOLD, reveal }: {
    width?: number;
    opacity?: number;
    color?: THREE.Color;
    reveal?: Reveal;
  } = {},
) {
  const flat: number[] = [];
  for (const p of points) flat.push(p.x, p.y, p.z);
  const geometry = new LineSegmentsGeometry().setPositions(flat);
  const material = new LineMaterial({
    color: color.getHex(),
    linewidth: width,
    transparent: true,
    opacity,
    dashed: true,
    dashSize: 0,
    gapSize: 1e5,
    depthWrite: false,
  });
  if (reveal) {
    // Lines dim to a faint trace inside the revealed (3D) area.
    material.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, {
        uRadius: reveal.radius,
        uOrigin: reveal.origin,
      });
      shader.vertexShader =
        "varying vec3 vRW;\n" +
        shader.vertexShader.replace(
          "#include <fog_vertex>",
          "#include <fog_vertex>\n vRW = (modelMatrix * vec4((position.y < 0.5) ? instanceStart : instanceEnd, 1.0)).xyz;",
        );
      shader.fragmentShader =
        "uniform float uRadius; uniform vec2 uOrigin; varying vec3 vRW;\n" +
        shader.fragmentShader.replace(
          "gl_FragColor = vec4( diffuseColor.rgb, alpha );",
          "float inside = smoothstep(uRadius + 0.05, uRadius - 0.25, distance(vRW.xz, uOrigin));\n gl_FragColor = vec4( diffuseColor.rgb, alpha * (1.0 - 0.88 * inside) );",
        );
    };
    material.customProgramCacheKey = () => "gold-reveal";
  }
  const object = new LineSegments2(geometry, material);
  object.computeLineDistances();
  object.renderOrder = 2;
  let length = 0;
  for (let i = 0; i < points.length; i += 2)
    length += points[i].distanceTo(points[i + 1]);
  return { object, material, length };
}

export function polylinePairs(points: THREE.Vector3[], closed = false) {
  const pairs: THREE.Vector3[] = [];
  for (let i = 0; i < points.length - 1; i++) pairs.push(points[i], points[i + 1]);
  if (closed && points.length > 2) pairs.push(points[points.length - 1], points[0]);
  return pairs;
}

export function arcPoints(
  cx: number,
  cz: number,
  r: number,
  a0: number,
  a1: number,
  y = 0.004,
  steps = 18,
) {
  const out: THREE.Vector3[] = [];
  for (let i = 0; i <= steps; i++) {
    const a = a0 + ((a1 - a0) * i) / steps;
    out.push(new THREE.Vector3(cx + Math.cos(a) * r, y, cz + Math.sin(a) * r));
  }
  return out;
}

/* ------------------------------------------------------------------- stage */

export interface StageOptions {
  canvas: HTMLCanvasElement;
  shadows?: boolean;
  fov?: number;
  exposure?: number;
}

/** A renderer + scene + camera that only renders while visible and something changed. */
export class Stage {
  renderer: THREE.WebGLRenderer;
  scene = new THREE.Scene();
  camera: THREE.PerspectiveCamera;
  private frameHandlers = new Set<(dt: number, t: number) => boolean | void>();
  private raf = 0;
  private last = 0;
  private visible = true;
  private dirty = true;
  private observers: (ResizeObserver | IntersectionObserver)[] = [];
  width = 1;
  height = 1;

  constructor({ canvas, shadows = !LOW_POWER, fov = 28, exposure = 1.05 }: StageOptions) {
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: !LOW_POWER || window.devicePixelRatio < 2,
      alpha: true,
      powerPreference: "high-performance",
    });
    // big canvases (hero) get a lower cap: fill-rate, not geometry, is the cost
    const big = canvas.clientWidth * canvas.clientHeight > 900_000;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, LOW_POWER || big ? 1.5 : 2));
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = exposure;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.enabled = shadows;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.55;
    pmrem.dispose();
    this.camera = new THREE.PerspectiveCamera(fov, 1, 0.05, 80);
    const resize = new ResizeObserver(() => this.resize());
    resize.observe(canvas);
    const io = new IntersectionObserver(
      ([e]) => {
        this.visible = e.isIntersecting;
        if (this.visible) this.kick();
      },
      { rootMargin: "120px" },
    );
    io.observe(canvas);
    this.observers.push(resize, io);
    this.resize();
    canvas.addEventListener("webglcontextlost", (e) => e.preventDefault());
  }
  resize() {
    const c = this.renderer.domElement;
    const w = Math.max(1, c.clientWidth),
      h = Math.max(1, c.clientHeight);
    if (w === this.width && h === this.height) return;
    this.width = w;
    this.height = h;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.invalidate();
  }
  /** Handler returns true while it still animates. */
  onFrame(fn: (dt: number, t: number) => boolean | void) {
    this.frameHandlers.add(fn);
    this.kick();
    return () => this.frameHandlers.delete(fn);
  }
  /** Compile every shader and upload every texture now, so nothing hitches on first appearance. */
  async warmUp() {
    const hidden: THREE.Object3D[] = [];
    this.scene.traverse((o) => {
      if (!o.visible) {
        hidden.push(o);
        o.visible = true;
      }
      const mesh = o as THREE.Mesh;
      const mats = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : [];
      for (const m of mats)
        for (const key of ["map", "normalMap", "roughnessMap", "metalnessMap", "aoMap", "emissiveMap"] as const) {
          const t = (m as THREE.MeshStandardMaterial)[key];
          if (t) this.renderer.initTexture(t);
        }
    });
    await this.renderer.compileAsync(this.scene, this.camera);
    hidden.forEach((o) => (o.visible = false));
  }
  invalidate() {
    this.dirty = true;
    this.kick();
  }
  private kick() {
    if (this.raf || !this.visible) return;
    this.last = performance.now();
    this.raf = requestAnimationFrame(this.loop);
  }
  private loop = (now: number) => {
    this.raf = 0;
    const dt = Math.min(0.1, (now - this.last) / 1000);
    this.last = now;
    let animating = false;
    for (const fn of this.frameHandlers) if (fn(dt, now / 1000)) animating = true;
    if (animating || this.dirty) {
      this.dirty = false;
      this.renderer.render(this.scene, this.camera);
    }
    if (animating && this.visible) {
      this.raf = requestAnimationFrame(this.loop);
    }
  };
  /** Screen position (CSS px, relative to canvas) of a world point. */
  project(p: THREE.Vector3, out = { x: 0, y: 0, behind: false }) {
    const v = p.clone().project(this.camera);
    out.x = ((v.x + 1) / 2) * this.width;
    out.y = ((1 - v.y) / 2) * this.height;
    out.behind = v.z > 1;
    return out;
  }
  dispose() {
    cancelAnimationFrame(this.raf);
    this.observers.forEach((o) => o.disconnect());
    this.scene.traverse((o) => {
      const m = o as THREE.Mesh;
      m.geometry?.dispose();
      const mats = Array.isArray(m.material) ? m.material : m.material ? [m.material] : [];
      mats.forEach((x) => x.dispose());
    });
    this.renderer.dispose();
  }
}

/* -------------------------------------------------------- warm-up queue */

/**
 * Scenes are built one at a time in idle time (after the hero is ready), so
 * GLB parsing and shader compilation — synchronous in mobile Safari — never
 * happen while the visitor is scrolling.
 */
const warmQueue: (() => Promise<unknown>)[] = [];
let warmGate: Promise<void> | null = null;
let releaseGate: () => void = () => {};
let warming = false;
function gate() {
  warmGate ??= new Promise<void>((r) => {
    releaseGate = r;
    // never wait forever for the hero
    setTimeout(r, 9000);
  });
  return warmGate;
}
export function heroReady() {
  gate();
  releaseGate();
}
const idle = () =>
  new Promise<void>((r) =>
    typeof requestIdleCallback === "function" ? requestIdleCallback(() => r(), { timeout: 1500 }) : setTimeout(r, 120),
  );
export function warmLater(task: () => Promise<unknown>) {
  warmQueue.push(task);
  if (warming) return;
  warming = true;
  (async () => {
    await gate();
    while (warmQueue.length) {
      await idle();
      await warmQueue.shift()!().catch(() => {});
    }
    warming = false;
  })();
}

export function webglAvailable() {
  // `?no3d` keeps the static blueprints (used by DOM-only browser tests)
  if (new URLSearchParams(location.search).has("no3d")) return false;
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const segment = (p: number, a: number, b: number) => clamp01((p - a) / (b - a));
export const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
export const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);
export const easeOutBack = (t: number) => {
  const c1 = 1.4,
    c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
};
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
