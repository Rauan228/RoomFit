import manifest from "./asset-manifest.json" with { type: "json" };
import versions from "./asset-versions.json" with { type: "json" };
import type { Furniture, Point } from "./model";
import { photoAssetMetadata } from "./photo-assets";

export interface AssetPolygon {
  outer: Point[];
  holes: Point[][];
}
export interface AssetMetadata {
  asset_id: string;
  generation_version: string;
  name: string;
  category: string;
  catalog_category: string;
  type: string;
  resizing: "fixed" | "scalable" | "parametric";
  dimensions: { width_mm: number; depth_mm: number; height_mm: number };
  orientation: {
    front: "+Z";
    up: "+Y";
    pivot: "bottom_center";
    units: "meters";
  };
  installation: "floor" | "wall" | "ceiling";
  elevation_mm: number;
  clearance_mm: number;
  base_url: string;
  validation_status: "approved" | "rejected";
  assets: {
    model_3d: string;
    top_2d: string;
    technical_2d: string;
    preview: string;
    comparison: string;
  };
  top_frame_mm: { frame_width_mm: number; frame_depth_mm: number };
  footprints: {
    visual: AssetPolygon[];
    collision: AssetPolygon[];
    volumes: {
      min_height_mm: number;
      max_height_mm: number;
      footprints: AssetPolygon[];
    }[];
    technical_features: AssetPolygon[];
    clearance_zones: { kind: string; depth_mm: number; points: Point[] }[];
  };
  material_variants: {
    id: string;
    name: string;
    color: string;
    roughness: number;
    top_2d: string;
    top_128: string;
    top_256: string;
    /** catalog v2: WebP high-resolution top view (stock models ship a PNG) */
    top_1024?: string;
  }[];
  triangles: number;
  glb_bytes: number;
  license: string;
}
export const ASSET_MANIFEST = manifest as unknown as Record<
  string,
  AssetMetadata
>;
export const ASSET_VERSIONS = versions as unknown as Record<
  string,
  AssetMetadata
>;

export function assetById(
  id?: string,
  version?: string,
): AssetMetadata | undefined {
  if (!id) return;
  const asset = version
    ? ASSET_VERSIONS[`${id}@${version}`] ||
      (ASSET_MANIFEST[id]?.generation_version === version
        ? ASSET_MANIFEST[id]
        : undefined)
    : ASSET_MANIFEST[id];
  return asset?.validation_status === "approved" ? asset : undefined;
}
export function furnitureAsset(
  item: Pick<
    Furniture,
    | "catalogId"
    | "assetId"
    | "assetVersion"
    | "color"
    | "materialVariant"
    | "contour"
    | "photoAsset"
  >,
) {
  if (item.photoAsset) {
    const asset = photoAssetMetadata(
      item.photoAsset,
      "Своя мебель",
      "personal",
    );
    const canonical = asset.footprints.collision[0]?.outer;
    if (
      item.contour &&
      (!canonical ||
        item.contour.length !== canonical.length ||
        item.contour.some(
          (p, i) =>
            Math.abs(p.x - canonical[i].x) > 0.00001 ||
            Math.abs(p.y - canonical[i].y) > 0.00001,
        ))
    )
      return;
    return { asset, variant: asset.material_variants[0] };
  }
  const asset = assetById(item.assetId || item.catalogId, item.assetVersion);
  if (!asset) return;
  // A custom contour or a legacy arbitrary paint does not silently become a different model.
  if (item.contour) {
    const canonical = asset.footprints.collision[0]?.outer;
    if (
      !canonical ||
      item.contour.length !== canonical.length ||
      item.contour.some(
        (p, i) =>
          Math.abs(p.x - canonical[i].x) > 0.00001 ||
          Math.abs(p.y - canonical[i].y) > 0.00001,
      )
    )
      return;
  }
  const variant = item.materialVariant
    ? asset.material_variants.find((v) => v.id === item.materialVariant)
    : asset.material_variants.find(
        (v) => v.color.toLowerCase() === item.color.toLowerCase(),
      );
  return variant ? { asset, variant } : undefined;
}
export function assetCatalogFields(id: string) {
  const asset = assetById(id);
  return asset
    ? {
        assetId: id,
        assetVersion: asset.generation_version,
        materialVariant: "original",
        elevation: asset.elevation_mm,
        contour: asset.footprints.collision[0].outer,
        color: asset.material_variants[0].color,
        clearance: asset.clearance_mm,
        width: asset.dimensions.width_mm,
        depth: asset.dimensions.depth_mm,
        height: asset.dimensions.height_mm,
      }
    : {};
}

const contourMatches = (a: Point[], b?: Point[]) =>
  !!b &&
  a.length === b.length &&
  a.every(
    (p, index) =>
      Math.abs(p.x - b[index].x) < 0.00001 &&
      Math.abs(p.y - b[index].y) < 0.00001,
  );

/** Explicit, undoable upgrade. Private shapes and every placement/dimension remain intact. */
export function upgradeFurnitureAsset(item: Furniture): Furniture | undefined {
  if (item.photoAsset) return;
  const id = item.assetId || item.catalogId;
  const latest = assetById(id);
  if (!latest) return;
  if (item.assetVersion === latest.generation_version && furnitureAsset(item))
    return;
  const previous = assetById(id, item.assetVersion);
  if (item.contour) {
    const rectangle =
      item.contour.length === 4 &&
      new Set(item.contour.map((p) => `${p.x},${p.y}`)).size === 4 &&
      item.contour.every(
        (p) => (p.x === 0 || p.x === 1) && (p.y === 0 || p.y === 1),
      );
    const known = [
      latest,
      previous,
      ...Object.values(ASSET_VERSIONS).filter((v) => v.asset_id === id),
    ].some(
      (asset) =>
        asset &&
        contourMatches(item.contour!, asset.footprints.collision[0]?.outer),
    );
    if (!rectangle && !known) return;
  }
  const preferred =
    item.materialVariant ||
    previous?.material_variants.find(
      (v) => v.color.toLowerCase() === item.color.toLowerCase(),
    )?.id;
  const rgb = (color: string) =>
    [1, 3, 5].map((index) => parseInt(color.slice(index, index + 2), 16));
  const target = rgb(item.color);
  const finish =
    latest.material_variants.find((v) => v.id === preferred) ||
    [...latest.material_variants].sort((a, b) => {
      const distance = (color: string) =>
        rgb(color).reduce(
          (sum, value, index) => sum + (value - target[index]) ** 2,
          0,
        );
      return distance(a.color) - distance(b.color);
    })[0];
  // A model whose catalogue height changed meaning (e.g. a bed now measured to the
  // top of its headboard) would be squashed if an untouched default height were kept.
  // Only the exact old catalogue default is adapted; a height the user set is kept.
  const defaultHeight =
    previous &&
    previous.dimensions.height_mm !== latest.dimensions.height_mm &&
    Math.abs(item.height - previous.dimensions.height_mm) < 0.5;
  return {
    ...item,
    height: defaultHeight ? latest.dimensions.height_mm : item.height,
    assetId: latest.asset_id,
    assetVersion: latest.generation_version,
    materialVariant: finish.id,
    color: finish.color,
    contour: latest.footprints.collision[0].outer,
  };
}
