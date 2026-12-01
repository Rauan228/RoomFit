import "@fontsource-variable/manrope";
import * as THREE from "three";
import { BlueprintScene, type CameraPose } from "../three/blueprint-scene";
import {
  GOLD,
  Stage,
  goldLines,
  loadManifest,
  loadModel,
  polylinePairs,
  createReveal,
  texture,
  texturesSettled,
} from "../three/engine";
import { planFromTemplate, prepare, type PlanRoom } from "../three/room";
import { HERO_PLAN } from "../three/plans";
import { ROOMS } from "../lib/data";

/**
 * Dev-only renderer for the landing's static 3D images (cards, templates,
 * variants). Rendering them ahead of time keeps the live page light.
 * `window.renderStill(id)` resolves to a WebP data URL.
 */

const host = document.getElementById("stage")!;

function makeCanvas(w: number, h: number) {
  host.replaceChildren();
  const c = document.createElement("canvas");
  // rendered at devicePixelRatio 2 by the capture script → w × h output
  c.style.width = `${w / 2}px`;
  c.style.height = `${h / 2}px`;
  host.appendChild(c);
  return c;
}

const frame = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));

async function roomStill(
  w: number,
  h: number,
  plan: PlanRoom,
  progress: number,
  pose: CameraPose,
  extra: Partial<ConstructorParameters<typeof BlueprintScene>[0]> = {},
) {
  const canvas = makeCanvas(w, h);
  let ready!: () => void;
  const loaded = new Promise<void>((r) => (ready = r));
  const scene = new BlueprintScene({ canvas, plan, from: pose, to: pose, parallax: false, onReady: () => ready(), ...extra });
  await loaded;
  scene.setProgress(progress, true);
  await document.fonts.load("800 26px 'Manrope Variable'");
  await frame();
  await frame();
  const { stage, room } = scene;
  stage.renderer.render(stage.scene, stage.camera);
  // bake dimension labels into the image (the live page draws them as HTML)
  const out = document.createElement("canvas");
  out.width = canvas.width;
  out.height = canvas.height;
  const g = out.getContext("2d")!;
  g.drawImage(canvas, 0, 0);
  const k = canvas.width / stage.width;
  g.font = `800 ${13 * k}px 'Manrope Variable', sans-serif`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  for (const l of room.labels) {
    if (l.kind !== "dim" || progress * 1.3 < l.from) continue;
    const p = stage.project(l.at);
    const x = p.x * k,
      y = p.y * k;
    const tw = g.measureText(l.text).width + 20 * k,
      th = 26 * k;
    g.fillStyle = "rgba(11,13,13,0.85)";
    g.strokeStyle = "rgba(212,175,124,0.55)";
    g.lineWidth = 1.5 * k;
    g.beginPath();
    g.roundRect(x - tw / 2, y - th / 2, tw, th, th / 2);
    g.fill();
    g.stroke();
    g.fillStyle = "#d4af7c";
    g.fillText(l.text, x, y + k);
  }
  const url = out.toDataURL("image/webp", 0.82);
  scene.dispose();
  return url;
}

function studioLights(stage: Stage, shadowSize = 3) {
  const s = stage.scene;
  s.add(new THREE.HemisphereLight("#fff1dc", "#2a2018", 0.55));
  const key = new THREE.DirectionalLight("#ffd9a8", 2.6);
  key.position.set(-2.5, 4.5, 3.2);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.02;
  Object.assign(key.shadow.camera, { left: -shadowSize, right: shadowSize, top: shadowSize, bottom: -shadowSize, near: 0.3, far: 14 });
  const rim = new THREE.DirectionalLight("#ffb766", 1.5);
  rim.position.set(3, 2.5, -3);
  s.add(key, rim);
}

async function place(stage: Stage, id: string, x: number, z: number, yaw = 0, variant?: string) {
  const [m, info] = await Promise.all([loadModel(id), loadManifest().then((all) => all[id])]);
  const node = m.clone(true);
  const reveal = createReveal();
  reveal.radius.value = 99;
  prepare(node, reveal, [], info?.material_variants?.find((v) => v.id === variant));
  node.position.set(x, 0, z);
  node.rotation.y = yaw;
  stage.scene.add(node);
  return { node, info };
}

function oakFloor(w: number, d: number) {
  const geo = new THREE.PlaneGeometry(w, d).rotateX(-Math.PI / 2);
  const uv = geo.attributes.uv as THREE.BufferAttribute;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * w, uv.getY(i) * d);
  const floor = new THREE.Mesh(
    geo,
    new THREE.MeshStandardMaterial({
      map: texture("/textures/oak/color.webp", true, 1.8),
      normalMap: texture("/textures/oak/normal.webp", false, 1.8),
      roughnessMap: texture("/textures/oak/roughness.webp", false, 1.8),
    }),
  );
  floor.receiveShadow = true;
  return floor;
}

function shadowCatcher(size = 8, opacity = 0.5) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity }));
  m.receiveShadow = true;
  return m;
}

async function capture(stage: Stage) {
  await texturesSettled();
  await frame();
  stage.renderer.render(stage.scene, stage.camera);
  const url = stage.renderer.domElement.toDataURL("image/webp", 0.82);
  stage.dispose();
  return url;
}

/** Tape measure close-up: case on a dark drafting surface, blade fully out. */
async function tapeStill() {
  const canvas = makeCanvas(1000, 760);
  const stage = new Stage({ canvas, shadows: true, fov: 22, exposure: 1.1 });
  studioLights(stage, 0.6);
  stage.scene.add(shadowCatcher(4, 0.6));
  const { node } = await place(stage, "tape-measure", 0.02, 0, -0.55);
  const tape = node.getObjectByName("tape");
  if (tape) tape.scale.x = 1;
  // gold grid under the tape
  const grid: THREE.Vector3[] = [];
  for (let i = -6; i <= 6; i++) {
    grid.push(new THREE.Vector3(i * 0.05, 0.0005, -0.3), new THREE.Vector3(i * 0.05, 0.0005, 0.3));
    grid.push(new THREE.Vector3(-0.3, 0.0005, i * 0.05), new THREE.Vector3(0.3, 0.0005, i * 0.05));
  }
  stage.scene.add(goldLines(grid, { width: 1, opacity: 0.18 }).object);
  for (const l of stage.scene.children) {
    const mat = (l as { material?: { dashSize?: number } }).material;
    if (mat && "dashSize" in mat) mat.dashSize = 1e4;
  }
  const cam = stage.camera;
  cam.position.set(-0.12, 0.3, 0.6);
  cam.lookAt(0.11, 0.02, 0);
  return capture(stage);
}

/** Sofa with a green collision-free outline and a measured 70 cm passage to a sideboard. */
async function clearanceStill() {
  const canvas = makeCanvas(1000, 760);
  const stage = new Stage({ canvas, shadows: true, fov: 30, exposure: 1.05 });
  studioLights(stage, 3);
  stage.scene.add(oakFloor(5, 4));
  const sofa = await place(stage, "sofa", -0.5, 0, 0.0, "sand");
  const sofaW = (sofa.info?.width_mm ?? 2200) / 1000,
    sofaD = (sofa.info?.depth_mm ?? 950) / 1000;
  const dresser = await place(stage, "dresser", 0.6 + 0.7 + 0.225, 0.45, -Math.PI / 2);
  void dresser;
  const green = new THREE.Color("#6fe07c");
  const y = 0.012;
  const x0 = -0.5 - sofaW / 2,
    x1 = -0.5 + sofaW / 2,
    z0 = -sofaD / 2,
    z1 = sofaD / 2;
  const outline = goldLines(
    polylinePairs([new THREE.Vector3(x0, y, z0), new THREE.Vector3(x1, y, z0), new THREE.Vector3(x1, y, z1), new THREE.Vector3(x0, y, z1)], true),
    { color: green, width: 3.5 },
  );
  outline.material.dashSize = 1e4;
  stage.scene.add(outline.object);
  // passage strip between the sofa arm and the sideboard
  const px0 = x1 + 0.02,
    px1 = 1.3;
  const strip: THREE.Vector3[] = [];
  for (let x = px0; x < px1; x += 0.06) strip.push(new THREE.Vector3(x, y, z1 + 0.05), new THREE.Vector3(Math.min(x + 0.03, px1), y, z1 + 0.05));
  strip.push(new THREE.Vector3(px0, y, 0.05), new THREE.Vector3(px1, y, 0.05));
  const s = goldLines(strip, { color: green, width: 2 });
  s.material.dashSize = 1e4;
  stage.scene.add(s.object);
  const cam = stage.camera;
  cam.position.set(2.5, 2.1, 3.9);
  cam.lookAt(0.3, 0.3, 0.15);
  return capture(stage);
}

const ISO: CameraPose = { polar: 54, azimuth: -34, zoom: 1.04 };
const WHY_POSE: CameraPose = { polar: 50, azimuth: 36, zoom: 1.02 };
const TOP: CameraPose = { polar: 1, azimuth: 0, zoom: 1.18 };

export const STILLS: Record<string, () => Promise<string>> = {
  // the same camera for both halves of the 2D ↔ 3D comparison
  "why-room-2d": () =>
    roomStill(1500, 1000, { ...HERO_PLAN, dimensions: true }, 0.6, WHY_POSE, { fixedView: true, revealSpan: [0.95, 1] }),
  "why-room-3d": () => roomStill(1500, 1000, { ...HERO_PLAN, dimensions: true }, 1, WHY_POSE, { fixedView: true }),
  "why-tape": tapeStill,
  "why-plan3d": () => roomStill(900, 700, planFromTemplate(ROOMS.living, { dimensions: false }), 1, { polar: 52, azimuth: 36, zoom: 1.22 }, { fixedView: true }),
  "why-clearance": clearanceStill,
  "why-a": () => roomStill(700, 900, planFromTemplate(ROOMS.living, { dimensions: false }), 1, TOP, { fixedView: true }),
  "why-b": () => roomStill(700, 900, planFromTemplate(ROOMS.bedroom, { dimensions: false }), 1, TOP, { fixedView: true }),
  "variant-a": () => roomStill(1200, 800, planFromTemplate(ROOMS.bedroom, { dimensions: false }), 1, ISO),
  "variant-b": () => roomStill(1200, 800, planFromTemplate(ROOMS.bedroomB, { dimensions: false }), 1, ISO),
  ...Object.fromEntries(
    ["bedroom", "living", "kids", "office", "kitchen", "studio"].map((id) => [
      `tpl-${id}`,
      () => roomStill(1200, 800, planFromTemplate(ROOMS[id], { dimensions: false }), 1, ISO),
    ]),
  ),
};

declare global {
  interface Window {
    renderStill: (id: string) => Promise<string>;
    stillIds: string[];
  }
}
window.renderStill = (id) => STILLS[id]();
window.stillIds = Object.keys(STILLS);
export { GOLD };
