import * as THREE from "three";
import {
  GOLD,
  LOW_POWER,
  Stage,
  arcPoints,
  clamp01,
  createReveal,
  easeOut,
  easeOutBack,
  goldLines,
  loadManifest,
  loadModel,
  polylinePairs,
  type DrawLine,
  type ModelInfo,
} from "./engine";
import { prepare } from "./room";

export interface ModelSceneOptions {
  canvas: HTMLCanvasElement;
  overlay?: HTMLElement | null;
  /** camera elevation in degrees above the horizon */
  elevation?: number;
  autoRotate?: number;
  orbit?: boolean;
  /** draw a dimension label under the model */
  dimensions?: boolean;
  fit?: number;
  /** hide the round gold plate */
  plate?: boolean;
  onChange?: (info: ModelInfo & { id: string }) => void;
}

/** A single catalogue model on a gold drafting plate: outline draws, model drops in, turntable. */
export class ModelScene {
  stage: Stage;
  private holder = new THREE.Group();
  private current?: {
    id: string;
    group: THREE.Group;
    lines: DrawLine[];
    primary: THREE.MeshStandardMaterial[];
    info: ModelInfo;
    born: number;
    variant?: string;
  };
  private leaving: { group: THREE.Group; lines: DrawLine[]; t: number }[] = [];
  private reveal = createReveal();
  private yaw = -0.5;
  private drag = { active: false, x: 0, v: 0 };
  private disposers: (() => void)[] = [];
  private label?: HTMLElement;
  private clock = 0;
  private plateLines: DrawLine[] = [];
  autoRotate: number;
  /** extra per-frame behaviour (e.g. tape extension) */
  extra?: (root: THREE.Object3D, t: number) => boolean | void;

  constructor(private o: ModelSceneOptions) {
    this.stage = new Stage({ canvas: o.canvas, fov: 26 });
    this.autoRotate = o.autoRotate ?? 0.25;
    this.reveal.radius.value = 99;
    const scene = this.stage.scene;
    scene.add(this.holder);
    scene.add(new THREE.HemisphereLight("#fff4e6", "#2a2018", 0.6));
    const key = new THREE.DirectionalLight("#ffe2bd", 2.6);
    key.position.set(-2, 4, 3);
    key.castShadow = !LOW_POWER;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.bias = -0.0005;
    Object.assign(key.shadow.camera, { left: -2.5, right: 2.5, top: 2.5, bottom: -2.5, near: 0.5, far: 12 });
    key.shadow.radius = 6;
    const rim = new THREE.DirectionalLight("#ffb766", 1.4);
    rim.position.set(3, 2, -3);
    scene.add(key, rim);
    // shadow catcher
    const catcher = new THREE.Mesh(
      new THREE.CircleGeometry(3, 48).rotateX(-Math.PI / 2),
      new THREE.ShadowMaterial({ opacity: 0.45 }),
    );
    catcher.receiveShadow = true;
    scene.add(catcher);
    if (o.plate !== false) this.buildPlate(1.6);
    if (o.overlay) {
      this.label = document.createElement("span");
      this.label.className = "scene-label scene-label-dim";
      o.overlay.replaceChildren(this.label);
    }
    this.bindPointer();
    this.stage.camera.position.copy(this.camGoal);
    this.stage.camera.lookAt(this.camLook);
    this.disposers.push(this.stage.onFrame((dt) => this.frame(dt)));
  }

  private buildPlate(r: number) {
    const add = (pts: THREE.Vector3[], width: number, opacity: number) => {
      const l = goldLines(pts, { width, opacity });
      l.object.renderOrder = 1;
      this.stage.scene.add(l.object);
      this.plateLines.push({ ...l, from: 0, to: 1, fade: false });
    };
    add(polylinePairs(arcPoints(0, 0, r, 0, Math.PI * 2, 0.002, 96)), 1.2, 0.7);
    add(polylinePairs(arcPoints(0, 0, r * 0.94, 0, Math.PI * 2, 0.002, 96)), 1, 0.25);
    const ticks: THREE.Vector3[] = [];
    for (let i = 0; i < 72; i++) {
      const a = (i / 72) * Math.PI * 2,
        len = i % 6 === 0 ? 0.08 : 0.035;
      ticks.push(
        new THREE.Vector3(Math.cos(a) * r, 0.002, Math.sin(a) * r),
        new THREE.Vector3(Math.cos(a) * (r - len), 0.002, Math.sin(a) * (r - len)),
      );
    }
    add(ticks, 1, 0.45);
  }

  async setModel(id: string, variant?: string) {
    if (this.current?.id === id) return this.setVariant(variant);
    const manifest = await loadManifest();
    const info = manifest[id];
    if (!info) return;
    const src = await loadModel(id);
    if (this.current) this.leaving.push({ group: this.current.group, lines: this.current.lines, t: 0 });
    const group = new THREE.Group();
    const model = src.clone(true);
    const primary: THREE.MeshStandardMaterial[] = [];
    const v = info.material_variants?.find((m) => m.id === variant);
    prepare(model, this.reveal, primary, v);
    group.add(model);
    // footprint outline in model space (rotates with the turntable)
    const lines: DrawLine[] = [];
    const outline = info.outline_mm;
    const pts: THREE.Vector3[] = [];
    if (outline?.length)
      for (const ring of outline) pts.push(...polylinePairs(ring.map(([x, z]) => new THREE.Vector3(x / 1000, 0.004, z / 1000)), true));
    else {
      const w = info.width_mm / 2000,
        d = info.depth_mm / 2000;
      pts.push(...polylinePairs([new THREE.Vector3(-w, 0.004, -d), new THREE.Vector3(w, 0.004, -d), new THREE.Vector3(w, 0.004, d), new THREE.Vector3(-w, 0.004, d)], true));
    }
    const l = goldLines(pts, { width: 1.6 });
    group.add(l.object);
    lines.push({ ...l, from: 0, to: 1, fade: false });
    this.holder.add(group);
    // compile and upload now (it may be offscreen), not on the first visible frame
    await this.stage.warmUp().catch(() => {});
    this.current = { id, group, lines, primary, info, born: this.clock, variant };
    this.fitCamera(info);
    this.o.onChange?.({ ...info, id });
    this.stage.invalidate();
  }

  setVariant(variant?: string) {
    const c = this.current;
    if (!c) return;
    const v = c.info.material_variants?.find((m) => m.id === (variant ?? "original"));
    if (!v) return;
    c.variant = v.id;
    // animate color change
    const from = c.primary.map((m) => m.color.clone());
    const to = new THREE.Color(v.color);
    const start = this.clock;
    const stop = this.stage.onFrame(() => {
      const t = clamp01((this.clock - start) / 0.5);
      c.primary.forEach((m, i) => {
        m.color.copy(from[i]).lerp(to, easeOut(t));
        m.roughness = THREE.MathUtils.lerp(m.roughness, v.roughness, t);
      });
      if (t >= 1) stop();
      return t < 1;
    });
  }

  private fitCamera(info: ModelInfo) {
    const size = Math.max(info.width_mm, info.depth_mm, info.height_mm * 0.9) / 1000;
    const cam = this.stage.camera;
    const elev = THREE.MathUtils.degToRad(this.o.elevation ?? 24);
    const dist = ((size * (this.o.fit ?? 1.9)) / Math.tan(THREE.MathUtils.degToRad(cam.fov) / 2) / 2) * 1.12;
    const target = new THREE.Vector3(0, (info.height_mm / 1000) * 0.42, 0);
    this.camTarget.copy(target);
    this.camGoal.set(0, target.y + Math.sin(elev) * dist, Math.cos(elev) * dist);
  }
  private camTarget = new THREE.Vector3(0, 0.4, 0);
  private camGoal = new THREE.Vector3(0, 1.6, 4.5);
  private camLook = new THREE.Vector3(0, 0.4, 0);

  private bindPointer() {
    if (!this.o.orbit) return;
    const host = this.stage.renderer.domElement.parentElement ?? this.stage.renderer.domElement;
    const down = (e: PointerEvent) => {
      this.drag.active = true;
      this.drag.x = e.clientX;
      this.stage.invalidate();
    };
    const move = (e: PointerEvent) => {
      if (!this.drag.active) return;
      const dx = e.clientX - this.drag.x;
      this.drag.x = e.clientX;
      this.drag.v = dx * 0.012;
      this.yaw += dx * 0.012;
      this.stage.invalidate();
    };
    const up = () => (this.drag.active = false);
    host.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    this.disposers.push(() => {
      host.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    });
  }

  private frame(dt: number) {
    this.clock += dt;
    let moving = false;
    for (const l of this.plateLines) {
      const t = clamp01(this.clock / 1.4);
      l.material.dashSize = l.length * t + (t >= 1 ? 1e4 : 0);
      if (t < 1) moving = true;
    }
    if (!this.drag.active) {
      this.drag.v *= Math.exp(-dt * 3);
      this.yaw += this.drag.v + this.autoRotate * dt;
    }
    this.holder.rotation.y = this.yaw;
    if (this.autoRotate || Math.abs(this.drag.v) > 1e-4 || this.drag.active) moving = true;
    const c = this.current;
    if (c) {
      const age = this.clock - c.born;
      const lt = clamp01(age / 0.7);
      for (const l of c.lines) l.material.dashSize = l.length * easeOut(lt) + (lt >= 1 ? 1e4 : 0);
      const dropT = clamp01((age - 0.35) / 0.8);
      const model = c.group.children[0];
      model.position.y = (1 - easeOutBack(dropT)) * 1.4;
      model.visible = dropT > 0;
      if (this.extra?.(model, age)) moving = true;
      if (age < 1.4) moving = true;
    }
    this.leaving = this.leaving.filter((l) => {
      l.t += dt;
      const k = clamp01(l.t / 0.45);
      l.group.position.y = -easeOut(k) * 0.2;
      l.group.scale.setScalar(1 - 0.15 * k);
      l.group.traverse((o) => {
        const m = (o as THREE.Mesh).material as THREE.Material | undefined;
        if (m && "opacity" in m) {
          m.transparent = true;
          m.opacity = 1 - k;
        }
      });
      if (k >= 1) {
        this.holder.remove(l.group);
        return false;
      }
      moving = true;
      return true;
    });
    // camera eases toward the fitted pose
    const cam = this.stage.camera;
    const k = 1 - Math.exp(-dt * 4);
    cam.position.lerp(this.camGoal, k);
    this.camLook.lerp(this.camTarget, k);
    cam.lookAt(this.camLook);
    if (cam.position.distanceTo(this.camGoal) > 0.002) moving = true;
    if (this.label && c) {
      const p = this.stage.project(new THREE.Vector3(0, 0, Math.max(c.info.depth_mm, c.info.width_mm) / 2000 + 0.25));
      this.label.textContent = `${Math.round(c.info.width_mm / 10)} × ${Math.round(c.info.depth_mm / 10)} × ${Math.round(c.info.height_mm / 10)} см`;
      this.label.style.transform = `translate3d(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px, 0) translate(-50%, -50%)`;
      this.label.style.opacity = String(clamp01((this.clock - c.born - 0.8) / 0.4));
    }
    return moving;
  }

  dispose() {
    this.disposers.forEach((d) => d());
    this.stage.dispose();
  }
}

export { GOLD };
