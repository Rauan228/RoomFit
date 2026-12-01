import * as THREE from "three";
import {
  GOLD,
  arcPoints,
  clamp01,
  easeOutBack,
  goldLines,
  loadManifest,
  loadModel,
  polylinePairs,
  revealMaterial,
  texture,
  texturesSettled,
  type DrawLine,
  type Manifest,
  type Reveal,
} from "./engine";
import type { PlanItem, PlanOpening, PlanRoom } from "./plan";

export type { PlanItem, PlanOpening, PlanRoom } from "./plan";
export { bestAzimuth, cutWalls, planFromTemplate } from "./plan";

const WALL_T = 0.12;
const SILL = 0.85;
// window module: 1.40 × 1.50 m opening on a 0.85 m sill (curtains reach the floor)
const HEAD = SILL + 1.5;
const DOOR_H = 2.1;

export interface ItemNode {
  id: string;
  group: THREE.Group;
  model: THREE.Object3D | null;
  lines: DrawLine[];
  baseY: number;
  dist: number;
  primary: THREE.MeshStandardMaterial[];
  info?: Manifest[string];
}

export interface Label {
  text: string;
  at: THREE.Vector3;
  from: number;
  kind: "dim" | "tag";
  node?: ItemNode;
}

/** Builds a room from a plan; every visual part is driven by `update(p)`. */
export class RoomBuild {
  group = new THREE.Group();
  floor: THREE.Mesh;
  walls = new THREE.Group();
  lines: DrawLine[] = [];
  items: ItemNode[] = [];
  labels: Label[] = [];
  lamp?: THREE.PointLight;
  readonly W: number;
  readonly D: number;
  readonly H: number;
  ready: Promise<void>;

  constructor(
    public plan: PlanRoom,
    public reveal: Reveal,
    private onLoad: () => void = () => {},
  ) {
    this.W = plan.w / 100;
    this.D = plan.d / 100;
    this.H = (plan.height ?? 260) / 100;
    this.wallMaterial = revealMaterial(
      new THREE.MeshStandardMaterial({ color: "#d8cebf", roughness: 0.95 }),
      reveal,
      { rise: true },
    );
    this.capMaterial = revealMaterial(
      new THREE.MeshStandardMaterial({ color: "#3a3631", roughness: 0.8 }),
      reveal,
      { rise: true },
    );
    // floor
    const tex = plan.floor ?? "oak";
    const geo = new THREE.PlaneGeometry(this.W, this.D);
    geo.rotateX(-Math.PI / 2);
    const uv = geo.attributes.uv as THREE.BufferAttribute;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * this.W, uv.getY(i) * this.D);
    const floorMat = revealMaterial(
      new THREE.MeshStandardMaterial({
        map: texture(`/textures/${tex}/color.webp`, true, 1.8),
        normalMap: texture(`/textures/${tex}/normal.webp`, false, 1.8),
        roughnessMap: texture(`/textures/${tex}/roughness.webp`, false, 1.8),
        roughness: 1,
        normalScale: new THREE.Vector2(0.6, 0.6),
      }),
      reveal,
    );
    this.floor = new THREE.Mesh(geo, floorMat);
    this.floor.receiveShadow = true;
    this.group.add(this.floor, this.walls);
    this.buildWalls();
    this.buildBlueprint();
    this.ready = this.buildItems();
  }

  /** plan (cm, top-left origin) → world */
  world(x: number, y: number, h = 0) {
    return new THREE.Vector3(x / 100 - this.W / 2, h, y / 100 - this.D / 2);
  }

  private wallMaterial!: THREE.MeshStandardMaterial;
  private capMaterial!: THREE.MeshStandardMaterial;

  private box(x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, cut: boolean) {
    const g = new THREE.BoxGeometry(x1 - x0, y1 - y0, z1 - z0);
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    const m = new THREE.Mesh(g, cut ? this.capMaterial : this.wallMaterial);
    m.castShadow = !cut;
    m.receiveShadow = true;
    this.walls.add(m);
  }

  private buildWalls() {
    const { W, D, H, plan } = this;
    const cut = new Set(plan.cut ?? []);
    const walls: { wall: PlanOpening["wall"]; len: number }[] = [
      { wall: "top", len: W },
      { wall: "bottom", len: W },
      { wall: "left", len: D },
      { wall: "right", len: D },
    ];
    for (const { wall, len } of walls) {
      const isCut = cut.has(wall);
      const height = isCut ? 0.16 : H;
      const ops = [
        ...plan.windows.filter((o) => o.wall === wall).map((o) => ({ ...o, kind: "window" as const })),
        ...plan.doors.filter((o) => o.wall === wall).map((o) => ({ ...o, kind: "door" as const })),
      ].sort((a, b) => a.at - b.at);
      // runs along the wall in metres, extended over the corners on top/bottom walls
      const ext = wall === "top" || wall === "bottom" ? WALL_T : 0;
      const pieces: [number, number, number, number][] = [];
      let cursor = -ext;
      for (const o of ops) {
        const a = o.at / 100,
          b = (o.at + o.w) / 100;
        pieces.push([cursor, a, 0, height]);
        if (o.kind === "window") {
          pieces.push([a, b, 0, Math.min(SILL, height)]);
          if (!isCut) pieces.push([a, b, HEAD, height]);
        } else if (!isCut) pieces.push([a, b, DOOR_H, height]);
        cursor = b;
      }
      pieces.push([cursor, len + ext, 0, height]);
      for (const [s0, s1, y0, y1] of pieces) {
        if (s1 - s0 < 0.001 || y1 - y0 < 0.001) continue;
        if (wall === "top")
          this.box(s0 - W / 2, s1 - W / 2, y0, y1, -D / 2 - WALL_T, -D / 2, isCut);
        else if (wall === "bottom")
          this.box(s0 - W / 2, s1 - W / 2, y0, y1, D / 2, D / 2 + WALL_T, isCut);
        else if (wall === "left")
          this.box(-W / 2 - WALL_T, -W / 2, y0, y1, s0 - D / 2, s1 - D / 2, isCut);
        else this.box(W / 2, W / 2 + WALL_T, y0, y1, s0 - D / 2, s1 - D / 2, isCut);
      }
    }
    // baseboard trace
  }

  /** Where an opening sits in world space: centre, inward normal yaw. */
  private openingFrame(o: PlanOpening) {
    const { W, D } = this;
    const c = (o.at + o.w / 2) / 100;
    switch (o.wall) {
      case "top":
        return { p: new THREE.Vector3(c - W / 2, 0, -D / 2 - WALL_T / 2), yaw: 0 };
      case "bottom":
        return { p: new THREE.Vector3(c - W / 2, 0, D / 2 + WALL_T / 2), yaw: Math.PI };
      case "left":
        return { p: new THREE.Vector3(-W / 2 - WALL_T / 2, 0, c - D / 2), yaw: Math.PI / 2 };
      default:
        return { p: new THREE.Vector3(W / 2 + WALL_T / 2, 0, c - D / 2), yaw: -Math.PI / 2 };
    }
  }

  private buildBlueprint() {
    const { W, D, plan, reveal } = this;
    const y = 0.006;
    const T = WALL_T;
    const corners = (inset: number) => [
      new THREE.Vector3(-W / 2 - inset, y, -D / 2 - inset),
      new THREE.Vector3(W / 2 + inset, y, -D / 2 - inset),
      new THREE.Vector3(W / 2 + inset, y, D / 2 + inset),
      new THREE.Vector3(-W / 2 - inset, y, D / 2 + inset),
    ];
    const add = (pts: THREE.Vector3[], from: number, to: number, opts: { width?: number; opacity?: number } = {}, fade = true) => {
      const l = goldLines(pts, { ...opts, reveal: fade ? reveal : undefined });
      this.group.add(l.object);
      const d: DrawLine = { ...l, from, to, fade };
      this.lines.push(d);
      return d;
    };
    add(polylinePairs(corners(0), true), 0, 0.16, { width: 1.6 });
    add(polylinePairs(corners(T), true), 0.03, 0.19, { width: 1.6 });
    // architectural overshoot at corners
    const over: THREE.Vector3[] = [];
    for (const c of corners(0)) {
      const sx = Math.sign(c.x),
        sz = Math.sign(c.z);
      over.push(c.clone().add(new THREE.Vector3(sx * 0.35, 0, 0)), c.clone().add(new THREE.Vector3(sx * (T + 0.6), 0, 0)));
      over.push(c.clone().add(new THREE.Vector3(0, 0, sz * 0.35)), c.clone().add(new THREE.Vector3(0, 0, sz * (T + 0.6))));
    }
    add(over, 0.08, 0.2, { width: 1, opacity: 0.45 }, false);
    // hatching inside the wall thickness (sparse diagonals)
    const hatch: THREE.Vector3[] = [];
    const step = 0.18;
    for (let s = -W / 2; s < W / 2; s += step) {
      hatch.push(new THREE.Vector3(s, y, -D / 2 - T), new THREE.Vector3(s + T, y, -D / 2));
      hatch.push(new THREE.Vector3(s, y, D / 2), new THREE.Vector3(s + T, y, D / 2 + T));
    }
    for (let s = -D / 2; s < D / 2; s += step) {
      hatch.push(new THREE.Vector3(-W / 2 - T, y, s), new THREE.Vector3(-W / 2, y, s + T));
      hatch.push(new THREE.Vector3(W / 2, y, s), new THREE.Vector3(W / 2 + T, y, s + T));
    }
    add(hatch, 0.1, 0.24, { width: 1, opacity: 0.35 });
    // doors: leaf + swing arc
    for (const o of plan.doors) {
      const { p, yaw } = this.openingFrame(o);
      const r = o.w / 100;
      const inward = new THREE.Vector3(Math.sin(yaw), 0, Math.cos(yaw));
      const along = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw)).multiplyScalar(o.flip ? -1 : 1);
      const face = p.clone().addScaledVector(inward, WALL_T / 2);
      const hinge = face.clone().addScaledVector(along, -r / 2);
      hinge.y = y;
      const leafEnd = hinge.clone().addScaledVector(inward, r);
      const a0 = Math.atan2(inward.z, inward.x),
        a1 = Math.atan2(along.z, along.x);
      let delta = a1 - a0;
      if (delta > Math.PI) delta -= 2 * Math.PI;
      if (delta < -Math.PI) delta += 2 * Math.PI;
      add([hinge, leafEnd, ...polylinePairs(arcPoints(hinge.x, hinge.z, r, a0, a0 + delta, y))], 0.14, 0.26, { width: 1.2, opacity: 0.8 });
    }
    // windows: triple line across the opening
    for (const o of plan.windows) {
      const { p, yaw } = this.openingFrame(o);
      const along = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
      const inward = new THREE.Vector3(Math.sin(yaw), 0, Math.cos(yaw));
      const pts: THREE.Vector3[] = [];
      for (const k of [-0.5, 0, 0.5]) {
        const c = p.clone().addScaledVector(inward, k * WALL_T);
        c.y = y;
        pts.push(c.clone().addScaledVector(along, -o.w / 200), c.clone().addScaledVector(along, o.w / 200));
      }
      add(pts, 0.12, 0.24, { width: 1.2 });
    }
    if (plan.dimensions !== false) {
      // dimension lines outside the front and left walls with ticks
      const off = T + 0.42;
      const a = new THREE.Vector3(-W / 2, y, D / 2 + off),
        b = new THREE.Vector3(W / 2, y, D / 2 + off);
      const c = new THREE.Vector3(-W / 2 - off, y, -D / 2),
        d = new THREE.Vector3(-W / 2 - off, y, D / 2);
      const tick = (v: THREE.Vector3, dx: number, dz: number) => [
        v.clone().add(new THREE.Vector3(-dx, 0, -dz)),
        v.clone().add(new THREE.Vector3(dx, 0, dz)),
      ];
      add([a, b, c, d, ...tick(a, 0.07, 0.07), ...tick(b, 0.07, 0.07), ...tick(c, 0.07, 0.07), ...tick(d, 0.07, 0.07)], 0.18, 0.3, { width: 1.2 }, false);
      add([
        new THREE.Vector3(-W / 2, y, D / 2 + T + 0.08), new THREE.Vector3(-W / 2, y, D / 2 + off + 0.12),
        new THREE.Vector3(W / 2, y, D / 2 + T + 0.08), new THREE.Vector3(W / 2, y, D / 2 + off + 0.12),
        new THREE.Vector3(-W / 2 - T - 0.08, y, -D / 2), new THREE.Vector3(-W / 2 - off - 0.12, y, -D / 2),
        new THREE.Vector3(-W / 2 - T - 0.08, y, D / 2), new THREE.Vector3(-W / 2 - off - 0.12, y, D / 2),
      ], 0.18, 0.28, { width: 1, opacity: 0.5 }, false);
      this.labels.push(
        { text: `${plan.w} см`, at: new THREE.Vector3(0, y, D / 2 + off), from: 0.24, kind: "dim" },
        { text: `${plan.d} см`, at: new THREE.Vector3(-W / 2 - off, y, 0), from: 0.26, kind: "dim" },
      );
    }
  }

  private async buildItems() {
    const manifest = await loadManifest().catch(() => ({}) as Manifest);
    const { reveal } = this;
    const origin = reveal.origin.value;
    const openingModels: Promise<void>[] = [];
    const place = async (id: string, o: PlanOpening, kind: "window" | "door") => {
      const info = manifest[id];
      if (!info) return;
      const src = await loadModel(id).catch(() => null);
      if (!src) return;
      const m = src.clone(true);
      const { p, yaw } = this.openingFrame(o);
      m.position.copy(p);
      m.position.y = kind === "window" ? SILL : 0;
      m.rotation.y = yaw;
      // scale by the nominal opening, not the bounding box (rod, curtains and handles stick out)
      m.scale.x = o.w / 100 / (kind === "window" ? 1.4 : 0.9);
      prepare(m, reveal, []);
      this.walls.add(m);
    };
    const cut = new Set(this.plan.cut ?? []);
    for (const o of this.plan.windows) if (!cut.has(o.wall)) openingModels.push(place("window", o, "window"));
    for (const o of this.plan.doors) if (!cut.has(o.wall)) openingModels.push(place("door", o, "door"));

    const jobs = this.plan.items.map(async (it, index) => {
      const info = manifest[it.model];
      const group = new THREE.Group();
      const centre = this.world(it.x, it.y, (it.elev ?? 0) / 100);
      group.position.copy(centre);
      group.rotation.y = (-(it.rot ?? 0) * Math.PI) / 180;
      this.group.add(group);
      const w = (it.w ?? (info ? info.width_mm / 10 : 80)) / 100,
        d = (it.d ?? (info ? info.depth_mm / 10 : 80)) / 100;
      const node: ItemNode = {
        id: `${it.model}-${index}`,
        group,
        model: null,
        lines: [],
        baseY: centre.y,
        dist: centre.clone().setY(0).distanceTo(new THREE.Vector3(origin.x, 0, origin.y)),
        primary: [],
        info,
      };
      if (it.order !== undefined) node.dist = it.order;
      if (it.tag)
        this.labels.push({
          text: it.tag,
          at: centre.clone().setY(centre.y + (it.h ?? (info ? info.height_mm / 10 : 80)) / 100 + 0.18),
          from: 0,
          kind: "tag",
          node,
        });
      // blueprint outline of the item
      const outline = info?.outline_mm;
      const sx = info ? w / (info.width_mm / 1000) : 1,
        sz = info ? d / (info.depth_mm / 1000) : 1;
      const local: THREE.Vector3[] = [];
      if (outline?.length) {
        for (const ring of outline) {
          const pts = ring.map(([x, z]) => new THREE.Vector3((x / 1000) * sx, 0.008, (z / 1000) * sz));
          local.push(...polylinePairs(pts, true));
        }
      } else {
        const hw = w / 2,
          hd = d / 2;
        local.push(...polylinePairs([
          new THREE.Vector3(-hw, 0.008, -hd), new THREE.Vector3(hw, 0.008, -hd),
          new THREE.Vector3(hw, 0.008, hd), new THREE.Vector3(-hw, 0.008, hd),
        ], true));
      }
      // outlines live in the room group (not the dropping group) so they stay on the floor
      const toWorld = (v: THREE.Vector3) =>
        v.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), group.rotation.y).add(new THREE.Vector3(centre.x, 0, centre.z));
      const l = goldLines(local.map(toWorld), { width: 1.3, reveal });
      this.group.add(l.object);
      const drawLine: DrawLine = { ...l, from: 0.16 + index * 0.012, to: 0.3 + index * 0.012, fade: true };
      node.lines.push(drawLine);
      this.lines.push(drawLine);
      this.items.push(node);
      if (!info) return;
      const src = await loadModel(it.model).catch(() => null);
      if (!src) return;
      const m = src.clone(true);
      m.scale.set(sx, (it.h ? it.h / 100 : info.height_mm / 1000) / (info.height_mm / 1000), sz);
      const variant = info.material_variants?.find((v) => v.id === it.variant);
      prepare(m, reveal, node.primary, variant);
      node.model = m;
      group.add(m);
      if (it.model === "lamp") {
        // the arc lamp's shade hangs forward of the pole; the manifest says where the bulb is
        const lm = (info as { light_mm?: [number, number, number] }).light_mm ?? [0, info.height_mm * 0.88, 0];
        const light = new THREE.PointLight("#ffc98a", 0, 4.5, 1.6);
        light.position.set((lm[0] / 1000) * sx, lm[1] / 1000, (lm[2] / 1000) * sz);
        group.add(light);
        this.lamp = light;
      }
      if (it.model === "kitchen") {
        // wall cabinets would float above a cut-away wall
        const cut = new Set(this.plan.cut ?? []);
        const nearCut =
          (cut.has("top") && it.y < 80) ||
          (cut.has("bottom") && it.y > this.plan.d - 80) ||
          (cut.has("left") && it.x < 80) ||
          (cut.has("right") && it.x > this.plan.w - 80);
        const wc = m.getObjectByName("wall_cabinets");
        if (wc && nearCut) wc.visible = false;
      }
    });
    await Promise.all([...jobs, ...openingModels]);
    await texturesSettled();
    this.items.sort((a, b) => a.dist - b.dist);
    this.onLoad();
  }

  /**
   * @param draw 0..1 progress of blueprint drawing
   * @param radius current reveal radius (world metres from origin)
   */
  update(draw: number, radius: number) {
    this.reveal.radius.value = radius;
    for (const l of this.lines) {
      const t = clamp01((draw - l.from) / (l.to - l.from));
      l.material.dashSize = l.length * t + (t >= 1 ? 1e4 : 0);
      l.object.visible = t > 0;
    }
    // items drop in once the arc passes them
    for (const it of this.items) {
      const t = clamp01((radius - it.dist + 0.35) / 0.9);
      it.group.visible = t > 0;
      it.group.position.y = it.baseY + (1 - easeOutBack(t)) * 1.25;
    }
  }

  /** The reveal radius at which everything is 3D. */
  get maxRadius() {
    const o = this.reveal.origin.value;
    let r = 0;
    for (const [x, z] of [
      [-1, -1], [1, -1], [1, 1], [-1, 1],
    ]) r = Math.max(r, Math.hypot(o.x - (x * (this.W + 1.2)) / 2, o.y - (z * (this.D + 1.2)) / 2));
    return r + 0.6;
  }
}

export function prepare(
  root: THREE.Object3D,
  reveal: Reveal,
  primary: THREE.MeshStandardMaterial[],
  variant?: { color: string; roughness: number },
) {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = mesh.receiveShadow = true;
    const swap = (src: THREE.Material) => {
      const m = (src as THREE.MeshStandardMaterial).clone();
      if (m.map) m.map.anisotropy = 4;
      if (m.userData.slot === "primary") {
        primary.push(m);
        if (variant) {
          m.color.set(variant.color);
          m.roughness = variant.roughness;
        }
      }
      return revealMaterial(m, reveal);
    };
    mesh.material = Array.isArray(mesh.material) ? mesh.material.map(swap) : swap(mesh.material);
  });
}

export { GOLD };
