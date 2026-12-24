/**
 * Looks up building outlines in OpenFreeMap's map tiles, which are made from OpenStreetMap.
 * A tile covers about 2 km, so the service never learns which building was picked. Tiles
 * have a dated address and never change, so the browser's own cache keeps them.
 */

import { VectorTile } from '@mapbox/vector-tile';
import { PbfReader } from 'pbf';
import { ApiError } from './api';
import { contains, roofArea, type Outline, type Point } from './roofGeometry';

const TILES_URL = 'https://tiles.openfreemap.org/planet';
const ZOOM = 14;
const TIMEOUT_MS = 10_000;
/** Tiles include this much of their neighbours, as a share of their width. */
const MARGIN = 64 / 4096;

/** Returns null when no building is mapped at this point. */
export async function findBuilding(point: Point): Promise<Outline | null> {
  const place = tilePosition(point);
  const x = Math.floor(place.x);
  const y = Math.floor(place.y);
  let buildings: Outline[];
  try {
    const { tiles } = (await (await get(TILES_URL)).json()) as { tiles: string[] };
    const url = tiles[0]!.replace('{z}', `${ZOOM}`).replace('{x}', `${x}`).replace('{y}', `${y}`);
    buildings = readBuildings(await (await get(url)).arrayBuffer(), x, y);
  } catch (error) {
    console.error(error);
    throw new ApiError(
      'Building outlines could not be loaded. Draw the roof instead, or fill in the fields below.',
    );
  }
  const found = buildings
    .filter((outline) => contains(outline, point))
    // Where outlines overlap, the smallest is the most specific.
    .sort((a, b) => roofArea(a) - roofArea(b))[0];
  if (found?.[0]!.some((corner) => isCutOff(corner, x, y))) {
    throw new ApiError('Only part of this building could be loaded. Draw the roof instead.');
  }
  return found ?? null;
}

async function get(url: string): Promise<Response> {
  const response = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response;
}

/** Position in tiles, counted from the top left of the world map. */
function tilePosition({ latitude, longitude }: Point): { x: number; y: number } {
  const count = 2 ** ZOOM;
  const north = Math.asinh(Math.tan((latitude * Math.PI) / 180)) / Math.PI;
  return { x: ((longitude + 180) / 360) * count, y: ((1 - north) / 2) * count };
}

function isCutOff(corner: Point, x: number, y: number): boolean {
  const place = tilePosition(corner);
  // Slightly inside the margin, because the corners were rounded on the way.
  const limit = 0.5 + MARGIN * 0.99;
  return Math.abs(place.x - x - 0.5) >= limit || Math.abs(place.y - y - 0.5) >= limit;
}

function readBuildings(tile: ArrayBuffer, x: number, y: number): Outline[] {
  const layer = new VectorTile(new PbfReader(tile)).layers.building;
  if (!layer) return [];
  return Array.from({ length: layer.length }, (_, i) => {
    const { geometry } = layer.feature(i).toGeoJSON(x, y, ZOOM);
    if (geometry.type === 'Polygon') return [geometry.coordinates];
    return geometry.type === 'MultiPolygon' ? geometry.coordinates : [];
  })
    .flat()
    .map((polygon) =>
      polygon.map((ring) =>
        ring
          .slice(0, -1)
          .map(([longitude, latitude]) => ({ latitude: latitude!, longitude: longitude! })),
      ),
    );
}
