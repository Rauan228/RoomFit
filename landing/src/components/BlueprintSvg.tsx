import type { PlanRoom } from "../three/plan";

/** Size in cm of the footprint the static drawing uses for a model when no size is given. */
const FOOTPRINT: Record<string, [number, number]> = {
  sofa: [220, 95],
  "sofa-corner": [280, 180],
  armchair: [80, 80],
  "armchair-velvet": [80, 80],
  coffee: [80, 55],
  rug: [200, 140],
  plant: [45, 45],
  lamp: [40, 40],
  shelf: [80, 35],
  "bed-double": [176, 218],
  "bed-kids": [85, 165],
  nightstand: [50, 40],
  wardrobe: [180, 60],
  dresser: [100, 45],
  desk: [120, 60],
  table: [140, 80],
  chair: [48, 56],
  kitchen: [240, 60],
  "wall-art": [60, 4],
  "decor-set": [30, 30],
};

/**
 * Server-rendered gold blueprint of a plan. It is the first frame of the 3D
 * story (shown before WebGL loads) and the fallback without WebGL.
 */
export default function BlueprintSvg({
  plan,
  className = "",
  tilt = true,
}: {
  plan: PlanRoom;
  className?: string;
  tilt?: boolean;
}) {
  const pad = 70,
    t = 12;
  const W = plan.w,
    D = plan.d;
  const opening = (wall: string, at: number, w: number) => {
    if (wall === "top") return { x1: at, y1: -t / 2, x2: at + w, y2: -t / 2 };
    if (wall === "bottom") return { x1: at, y1: D + t / 2, x2: at + w, y2: D + t / 2 };
    if (wall === "left") return { x1: -t / 2, y1: at, x2: -t / 2, y2: at + w };
    return { x1: W + t / 2, y1: at, x2: W + t / 2, y2: at + w };
  };
  return (
    <svg
      className={`blueprint-svg ${tilt ? "tilted" : ""} ${className}`}
      viewBox={`${-pad} ${-pad} ${W + pad * 2} ${D + pad * 2}`}
      aria-hidden="true"
      focusable="false"
    >
      <g className="bp-walls">
        <rect x={0} y={0} width={W} height={D} pathLength={1} />
        <rect x={-t} y={-t} width={W + 2 * t} height={D + 2 * t} pathLength={1} />
      </g>
      <g className="bp-openings">
        {plan.windows.map((o, i) => {
          const l = opening(o.wall, o.at, o.w);
          return <line key={`w${i}`} {...l} pathLength={1} />;
        })}
        {plan.doors.map((o, i) => {
          const r = o.w;
          if (o.wall === "bottom")
            return (
              <path
                key={`d${i}`}
                d={`M ${o.at} ${D} L ${o.at} ${D - r} A ${r} ${r} 0 0 1 ${o.at + r} ${D}`}
                pathLength={1}
              />
            );
          if (o.wall === "top")
            return (
              <path key={`d${i}`} d={`M ${o.at} 0 L ${o.at} ${r} A ${r} ${r} 0 0 0 ${o.at + r} 0`} pathLength={1} />
            );
          if (o.wall === "left")
            return (
              <path key={`d${i}`} d={`M 0 ${o.at} L ${r} ${o.at} A ${r} ${r} 0 0 1 0 ${o.at + r}`} pathLength={1} />
            );
          return (
            <path key={`d${i}`} d={`M ${W} ${o.at} L ${W - r} ${o.at} A ${r} ${r} 0 0 0 ${W} ${o.at + r}`} pathLength={1} />
          );
        })}
      </g>
      <g className="bp-items">
        {plan.items.map((it, i) => {
          const [fw, fd] = FOOTPRINT[it.model] ?? [60, 60];
          const w = it.w ?? fw,
            d = it.d ?? fd;
          const round = it.model === "plant" || it.model === "lamp" ? Math.min(w, d) / 2 : 6;
          return (
            <rect
              key={i}
              x={it.x - w / 2}
              y={it.y - d / 2}
              width={w}
              height={d}
              rx={round}
              transform={`rotate(${it.rot ?? 0} ${it.x} ${it.y})`}
              pathLength={1}
              style={{ animationDelay: `${0.5 + i * 0.07}s` }}
            />
          );
        })}
      </g>
      <g className="bp-dims">
        <line x1={0} y1={D + 46} x2={W} y2={D + 46} pathLength={1} />
        <line x1={-46} y1={0} x2={-46} y2={D} pathLength={1} />
        <text x={W / 2} y={D + 40}>
          {W} см
        </text>
        <text x={-52} y={D / 2} transform={`rotate(-90 -52 ${D / 2})`}>
          {D} см
        </text>
      </g>
    </svg>
  );
}
