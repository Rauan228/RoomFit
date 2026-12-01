import { useEffect, useRef, useState, type ReactNode } from "react";

export interface LiveScene {
  dispose(): void;
}

/**
 * Hosts a three.js scene that is created only near the viewport and disposed
 * when far away, so the page never holds more than a few WebGL contexts.
 */
export default function LiveCanvas<S extends LiveScene>({
  create,
  onScene,
  className = "",
  children,
  label,
  fallback,
}: {
  create: (canvas: HTMLCanvasElement, overlay: HTMLDivElement) => Promise<S>;
  onScene?: (scene: S | null) => void;
  className?: string;
  children?: ReactNode;
  label?: string;
  fallback?: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"idle" | "ready" | "fallback">("idle");
  const createRef = useRef(create);
  createRef.current = create;
  const onSceneRef = useRef(onScene);
  onSceneRef.current = onScene;

  useEffect(() => {
    const el = host.current!;
    let scene: S | null = null;
    let pending = false;
    let alive = true;
    const start = async () => {
      if (scene || pending) return;
      pending = true;
      const { webglAvailable } = await import("../three/engine");
      if (!webglAvailable()) {
        setState("fallback");
        return;
      }
      const s = await createRef.current(canvas.current!, overlay.current!).catch(() => null);
      pending = false;
      if (!alive || !s) {
        s?.dispose();
        return;
      }
      scene = s;
      if (import.meta.env.DEV) ((window as unknown as { __scenes: unknown[] }).__scenes ??= []).push(s);
      onSceneRef.current?.(s);
      setState("ready");
    };
    const stop = () => {
      if (!scene) return;
      scene.dispose();
      scene = null;
      onSceneRef.current?.(null);
      setState("idle");
    };
    // build scenes in idle time so scrolling never waits for them
    const idle = (fn: () => void) =>
      typeof requestIdleCallback === "function" ? requestIdleCallback(fn, { timeout: 600 }) : setTimeout(fn, 50);
    // touch devices: pre-build in the idle warm-up queue and keep the scene
    const keep = window.matchMedia("(pointer: coarse)").matches;
    const near = new IntersectionObserver(([e]) => (e.isIntersecting ? idle(start) : keep ? undefined : stop()), {
      rootMargin: "700px 0px",
    });
    near.observe(el);
    if (keep) import("../three/engine").then(({ warmLater }) => warmLater(() => start()));
    return () => {
      alive = false;
      near.disconnect();
      stop();
    };
  }, []);

  return (
    <div
      ref={host}
      className={`live-canvas is-${state} ${className}`}
      role={label ? "img" : undefined}
      aria-label={label}
    >
      {fallback}
      <canvas ref={canvas} />
      <div ref={overlay} className="scene-overlay" aria-hidden="true" />
      {children}
    </div>
  );
}
