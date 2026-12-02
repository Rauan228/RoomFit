// Catalog v2 -> platform: re-centre a catalog GLB on the platform pivot and write two copies.
//
//   node platform_decode.mjs <source.glb> <web.glb> <plain.glb> <report.json>
//
// <web.glb>   meshopt-compressed model served to the editor (pivot = bottom centre of the bounds).
// <plain.glb> the same document without meshopt or quantisation, read by Blender and by
//             asset_factory/validation.py (which parses raw float accessors).
// Ceiling and wall items are authored with a top-centre / back-face pivot; the platform
// stores every asset on its bottom-centre footprint pivot and lifts it with `elevation`.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions';
import { dequantize, getBounds } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import { writeFileSync } from 'node:fs';

const [input, web, plain, reportPath] = process.argv.slice(2).filter((a) => !a.startsWith("--"));
await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.encoder': MeshoptEncoder,
  'meshopt.decoder': MeshoptDecoder,
});

const doc = await io.read(input);
const root = doc.getRoot();
const scene = root.getDefaultScene() || root.listScenes()[0];
const { min, max } = getBounds(scene);
// --mirror: the other-hand copy of a one-sided corner piece (X flipped about the pivot)
const mirror = process.argv.includes('--mirror');
const offset = [(mirror ? 1 : -1) * (min[0] + max[0]) / 2, -min[1], -(min[2] + max[2]) / 2];
if (mirror || offset.some((v) => Math.abs(v) > 1e-6)) {
  const pivot = doc.createNode('platform_pivot').setTranslation(offset).setScale([mirror ? -1 : 1, 1, 1]);
  for (const child of scene.listChildren()) {
    scene.removeChild(child);
    pivot.addChild(child);
  }
  scene.addChild(pivot);
}
const primary = root.listMaterials().find((m) => m.getExtras()?.slot === 'primary');
writeFileSync(
  reportPath,
  JSON.stringify({
    offset_m: offset,
    size_m: [max[0] - min[0], max[1] - min[1], max[2] - min[2]],
    primary: primary ? { name: primary.getName(), factor: primary.getBaseColorFactor(), textured: !!primary.getBaseColorTexture() } : null,
  }),
);
// the compressed copy keeps the source's encoding; only the pivot node is new
await io.write(web, doc);
await doc.transform(dequantize());
for (const ext of root.listExtensionsUsed())
  if (ext instanceof EXTMeshoptCompression || ext instanceof KHRMeshQuantization) ext.dispose();
await io.write(plain, doc);
