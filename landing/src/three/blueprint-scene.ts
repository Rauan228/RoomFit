import * as THREE from "three";
import {
  GOLD,
  LOW_POWER,
  Stage,
  clamp01,
  createReveal,
  easeInOut,
  easeOut,
  lerp,
  segment,
} from "./engine";
import { RoomBuild, bestAzimuth, cutWalls, type PlanRoom } from "./room";

export interface CameraPose {
  /** polar angle from straight down, degrees */
  polar: number;
  /** azimuth around Y, degrees (0 = looking from the front wall) */
  azimuth: number;
  zoom?: number;
}

export interface BlueprintSceneOptions {
  canvas: HTMLCanvasElement;
  overlay?: HTMLElement | null;
  plan: PlanRoom;
  /** camera at progress 0 and 1 */
  from?: CameraPose;
  to?: CameraPose;
  /** horizontal framing offset, fraction of canvas width (positive moves room right) */
  shiftX?: number;
  shiftY?: number;
  /** let the user rotate the finished room by dragging */
  orbit?: boolean;
  parallax?: boolean;
  /** timeline: progress at which reveal starts/ends */
  revealSpan?: [number, number];
  /** blueprint drawing speed: lines finish at progress ≈ 0.45 / drawSpeed */
  drawSpeed?: number;
  onReady?: () => void;
  /** keep the given azimuths instead of choosing the least obstructed corner */
  fixedView?: boolean;
}

/**
 * The signature RoomFit visual: a gold blueprint draws itself, an arc of light
 * sweeps across it and the room rises in 3D behind the arc. `setProgress(0..1)`
 * scrubs the whole timeline; the scene eases toward the target for smoothness.
 */
export class BlueprintScene {
  stage: Stage;
  room: RoomBuild;
  private target = 0;
  private current = 0;
  private pointer = new THREE.Vector2();
  private pointerSmooth = new THREE.Vector2();
  private drag = { active: false, x: 0, azimuth: 0, velocity: 0 };
  private labels: { el: HTMLElement; i: number }[] = [];
  private grid: THREE.Mesh;
  private curtain: THREE.Mesh;
  private sun: THREE.DirectionalLight;
  private disposers: (() => void)[] = [];
  private loaded = false;
  private orbitAzimuth = 0;
  autoRotate = 0;
  private pose: { from: CameraPose; to: CameraPose };

  constructor(private o: BlueprintSceneOptions) {
    this.stage = new Stage({ canvas: o.canvas });
    const reveal = createReveal();
    const { w, d } = o.plan;
    // camera corner → walls cut low on that side, reveal starts at the far corner
    const from = o.from ?? { polar: 34, azimuth: -16 },
      to = o.to ?? { polar: 56, azimuth: -36 };
    const finalAz = o.fixedView ? to.azimuth : bestAzimuth(o.plan, to.azimuth);
    const delta = finalAz - to.azimuth;
    this.pose = { from: { ...from, azimuth: from.azimuth + delta }, to: { ...to, azimuth: finalAz } };
    const a = (finalAz * Math.PI) / 180;
    const sx = Math.sign(-Math.sin(a)) || 1,
      sz = Math.sign(Math.cos(a)) || 1;
    reveal.origin.value.set(-sx * (w / 200 + 0.9), -sz * (d / 200 + 0.9));
    const plan = { ...o.plan, cut: cutWalls(finalAz) };
    this.room = new RoomBuild(plan, reveal, () => {
      this.buildLabels();
      // compile shaders / upload textures before anything animates
      this.stage
        .warmUp()
        .catch(() => {})
        .then(() => {
          this.loaded = true;
          this.frame(0);
          this.stage.invalidate();
          o.onReady?.();
        });
    });
    const scene = this.stage.scene;
    scene.add(this.room.group);
    // dark drafting table with a faint gold grid
    this.grid = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 40).rotateX(-Math.PI / 2),
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        uniforms: { uGold: { value: GOLD }, uFade: { value: 0 }, uR: { value: Math.hypot(w, d) / 100 } },
        vertexShader: "varying vec3 vP; void main(){ vP=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.); }",
        fragmentShader: `uniform vec3 uGold; uniform float uFade; uniform float uR; varying vec3 vP;
          float line(float v, float w){ float d=abs(fract(v-0.5)-0.5)/fwidth(v); return 1.0-min(d/w,1.0); }
          void main(){
            float minor = max(line(vP.x*4.,1.), line(vP.z*4.,1.))*0.35;
            float major = max(line(vP.x,1.2), line(vP.z,1.2));
            float r = length(vP.xz)/(uR*1.15);
            float fade = (1.0-smoothstep(0.35,1.0,r)) * uFade;
            gl_FragColor = vec4(uGold, max(minor, major)*0.16*fade);
          }`,
      }),
    );
    this.grid.position.y = -0.003;
    this.grid.renderOrder = -1;
    scene.add(this.grid);
    // the glowing "scanner" curtain that rides the reveal arc
    const curtainGeo = new THREE.CylinderGeometry(1, 1, 1, 160, 1, true).translate(0, 0.5, 0);
    this.curtain = new THREE.Mesh(
      curtainGeo,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        uniforms: { uGold: { value: GOLD }, uHalf: { value: new THREE.Vector2(w / 200 + 0.7, d / 200 + 0.7) }, uA: { value: 0 } },
        vertexShader: "varying vec3 vW; varying float vY; void main(){ vY=position.y; vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }",
        fragmentShader: `uniform vec3 uGold; uniform vec2 uHalf; uniform float uA; varying vec3 vW; varying float vY;
          void main(){
            vec2 q = abs(vW.xz) - uHalf;
            float inside = 1.0 - smoothstep(-0.6, 0.0, max(q.x, q.y));
            float a = pow(1.0 - vY, 3.0) * 0.55 + smoothstep(0.035, 0.0, vY) * 0.9;
            gl_FragColor = vec4(uGold * 1.6, a * inside * uA);
          }`,
      }),
    );
    this.curtain.position.set(reveal.origin.value.x, 0.001, reveal.origin.value.y);
    this.curtain.renderOrder = 3;
    scene.add(this.curtain);
    // lights
    scene.add(new THREE.HemisphereLight("#fff1dc", "#2a2018", 0.55));
    this.sun = new THREE.DirectionalLight("#ffd9a8", 2.4);
    this.sun.position.set(-2.5, 5.5, -4.5);
    this.sun.target.position.set(0.6, 0, 0.8);
    this.sun.castShadow = !LOW_POWER;
    this.sun.shadow.mapSize.set(1024, 1024);
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.02;
    const s = Math.max(w, d) / 100;
    Object.assign(this.sun.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 0.5, far: 16 });
    this.sun.shadow.radius = 4;
    scene.add(this.sun, this.sun.target);
    const fill = new THREE.DirectionalLight("#cfd8ff", 0.35);
    fill.position.set(4, 3, 5);
    scene.add(fill);
    this.buildLabels();
    this.bindPointer();
    this.disposers.push(this.stage.onFrame((dt) => this.frame(dt)));
    this.frame(0);
  }

  setProgress(p: number, immediate = false) {
    const t = clamp01(p);
    // scroll events past the pinned range repeat the same value: don't redraw for them
    if (t === this.target && (!immediate || t === this.current)) return;
    this.target = t;
    if (immediate) this.current = t;
    this.stage.invalidate();
  }
  get progress() {
    return this.current;
  }
  get isLoaded() {
    return this.loaded;
  }

  private buildLabels() {
    const overlay = this.o.overlay;
    if (!overlay) return;
    overlay.replaceChildren();
    this.labels = [];
    this.room.labels.forEach((l, i) => {
      const el = document.createElement("span");
      el.className = `scene-label scene-label-${l.kind}`;
      el.textContent = l.text;
      overlay.appendChild(el);
      this.labels.push({ el, i });
    });
  }

  private bindPointer() {
    const c = this.stage.renderer.domElement;
    const host = c.parentElement ?? c;
    const move = (e: PointerEvent) => {
      const r = host.getBoundingClientRect();
      this.pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, ((e.clientY - r.top) / r.height) * 2 - 1);
      if (this.drag.active) {
        const dx = e.clientX - this.drag.x;
        this.drag.velocity = dx;
        this.drag.x = e.clientX;
        this.orbitAzimuth += dx * 0.35;
      }
      this.stage.invalidate();
    };
    const leave = () => {
      this.pointer.set(0, 0);
      this.stage.invalidate();
    };
    const down = (e: PointerEvent) => {
      if (!this.o.orbit) return;
      this.drag.active = true;
      this.drag.x = e.clientX;
      this.autoRotate = 0;
      host.setPointerCapture?.(e.pointerId);
    };
    const up = () => {
      this.drag.active = false;
    };
    if (this.o.parallax !== false && matchMedia("(hover: hover)").matches) {
      host.addEventListener("pointermove", move);
      host.addEventListener("pointerleave", leave);
      this.disposers.push(() => {
        host.removeEventListener("pointermove", move);
        host.removeEventListener("pointerleave", leave);
      });
    }
    if (this.o.orbit) {
      host.addEventListener("pointerdown", down);
      host.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      this.disposers.push(() => {
        host.removeEventListener("pointerdown", down);
        host.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
      });
    }
  }

  private frame(dt: number) {
    const diff = this.target - this.current;
    // critically damped approach to the scroll target
    this.current += diff * (1 - Math.exp(-dt * 5.5));
    if (Math.abs(diff) < 0.0005) this.current = this.target;
    this.pointerSmooth.lerp(this.pointer, 1 - Math.exp(-dt * 4));
    if (!this.drag.active && this.o.orbit) {
      this.orbitAzimuth += this.autoRotate * dt;
    }
    const p = this.current;
    const [r0, r1] = this.o.revealSpan ?? [0.22, 0.82];
    const radius = lerp(-0.3, this.room.maxRadius, easeInOut(segment(p, r0, r1)));
    this.room.update(p * (this.o.drawSpeed ?? 1.3), radius);
    const span = this.room.maxRadius;
    const live = radius > 0 && radius < span - 0.2;
    this.curtain.visible = live;
    if (live) {
      this.curtain.scale.set(radius, 1.25, radius);
      (this.curtain.material as THREE.ShaderMaterial).uniforms.uA.value = Math.min(1, radius / 0.8, (span - 0.2 - radius) / 0.8);
    }
    (this.grid.material as THREE.ShaderMaterial).uniforms.uFade.value = easeOut(segment(p, 0, 0.12)) * (1 - 0.6 * segment(p, 0.75, 1));
    if (this.room.lamp) this.room.lamp.intensity = easeOut(segment(p, 0.8, 0.97)) * 4.5;
    this.placeCamera(p);
    this.updateLabels(p, radius);
    const moving =
      this.current !== this.target ||
      this.pointerSmooth.distanceTo(this.pointer) > 0.001 ||
      this.drag.active ||
      (this.o.orbit && this.autoRotate !== 0);
    return moving;
  }

  private placeCamera(p: number) {
    const { from, to } = this.pose;
    const t = easeInOut(segment(p, 0.05, 0.92));
    const polar = THREE.MathUtils.degToRad(lerp(from.polar, to.polar, t) - this.pointerSmooth.y * 2.5);
    const azimuth = THREE.MathUtils.degToRad(lerp(from.azimuth, to.azimuth, t) + this.pointerSmooth.x * 4 + this.orbitAzimuth);
    const zoom = lerp(from.zoom ?? 1, to.zoom ?? 1, t);
    const cam = this.stage.camera;
    const { W, D } = this.room;
    const r = Math.hypot(W, D) / 2 + 0.55;
    const vf = THREE.MathUtils.degToRad(cam.fov);
    const hf = 2 * Math.atan(Math.tan(vf / 2) * cam.aspect);
    const dist = (r / Math.sin(Math.min(vf, hf) / 2)) * 0.9 / zoom;
    const target = new THREE.Vector3(0, 0.35, 0);
    cam.position.set(
      target.x - Math.sin(azimuth) * Math.sin(polar) * dist,
      target.y + Math.cos(polar) * dist,
      target.z + Math.cos(azimuth) * Math.sin(polar) * dist,
    );
    cam.up.set(0, 1, 0);
    cam.lookAt(target);
    const { width, height } = this.stage;
    if (this.o.shiftX || this.o.shiftY)
      cam.setViewOffset(width, height, -(this.o.shiftX ?? 0) * width, -(this.o.shiftY ?? 0) * height, width, height);
    else cam.clearViewOffset();
    cam.updateProjectionMatrix();
  }

  private updateLabels(p: number, radius: number) {
    if (!this.labels.length) return;
    const tmp = { x: 0, y: 0, behind: false };
    for (const { el, i } of this.labels) {
      const l = this.room.labels[i];
      let alpha: number;
      if (l.kind === "dim") alpha = segment(p * (this.o.drawSpeed ?? 1.3), l.from, l.from + 0.06) * (1 - 0.35 * segment(p, 0.85, 1));
      else {
        const n = l.node!;
        alpha = n.group.visible ? clamp01((radius - n.dist - 0.2) / 0.5) : 0;
        alpha *= segment(p, 0.55, 0.7);
      }
      const pos = l.node ? l.at.clone().setY(l.at.y + (l.node.group.position.y - l.node.baseY)) : l.at;
      this.stage.project(pos, tmp);
      el.style.opacity = String(tmp.behind ? 0 : alpha);
      el.style.transform = `translate3d(${tmp.x.toFixed(1)}px, ${tmp.y.toFixed(1)}px, 0) translate(-50%, -50%)`;
    }
  }

  dispose() {
    this.disposers.forEach((d) => d());
    this.stage.dispose();
    this.o.overlay?.replaceChildren();
  }
}
