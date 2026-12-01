import { useEffect, useRef, useState, type RefObject } from "react";
import BlueprintSvg from "./BlueprintSvg";
import type { PlanRoom } from "../three/plan";
import type { BlueprintScene, CameraPose } from "../three/blueprint-scene";

export type Drive =
  /** autoplay an intro to `introTo`, then scroll through `scrollRef` maps to introTo..1 */
  | { kind: "intro-scroll"; introTo: number; scrollRef: RefObject<HTMLElement | null>; seconds?: number }
  /** scroll position inside `scrollRef` maps to 0..1 */
  | { kind: "scroll"; scrollRef: RefObject<HTMLElement | null>; range?: [number, number] }
  /** plays 0→1 once when it becomes visible */
  | { kind: "inview"; seconds?: number }
  /** caller controls progress */
  | { kind: "value"; value: number };

const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Fraction (0..1) of how far a tall element has been scrolled through the viewport. */
export function scrollFraction(el: HTMLElement) {
  const r = el.getBoundingClientRect();
  const span = r.height - window.innerHeight;
  if (span <= 0) return r.top < 0 ? 1 : 0;
  return Math.min(1, Math.max(0, -r.top / span));
}

export default function BlueprintCanvas({
  plan,
  drive,
  from,
  to,
  shiftX,
  shiftY,
  orbit,
  autoRotate,
  className = "",
  label,
  onScene,
  revealSpan,
  drawSpeed,
  fixedView,
  priority,
}: {
  plan: PlanRoom;
  drive: Drive;
  from?: CameraPose;
  to?: CameraPose;
  shiftX?: number;
  shiftY?: number;
  orbit?: boolean;
  autoRotate?: number;
  className?: string;
  label?: string;
  onScene?: (scene: BlueprintScene | null) => void;
  revealSpan?: [number, number];
  drawSpeed?: number;
  fixedView?: boolean;
  /** build at once (the hero); others are pre-built in idle time on touch devices */
  priority?: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<BlueprintScene | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "ready" | "fallback">("idle");
  // options are read when the scene is created (after hydration), not at first render
  const opts = useRef({ from, to, shiftX, shiftY, orbit, revealSpan, drawSpeed, autoRotate, onScene, fixedView, priority });
  opts.current = { from, to, shiftX, shiftY, orbit, revealSpan, drawSpeed, autoRotate, onScene, fixedView, priority };

  // timed intros that already played are not replayed when the scene is rebuilt
  const played = useRef(false);
  const nearRef = useRef(false);
  const warmRef = useRef(false);
  const [generation, setGeneration] = useState(0);
  // create the scene when the block approaches the viewport, free the GPU when it is far away
  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let disposed = false;
    let creating = false;
    let readyResolve: (() => void) | undefined;
    const start = async () => {
      if (creating || sceneRef.current) return;
      creating = true;
      const { webglAvailable } = await import("../three/engine");
      if (disposed) return;
      if (!webglAvailable()) {
        setState("fallback");
        return;
      }
      const { BlueprintScene } = await import("../three/blueprint-scene");
      creating = false;
      if (disposed || !canvas.current || (!nearRef.current && !warmRef.current)) return;
      const o = opts.current;
      const scene = new BlueprintScene({
        canvas: canvas.current,
        overlay: overlay.current,
        plan,
        from: o.from,
        to: o.to,
        shiftX: o.shiftX,
        shiftY: o.shiftY,
        orbit: o.orbit,
        revealSpan: o.revealSpan,
        drawSpeed: o.drawSpeed,
        fixedView: o.fixedView,
        onReady: () => {
          if (disposed) return;
          setState("ready");
          readyResolve?.();
        },
      });
      if (o.autoRotate) scene.autoRotate = o.autoRotate;
      sceneRef.current = scene;
      o.onScene?.(scene);
      setGeneration((g) => g + 1);
      setState("loading");
      if (reduced() || played.current) scene.setProgress(1, true);
    };
    const stop = () => {
      if (!sceneRef.current) return;
      sceneRef.current.dispose();
      sceneRef.current = null;
      opts.current.onScene?.(null);
      setState("idle");
    };
    // touch devices keep their scenes (rebuilding would recompile shaders mid-scroll);
    // desktops free far-away scenes and rebuild them a screen and a half ahead
    const keep = window.matchMedia("(pointer: coarse)").matches;
    const io = new IntersectionObserver(
      ([e]) => {
        nearRef.current = e.isIntersecting;
        if (e.isIntersecting) start();
        else if (!keep && !warmRef.current) stop();
      },
      { rootMargin: "150% 0px" },
    );
    io.observe(el);
    // the hero is built immediately; every other scene is pre-built in idle time
    if (opts.current.priority) {
      warmRef.current = true;
      start();
    } else if (keep)
      import("../three/engine").then(({ warmLater }) =>
        warmLater(
          () =>
            new Promise<void>((resolve) => {
              if (disposed || sceneRef.current) return resolve();
              warmRef.current = true;
              readyResolve = resolve;
              start().then(() => !sceneRef.current && resolve());
            }),
        ),
      );
    return () => {
      disposed = true;
      io.disconnect();
      stop();
    };
    // the scene is built once per plan
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan]);

  // timed stories (intro / in-view) wait until models and shaders are ready, so they never stutter;
  // scroll-driven ones can follow the scroll while loading
  const active = state === "ready" || (state === "loading" && drive.kind === "scroll");
  // drive progress
  useEffect(() => {
    if (!active) return;
    const d = drive;
    const scene = sceneRef.current;
    if (!scene) return;
    if (reduced()) {
      scene.setProgress(d.kind === "value" ? d.value : 1, true);
      return;
    }
    if (d.kind === "value") {
      scene.setProgress(d.value);
      return;
    }
    let raf = 0;
    let cancelled = false;
    const cleanups: (() => void)[] = [];
    const animate = (fromP: number, toP: number, seconds: number, done?: () => void) => {
      const t0 = performance.now();
      const tick = (now: number) => {
        if (cancelled) return;
        const k = Math.min(1, (now - t0) / (seconds * 1000));
        scene.setProgress(fromP + (toP - fromP) * k, true);
        if (k < 1) raf = requestAnimationFrame(tick);
        else done?.();
      };
      raf = requestAnimationFrame(tick);
    };
    if (d.kind === "inview" && played.current) {
      scene.setProgress(1, true);
    } else if (d.kind === "inview") {
      const io = new IntersectionObserver(
        ([e]) => {
          if (e.intersectionRatio > 0.35) {
            io.disconnect();
            animate(0, 1, d.seconds ?? 4.5, () => (played.current = true));
          }
        },
        { threshold: [0, 0.35, 0.6] },
      );
      io.observe(host.current!);
      cleanups.push(() => io.disconnect());
    } else {
      const span = d.kind === "intro-scroll" ? [d.introTo, 1] : d.range ?? [0, 1];
      let introDone = d.kind !== "intro-scroll";
      const onScroll = () => {
        const el = d.scrollRef.current;
        if (!el || !introDone) return;
        scene.setProgress(span[0] + (span[1] - span[0]) * scrollFraction(el));
      };
      if (d.kind === "intro-scroll") {
        const el = d.scrollRef.current;
        const already = el ? scrollFraction(el) : 0;
        if (already > 0.02 || played.current) {
          introDone = true;
          if (opts.current.priority) import("../three/engine").then((e) => e.heroReady());
          onScroll();
        } else
          animate(0, d.introTo, d.seconds ?? 3.6, () => {
            introDone = true;
            played.current = true;
            // the intro is over: other scenes may now be pre-built
            if (opts.current.priority) import("../three/engine").then((e) => e.heroReady());
            onScroll();
          });
      } else onScroll();
      window.addEventListener("scroll", onScroll, { passive: true });
      cleanups.push(() => window.removeEventListener("scroll", onScroll));
    }
    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      cleanups.forEach((c) => c());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, generation, drive.kind, drive.kind === "value" ? drive.value : 0]);

  return (
    <div
      ref={host}
      className={`blueprint-canvas is-${state} ${orbit ? "can-orbit" : ""} ${className}`}
      role={label ? "img" : undefined}
      aria-label={label}
    >
      <BlueprintSvg plan={plan} />
      <canvas ref={canvas} />
      <div ref={overlay} className="scene-overlay" aria-hidden="true" />
    </div>
  );
}
