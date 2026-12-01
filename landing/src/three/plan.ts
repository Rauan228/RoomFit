import type { RoomTemplate } from "../lib/types";

/* Pure plan data and helpers — no three.js, safe for the initial bundle. */

/** Plan units are centimetres; (x, y) is the item centre measured from the room's top-left corner. */
export interface PlanItem {
  model: string;
  x: number;
  y: number;
  rot?: number;
  w?: number;
  d?: number;
  h?: number;
  elev?: number;
  variant?: string;
  /** Order in which items drop in (defaults to distance from the reveal origin). */
  order?: number;
  /** Floating dimension tag shown once the item lands, e.g. "220 × 95". */
  tag?: string;
}
export interface PlanOpening {
  wall: "top" | "bottom" | "left" | "right";
  at: number;
  w: number;
  flip?: boolean;
}
export interface PlanRoom {
  w: number;
  d: number;
  height?: number;
  floor?: "oak" | "light";
  windows: PlanOpening[];
  doors: PlanOpening[];
  items: PlanItem[];
  /** walls rendered low so the camera can look in */
  cut?: PlanOpening["wall"][];
  dimensions?: boolean;
}

/* ------------------------------------------------------------- view choice */

/** Approximate model heights (cm) for choosing an unobstructed camera corner. */
const TALL: Record<string, number> = {
  wardrobe: 220, shelf: 180, fridge: 190, lamp: 170, "bed-double": 110, kitchen: 220, plant: 100, dresser: 90,
};

/** The two walls nearest a camera at `azimuth` (deg) — those are cut low in a dollhouse view. */
export function cutWalls(azimuth: number): PlanOpening["wall"][] {
  const a = (azimuth * Math.PI) / 180;
  return [-Math.sin(a) > 0 ? "right" : "left", Math.cos(a) > 0 ? "bottom" : "top"];
}

/**
 * Picks the camera corner (mirror of `preferred`) from which tall furniture
 * blocks the least, keeping windows on standing walls. Returns the azimuth.
 */
export function bestAzimuth(plan: PlanRoom, preferred: number) {
  const candidates = [preferred, -preferred, 180 - preferred, preferred - 180];
  let best = preferred,
    bestScore = Infinity;
  for (const az of candidates) {
    const cut = new Set(cutWalls(az));
    let score = 0;
    for (const it of plan.items) {
      const h = it.h ?? TALL[it.model] ?? 60;
      if (h < 100) continue;
      const near =
        (cut.has("left") && it.x < 90) ||
        (cut.has("right") && it.x > plan.w - 90) ||
        (cut.has("top") && it.y < 90) ||
        (cut.has("bottom") && it.y > plan.d - 90);
      if (near) score += h;
    }
    for (const o of plan.windows) if (cut.has(o.wall)) score += 60;
    if (score < bestScore - 1) {
      best = az;
      bestScore = score;
    }
  }
  return best;
}

/* --------------------------------------------------------- template mapping */

const MODEL_FOR: Record<string, string> = {
  bed: "bed-double",
  sofa: "sofa",
  armchair: "armchair",
  desk: "desk",
  table: "table",
  coffee: "coffee",
  chair: "chair",
  wardrobe: "wardrobe",
  dresser: "dresser",
  nightstand: "nightstand",
  tvstand: "dresser",
  shelf: "shelf",
  plant: "plant",
  rug: "rug",
  kitchen: "kitchen",
};

/** Converts the landing's 2D room templates (cm, top-left boxes) to a 3D plan. */
export function planFromTemplate(t: RoomTemplate, extra: Partial<PlanRoom> = {}): PlanRoom {
  return {
    w: t.room.w,
    d: t.room.h,
    floor: t.floor === "light" || t.floor === "tile" ? "light" : "oak",
    windows: t.windows,
    doors: t.doors,
    cut: ["bottom", "left"],
    items: t.items.map((it) => {
      const quarter = ((((it.rot ?? 0) % 180) + 180) % 180) === 90;
      const bw = quarter ? it.h : it.w,
        bh = quarter ? it.w : it.h;
      return {
        model: it.key === "kbed" ? "bed-kids" : MODEL_FOR[it.type] ?? "dresser",
        x: it.x + bw / 2,
        y: it.y + bh / 2,
        rot: it.rot ?? 0,
        w: it.w,
        d: it.h,
        h: it.type === "tvstand" ? 55 : undefined,
      };
    }),
    ...extra,
  };
}

