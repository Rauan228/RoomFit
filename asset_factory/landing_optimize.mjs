// Web optimisation of RoomFit GLBs for the landing page (see landing/public/models/README.md).
//
//   node landing_optimize.mjs <in.glb> <out.glb> <mid.glb> [--join] [--max-tris N] [--albedo 512] [--detail 256]
//
// Explicit gltf-transform steps instead of `optimize`, so materials are never merged
// or renamed and their extras (`slot: "primary"` used for material variants) survive.
// <mid.glb> is the same document without meshopt (WebP textures only); Blender reads it
// to render the top view and to measure the final geometry.
import { NodeIO, PropertyType } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression } from '@gltf-transform/extensions';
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
await io.write(mid, doc);

await doc.transform(reorder({ encoder: MeshoptEncoder, target: 'size' }), quantize({ pattern: /^(POSITION|NORMAL|TEXCOORD_0)$/, quantizePosition: 14, quantizeNormal: 10, quantizeTexcoord: 12 }));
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
if (drift > 0.002) {
  console.error('Bounds drift too large: ' + drift);
  process.exit(3);
}
