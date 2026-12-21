import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, waitForServer } from '../src/api';

const awake = () => Response.json({ status: 'ok' });
const loadingPage = () => new Response('<html>Service waking up</html>', { status: 200 });

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('navigator', { onLine: true });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('waitForServer', () => {
  it('says nothing when the server is awake', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(awake()));
    const onWaking = vi.fn();

    await waitForServer(onWaking);

    expect(onWaking).not.toHaveBeenCalled();
  });

  it('keeps asking while the host shows its own loading page', async () => {
    const replies = [loadingPage(), new Response('', { status: 503 }), awake()];
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(replies.shift())),
    );
    const onWaking = vi.fn();

    const done = waitForServer(onWaking);
    await vi.advanceTimersByTimeAsync(10_000);
    await done;

    expect(onWaking).toHaveBeenCalledOnce();
    expect(replies).toHaveLength(0);
  });

  it('explains the wait when the first answer is slow', async () => {
    let answer: (response: Response) => void = () => {};
    vi.stubGlobal('fetch', () => new Promise((resolve) => (answer = resolve)));
    const onWaking = vi.fn();

    const done = waitForServer(onWaking);
    await vi.advanceTimersByTimeAsync(1_000);
    expect(onWaking).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(3_000);
    expect(onWaking).toHaveBeenCalledOnce();
    answer(awake());

    await done;
  });

  it('gives up after two minutes', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(loadingPage()));

    const done = expect(waitForServer(() => {})).rejects.toThrow(/did not start/);
    await vi.advanceTimersByTimeAsync(130_000);

    await done;
  });

  it('tells an offline user at once', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')));

    const done = waitForServer(() => {});

    await expect(done).rejects.toThrow(ApiError);
    await expect(done).rejects.toThrow(/offline/);
  });
});
