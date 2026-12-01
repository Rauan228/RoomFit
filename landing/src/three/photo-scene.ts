import * as THREE from "three";
import {
  GOLD,
  LOW_POWER,
  Stage,
  clamp01,
  easeInOut,
  easeOut,
  goldLines,
  lerp,
  loadManifest,
  loadModel,
  polylinePairs,
  segment,
  texture,
  type DrawLine,
} from "./engine";

/**
 * "Своя мебель — в 3D по фото": phone photo → gold wireframe scan → textured
 * armchair → placed on a small plan. `setProgress(0..1)` scrubs the story.
 */
export class PhotoScene {
  stage: Stage;
  private target = 0;
  private current = 0;
  private phone = new THREE.Group();
  private wire = new THREE.Group();
  private solid = new THREE.Group();
  private plan = new THREE.Group();
  private planLines: DrawLine[] = [];
  private clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  private wireMats: THREE.Material[] = [];
  private solidH = 0.9;
  private ring: DrawLine | null = null;
  private disposers: (() => void)[] = [];
  onProgress?: (p: number) => void;

  constructor(canvas: HTMLCanvasElement) {
    this.stage = new Stage({ canvas, fov: 24 });
    this.stage.renderer.localClippingEnabled = true;
    const s = this.stage.scene;
    s.add(new THREE.HemisphereLight("#fff4e6", "#2a2018", 0.7));
    const key = new THREE.DirectionalLight("#ffe2bd", 2.4);
    key.position.set(-2, 4, 3);
    key.castShadow = !LOW_POWER;
    key.shadow.mapSize.set(1024, 1024);
    Object.assign(key.shadow.camera, { left: -2, right: 2, top: 2, bottom: -2, near: 0.5, far: 12 });
    key.shadow.radius = 6;
    const rim = new THREE.DirectionalLight("#ffb766", 1.6);
    rim.position.set(3, 2, -3);
    s.add(key, rim, this.phone, this.wire, this.solid, this.plan);
    const catcher = new THREE.Mesh(new THREE.CircleGeometry(2.5, 48).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: 0.4 }));
    catcher.receiveShadow = true;
    s.add(catcher);
    this.stage.camera.position.set(0, 1.25, 3.6);
    this.stage.camera.lookAt(0, 0.45, 0);
    this.load();
    this.disposers.push(this.stage.onFrame((dt) => this.frame(dt)));
  }

  private async load() {
    const manifest = await loadManifest();
    const [phone, wire, solid] = await Promise.all([
      loadModel("phone").catch(() => null),
      loadModel("armchair-wire").catch(() => loadModel("armchair")).catch(() => null),
      loadModel("armchair-velvet").catch(() => loadModel("armchair")).catch(() => null),
    ]);
    if (phone) {
      const m = phone.clone(true);
      const photo = texture("/textures/armchair-photo.webp", true);
      photo.flipY = false;
      m.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        mesh.castShadow = true;
        const mat = mesh.material as THREE.MeshPhysicalMaterial;
        if (mesh.name.includes("screen") || mat?.name?.includes("screen"))
          mesh.material = new THREE.MeshBasicMaterial({ map: photo, toneMapped: false });
        else if (mat?.transmission > 0 || mat?.name === "glass_dark") {
          // cover glass: keep a faint reflection, let the screen show through
          const glass = mat.clone();
          glass.transmission = 0;
          glass.transparent = true;
          glass.opacity = 0.12;
          glass.depthWrite = false;
          mesh.material = glass;
        }
      });
      // a phone is ~15 cm; present it at hero scale
      m.scale.setScalar(4.2);
      m.rotation.set(-0.08, 0.35, 0.04);
      this.phone.add(m);
    }
    if (wire) {
      const m = wire.clone(true);
      const hasLines = !!m.getObjectByName("wire_lines");
      m.traverse((o) => {
        const lines = o as THREE.LineSegments;
        const mesh = o as THREE.Mesh;
        if (lines.isLineSegments) {
          const mat = new THREE.LineBasicMaterial({ color: GOLD, transparent: true, opacity: 0, depthWrite: false, toneMapped: false });
          this.wireMats.push(mat);
          lines.material = mat;
        } else if (mesh.isMesh) {
          if (hasLines) {
            // faint gold skin under the edge cage
            const mat = new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0, depthWrite: false, toneMapped: false });
            mat.userData.skin = true;
            this.wireMats.push(mat);
            mesh.material = mat;
          } else {
            const mat = new THREE.MeshBasicMaterial({ color: GOLD, wireframe: true, transparent: true, opacity: 0, depthWrite: false, toneMapped: false });
            this.wireMats.push(mat);
            mesh.material = mat;
          }
        }
      });
      this.wire.add(m);
    }
    if (solid) {
      const m = solid.clone(true);
      const info = manifest["armchair-velvet"] ?? manifest["armchair"];
      if (info) this.solidH = info.height_mm / 1000;
      m.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        mesh.castShadow = mesh.receiveShadow = true;
        const swap = (src: THREE.Material) => {
          const c = src.clone();
          c.clippingPlanes = [this.clip];
          return c;
        };
        mesh.material = Array.isArray(mesh.material) ? mesh.material.map(swap) : swap(mesh.material);
      });
      this.solid.add(m);
    }
    // fit the wire cage exactly onto the solid chair (they come from different builds)
    if (this.wire.children[0] && this.solid.children[0]) {
      const a = new THREE.Box3().setFromObject(this.solid.children[0]);
      const w = this.wire.children[0];
      const b = new THREE.Box3().setFromObject(w);
      const sa = a.getSize(new THREE.Vector3()),
        sb = b.getSize(new THREE.Vector3());
      w.scale.set(sa.x / sb.x, sa.y / sb.y, sa.z / sb.z);
      const b2 = new THREE.Box3().setFromObject(w);
      w.position.add(a.getCenter(new THREE.Vector3()).sub(b2.getCenter(new THREE.Vector3())));
    }
    // scanning ring
    const ringPts: THREE.Vector3[] = [];
    for (let i = 0; i < 64; i++) {
      const a = (i / 64) * Math.PI * 2,
        b = ((i + 1) / 64) * Math.PI * 2;
      ringPts.push(new THREE.Vector3(Math.cos(a) * 0.62, 0, Math.sin(a) * 0.62), new THREE.Vector3(Math.cos(b) * 0.62, 0, Math.sin(b) * 0.62));
    }
    const ring = goldLines(ringPts, { width: 2, opacity: 0.9 });
    this.ring = { ...ring, from: 0, to: 1, fade: false };
    this.stage.scene.add(ring.object);
    // small plan the chair lands on
    const W = 2.1,
      D = 1.6;
    const add = (pts: THREE.Vector3[], width = 1.3, opacity = 0.9) => {
      const l = goldLines(pts, { width, opacity });
      this.plan.add(l.object);
      this.planLines.push({ ...l, from: 0, to: 1, fade: false });
    };
    const rect = (x: number, z: number, w: number, d: number) =>
      polylinePairs([
        new THREE.Vector3(x - w / 2, 0.003, z - d / 2),
        new THREE.Vector3(x + w / 2, 0.003, z - d / 2),
        new THREE.Vector3(x + w / 2, 0.003, z + d / 2),
        new THREE.Vector3(x - w / 2, 0.003, z + d / 2),
      ], true);
    add(rect(0, 0, W, D), 1.6);
    add(rect(0, 0, W + 0.2, D + 0.2), 1.6, 0.6);
    add([...rect(-0.35, 0.52, 1.1, 0.4), ...rect(-0.35, -0.02, 0.55, 0.34), ...rect(-0.4, -0.62, 0.9, 0.22)], 1.1, 0.55);
    this.plan.position.set(0, 0, 0);
    await this.stage.warmUp().catch(() => {});
    this.stage.invalidate();
  }

  setProgress(p: number, immediate = false) {
    if (clamp01(p) === this.target && !immediate) return;
    this.target = clamp01(p);
    if (immediate) this.current = this.target;
    this.stage.invalidate();
  }

  private frame(dt: number) {
    const d = this.target - this.current;
    this.current += d * (1 - Math.exp(-dt * 6));
    if (Math.abs(d) < 0.0005) this.current = this.target;
    const p = this.current;
    this.onProgress?.(p);
    const t = performance.now() / 1000;
    // phone: centre stage, then slides left and fades
    const phoneOut = easeInOut(segment(p, 0.18, 0.36));
    this.phone.position.set(lerp(0, -1.4, phoneOut), 0.32 + Math.sin(t * 1.2) * 0.015, lerp(0.4, -0.2, phoneOut));
    this.phone.scale.setScalar(lerp(1, 0.55, phoneOut));
    this.phone.visible = phoneOut < 0.999;
    // wire armchair: fades in, spins while "reconstructing"
    const wireIn = easeOut(segment(p, 0.2, 0.34));
    const wireOut = segment(p, 0.55, 0.7);
    for (const m of this.wireMats) m.opacity = wireIn * (1 - wireOut) * (m.userData.skin ? 0.08 : 0.9);
    this.wire.visible = wireIn > 0 && wireOut < 1;
    const spin = lerp(-0.9, 0.55, easeInOut(segment(p, 0.2, 0.7)));
    this.wire.rotation.y = this.solid.rotation.y = spin;
    // solid appears bottom→top behind a scanning plane
    const reveal = easeInOut(segment(p, 0.42, 0.66));
    this.clip.constant = -0.02 + reveal * (this.solidH + 0.05);
    this.clip.normal.set(0, -1, 0);
    this.clip.constant = reveal * (this.solidH + 0.05);
    this.solid.visible = reveal > 0;
    if (this.ring) {
      this.ring.object.visible = reveal > 0 && reveal < 1;
      this.ring.object.position.y = reveal * (this.solidH + 0.05);
      this.ring.material.dashSize = 1e4;
      this.ring.material.opacity = Math.sin(Math.PI * reveal);
    }
    // final: the chair shrinks onto a plan
    const land = easeInOut(segment(p, 0.74, 0.95));
    const planIn = segment(p, 0.72, 0.9);
    for (const l of this.planLines) l.material.dashSize = l.length * planIn + (planIn >= 1 ? 1e4 : 0);
    this.plan.visible = planIn > 0;
    this.solid.scale.setScalar(lerp(1, 0.55, land));
    this.solid.position.set(lerp(0, 0.55, land), 0, lerp(0, 0.1, land));
    this.wire.position.copy(this.solid.position);
    this.wire.scale.copy(this.solid.scale);
    // camera tilts down towards the plan at the end
    const cam = this.stage.camera;
    cam.position.set(lerp(0, 0.2, land), lerp(1.25, 3.4, land), lerp(3.6, 3.1, land));
    cam.lookAt(0, lerp(0.45, 0.0, land), lerp(0, 0.1, land));
    return this.current !== this.target || p < 0.36;
  }

  dispose() {
    this.disposers.forEach((d) => d());
    this.stage.dispose();
  }
}
