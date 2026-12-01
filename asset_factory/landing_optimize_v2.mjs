// Web optimisation of RoomFit GLBs for the landing page, pack v2 (see landing/public/models/README.md).
//
//   node landing_optimize_v2.mjs <in.glb> <out.glb> <mid.glb> [--join] [--max-tris N] [--albedo 1024] [--detail 512] [--max-drift 0.002]
//
// v2 additions to landing_optimize.mjs: tiling UVs are remapped to 0..1 per material with
// KHR_texture_transform (so TEXCOORD_0 can be quantised), --keep-nodes skips POSITION quantisation
// (which would rewrite node translation/scale and break animated nodes: tape, hook, leaf, curtains), TEXCOORD_0 is dropped from
// primitives whose material has no texture, and the bounds-drift limit is configurable.
//
// Explicit gltf-transform steps instead of `optimize`, so materials are never merged
// or renamed and their extras (`slot: "primary"` used for material variants) survive.
// <mid.glb> is the same document without meshopt (WebP textures only); Blender reads it
// to render the top view and to measure the final geometry.
import { NodeIO, PropertyType } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression, KHRTextureTransform } from '@gltf-transform/extensions';
import { dedup, weld, simplify, join, flatten, prune, textureCompress, reorder, quantize, getBounds } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder, MeshoptSimplifier } from 'meshoptimizer';
import sharp from 'sharp';
import { readFileSync } from 'node:fs';

const args = process.argv.slice(2);
const [input, output, mid] = args;
const opt = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback);
const maxTris = Number(opt('--max-tris', 0));
const albedo = Number(opt('--albedo', 512));
const detail = Number(opt('--detail', 256));
const quality = Number(opt('--quality', 82));
const maxDrift = Number(opt('--max-drift', 0.002));

await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready, MeshoptSimplifier.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.encoder': MeshoptEncoder,
  'meshopt.decoder': MeshoptDecoder,
});

const triangles = (doc) => {
  let n = 0;
  for (const mesh of doc.getRoot().listMeshes())
    for (const prim of mesh.listPrimitives()) {
      if (prim.getMode() !== 4) continue;
      const idx = prim.getIndices();
      n += (idx ? idx.getCount() : prim.getAttribute('POSITION').getCount()) / 3;
    }
  return n;
};

const doc = await io.read(input);
const extrasBefore = doc.getRoot().listMaterials().map((m) => [m.getName(), JSON.stringify(m.getExtras())]);
const boundsBefore = getBounds(doc.getRoot().listScenes()[0]);

await doc.transform(
  // Materials are deliberately excluded from dedup: identical-looking materials keep their slots.
  dedup({ propertyTypes: [PropertyType.ACCESSOR, PropertyType.MESH, PropertyType.TEXTURE] }),
  weld(),
);
if (args.includes('--join')) await doc.transform(flatten(), join({ keepNamed: false }), weld());
const linesFile = opt('--add-lines', '');
if (linesFile) {
  // Quad edges as a LINES primitive (Blender's exporter drops loose edges).
  const data = JSON.parse(readFileSync(linesFile, 'utf8'));
  const buffer = doc.getRoot().listBuffers()[0];
  const material = doc.getRoot().listMaterials().find((m) => m.getName() === data.material) || null;
  const pos = doc.createAccessor().setType('VEC3').setArray(new Float32Array(data.positions)).setBuffer(buffer);
  const idx = doc.createAccessor().setType('SCALAR').setArray(data.positions.length / 3 > 65535 ? new Uint32Array(data.edges) : new Uint16Array(data.edges)).setBuffer(buffer);
  const prim = doc.createPrimitive().setMode(1).setAttribute('POSITION', pos).setIndices(idx).setMaterial(material);
  const node = doc.createNode(data.node).setMesh(doc.createMesh(data.node).addPrimitive(prim));
  const scene = doc.getRoot().listScenes()[0];
  const parent = scene.listChildren().find((n) => n.listChildren().length) || null;
  if (parent) parent.addChild(node); else scene.addChild(node);
}
if (maxTris && triangles(doc) > maxTris) {
  // Iteratively lower the ratio; the error bound keeps silhouettes intact.
  let ratio = maxTris / triangles(doc);
  for (let i = 0; i < 4 && triangles(doc) > maxTris; i++) {
    await doc.transform(simplify({ simplifier: MeshoptSimplifier, ratio: Math.min(1, ratio), error: 0.0015 + i * 0.0015, lockBorder: true }));
    ratio *= 0.85;
  }
}
await doc.transform(
  textureCompress({ encoder: sharp, targetFormat: 'webp', quality, slots: /^baseColorTexture$/, resize: [albedo, albedo] }),
  textureCompress({ encoder: sharp, targetFormat: 'webp', quality: quality - 4, slots: /^(?!baseColorTexture$).*/, resize: [detail, detail] }),
  prune({ keepExtras: true, keepLeaves: true }),
);
// Tiling UVs -> 0..1 + KHR_texture_transform; drop UVs where no texture samples them.
{
  const tt = doc.createExtension(KHRTextureTransform);
  const infosOf = (m) => [m.getBaseColorTextureInfo(), m.getNormalTextureInfo(), m.getMetallicRoughnessTextureInfo(), m.getOcclusionTextureInfo(), m.getEmissiveTextureInfo()]
    .filter((ti, k) => ti && [m.getBaseColorTexture(), m.getNormalTexture(), m.getMetallicRoughnessTexture(), m.getOcclusionTexture(), m.getEmissiveTexture()][k]);
  const byMat = new Map();
  for (const mesh of doc.getRoot().listMeshes())
    for (const prim of mesh.listPrimitives()) {
      const uv = prim.getAttribute('TEXCOORD_0');
      if (!uv) continue;
      const m = prim.getMaterial();
      if (!m || infosOf(m).length === 0) { prim.setAttribute('TEXCOORD_0', null); continue; }
      if (!byMat.has(m)) byMat.set(m, new Set());
      byMat.get(m).add(uv);
    }
  const owners = new Map();
  for (const [m, accs] of byMat) for (const a of accs) owners.set(a, (owners.get(a) || new Set()).add(m));
  for (const [m, accs] of byMat) {
    if ([...accs].some((a) => owners.get(a).size > 1)) continue;   // shared accessor: leave as is
    let lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
    for (const a of accs) {
      const arr = a.getArray();
      for (let i = 0; i < arr.length; i += 2) for (let k = 0; k < 2; k++) { lo[k] = Math.min(lo[k], arr[i + k]); hi[k] = Math.max(hi[k], arr[i + k]); }
    }
    if (lo[0] >= 0 && lo[1] >= 0 && hi[0] <= 1 && hi[1] <= 1) continue;
    if (infosOf(m).some((ti) => ti.getExtension('KHR_texture_transform'))) continue;
    const off = [Math.floor(lo[0]), Math.floor(lo[1])];
    const sc = [Math.max(1e-6, hi[0] - off[0]), Math.max(1e-6, hi[1] - off[1])];
    for (const a of accs) {
      const arr = a.getArray().slice();
      for (let i = 0; i < arr.length; i += 2) { arr[i] = (arr[i] - off[0]) / sc[0]; arr[i + 1] = (arr[i + 1] - off[1]) / sc[1]; }
      a.setArray(arr);
    }
    for (const ti of infosOf(m)) ti.setExtension('KHR_texture_transform', tt.createTransform().setOffset(off).setScale(sc));
  }
}
await doc.transform(prune({ keepExtras: true, keepLeaves: true }));
await io.write(mid, doc);

await doc.transform(reorder({ encoder: MeshoptEncoder, target: 'size' }), quantize({ pattern: args.includes('--keep-nodes') ? /^(NORMAL|TEXCOORD_0)$/ : /^(POSITION|NORMAL|TEXCOORD_0)$/, quantizePosition: 14, quantizeNormal: 10, quantizeTexcoord: 14 }));
doc.createExtension(EXTMeshoptCompression).setRequired(true).setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.FILTER });
await io.write(output, doc);

// Self-check: re-read the compressed file and compare materials, extras and bounds.
const check = await io.read(output);
const extrasAfter = check.getRoot().listMaterials().map((m) => [m.getName(), JSON.stringify(m.getExtras())]);
const boundsAfter = getBounds(check.getRoot().listScenes()[0]);
const lost = extrasBefore.filter(([n, e]) => !extrasAfter.some(([n2, e2]) => n2 === n && e2 === e));
const drift = Math.max(...[0, 1, 2].flatMap((i) => [Math.abs(boundsAfter.min[i] - boundsBefore.min[i]), Math.abs(boundsAfter.max[i] - boundsBefore.max[i])]));
const result = {
  tris: triangles(check),
  materials: extrasAfter.map(([n, e]) => ({ name: n, extras: JSON.parse(e) })),
  nodes: check.getRoot().listNodes().map((n) => n.getName()).filter(Boolean),
  min: boundsAfter.min,
  max: boundsAfter.max,
  bounds_drift_m: drift,
};
console.log('LANDING_OPT ' + JSON.stringify(result));
if (lost.length) {
  console.error('Material extras lost: ' + JSON.stringify(lost));
  process.exit(2);
}
if (drift > maxDrift) {
  console.error('Bounds drift too large: ' + drift);
  process.exit(3);
}
