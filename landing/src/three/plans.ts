import type { PlanRoom } from "./plan";

/** The hero living room: drawn as a blueprint, then rebuilt in 3D. Units: cm, item centres. */
export const HERO_PLAN: PlanRoom = {
  w: 480,
  d: 400,
  floor: "oak",
  windows: [{ wall: "top", at: 150, w: 160 }],
  doors: [{ wall: "bottom", at: 360, w: 85 }],
  cut: ["bottom", "left"],
  items: [
    { model: "rug", x: 268, y: 215, w: 240, d: 170 },
    { model: "sofa", x: 428, y: 212, rot: 90, tag: "231 × 101 см" },
    { model: "coffee", x: 262, y: 215, rot: 90 },
    { model: "decor-set", x: 262, y: 222, elev: 42 },
    { model: "armchair", x: 125, y: 160, rot: -62, tag: "75 × 86 см" },
    { model: "plant", x: 42, y: 42 },
    // the arc lamp stands by the wall, its shade reaches over the sofa
    { model: "lamp", x: 445, y: 100 },
    { model: "shelf", x: 365, y: 20 },
    { model: "wall-art", x: 474, y: 212, rot: 90, elev: 125 },
    { model: "plant-small", x: 44, y: 356 },
  ],
};

/** Final call-to-action: an open-plan studio. */
export const STUDIO_PLAN: PlanRoom = {
  w: 600,
  d: 420,
  floor: "oak",
  // windows flank the kitchen so its wall cabinets never cover them
  windows: [
    { wall: "top", at: 25, w: 140 },
    { wall: "top", at: 440, w: 140 },
  ],
  doors: [{ wall: "bottom", at: 500, w: 85 }],
  cut: ["bottom", "left"],
  items: [
    { model: "kitchen", x: 300, y: 32, w: 240 },
    { model: "table", x: 150, y: 175 },
    // chairs face the table: those above it look down the plan (+y), those below look up
    { model: "chair", x: 115, y: 128 },
    { model: "chair", x: 185, y: 128 },
    { model: "chair", x: 115, y: 222, rot: 180 },
    { model: "chair", x: 185, y: 222, rot: 180 },
    { model: "rug", x: 410, y: 290, w: 240, d: 170 },
    { model: "sofa", x: 410, y: 370, rot: 180 },
    { model: "coffee", x: 410, y: 280 },
    { model: "armchair", x: 545, y: 240, rot: 120 },
    { model: "lamp", x: 560, y: 326, rot: 180 },
    { model: "plant", x: 40, y: 380 },
    { model: "plant-small", x: 560, y: 120 },
  ],
};
