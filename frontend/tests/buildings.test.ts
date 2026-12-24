import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { findBuilding } from '../src/buildings';
import { contains, roofArea } from '../src/roofGeometry';

// Recorded from OpenFreeMap; © OpenMapTiles, data from OpenStreetMap (ODbL).
const TILE = readFileSync(new URL('./fixtures/buildings-archanes.pbf', import.meta.url));
const TILES_URL = 'https://tiles.openfreemap.org/planet/v1/{z}/{x}/{y}.pbf';
const ON_A_HOUSE = { latitude: 35.23674, longitude: 25.15885 };

function serve(tile: () => Response) {
  const fetch = vi.fn<(url: string) => Promise<Response>>((url) =>
    Promise.resolve(url.endsWith('/planet') ? Response.json({ tiles: [TILES_URL] }) : tile()),
  );
  vi.stubGlobal('fetch', fetch);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

describe('findBuilding', () => {
  it('returns the building under the point', async () => {
    const fetch = serve(() => new Response(TILE));

    const building = await findBuilding(ON_A_HOUSE);

    expect(fetch.mock.calls[1]![0]).toBe(
      'https://tiles.openfreemap.org/planet/v1/14/9337/6476.pbf',
    );
    expect(contains(building!, ON_A_HOUSE)).toBe(true);
    expect(roofArea(building!)).toBeCloseTo(110.4, 0);
    // The outline is not closed: the first corner is not repeated at the end.
    expect(building![0]!.at(-1)).not.toEqual(building![0]![0]);
  });

  it('returns nothing next to a building', async () => {
    serve(() => new Response(TILE));
    expect(await findBuilding({ latitude: 35.2279, longitude: 25.1465 })).toBeNull();
  });

  it('returns nothing where the map has no data at all', async () => {
    serve(() => new Response(new Uint8Array()));
    expect(await findBuilding(ON_A_HOUSE)).toBeNull();
  });

  it.each([
    ['refuses', () => new Response('', { status: 503 })],
    ['sends nonsense', () => new Response('<html>Sorry</html>')],
    [
      'is out of reach',
      () => {
        throw new TypeError('Failed to fetch');
      },
    ],
  ])('points to the other ways when the service %s', async (_, reply) => {
    serve(reply);
    await expect(findBuilding(ON_A_HOUSE)).rejects.toThrow(/could not be loaded.*draw/i);
  });
});
