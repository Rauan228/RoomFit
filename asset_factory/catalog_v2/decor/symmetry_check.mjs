// node symmetry_check.mjs <glb> <left_node> <right_node>
// Max distance (mm) from each vertex of <left_node> to the nearest X-mirrored vertex of <right_node>.
// Run from a folder with @gltf-transform installed (build.py copies it to .local/landing-tools).
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
const [file, left, right] = process.argv.slice(2);
const doc = await new NodeIO().registerExtensions(ALL_EXTENSIONS).read(file);
const pts = (name) => {
  const n = doc.getRoot().listNodes().find((n) => n.getName() === name);
  const M = n.getWorldMatrix(); const out = [];
  for (const p of n.getMesh().listPrimitives()) {
    const a = p.getAttribute('POSITION');
    for (let i = 0; i < a.getCount(); i++) { const v = a.getElement(i, []);
      out.push([M[0]*v[0]+M[4]*v[1]+M[8]*v[2]+M[12], M[1]*v[0]+M[5]*v[1]+M[9]*v[2]+M[13], M[2]*v[0]+M[6]*v[1]+M[10]*v[2]+M[14]]); }
  }
  return out;
};
const L = pts(left), R = pts(right).map(([x, y, z]) => [-x, y, z]);
// grid hash for nearest search
const cell = 0.01, H = new Map(), k = (x, y, z) => `${Math.floor(x / cell)},${Math.floor(y / cell)},${Math.floor(z / cell)}`;
for (const q of R) { const key = k(...q); if (!H.has(key)) H.set(key, []); H.get(key).push(q); }
let worst = 0;
for (const p of L) {
  let b = Infinity; const [i, j, l] = [0, 1, 2].map((a) => Math.floor(p[a] / cell));
  for (let a = -1; a <= 1; a++) for (let c = -1; c <= 1; c++) for (let e = -1; e <= 1; e++)
    for (const q of H.get(`${i + a},${j + c},${l + e}`) || []) b = Math.min(b, Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]));
  worst = Math.max(worst, b === Infinity ? cell * 1.7 : b);
}
console.log(`SYMMETRY ${JSON.stringify({ left: L.length, right: R.length, max_mm: +(worst * 1000).toFixed(3) })}`);
