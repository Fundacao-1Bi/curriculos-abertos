/** Bounded cache for reads from immutable editions. In-flight entries share the same read. */
export function queryCache<T>(capacity: number) {
  const entries = new Map<string, { result: Promise<T>; ready: boolean }>();

  return (key: string, load: () => Promise<T>) => {
    const cached = entries.get(key);
    if (cached) {
      entries.delete(key);
      entries.set(key, cached);
      return cached.result;
    }

    if (entries.size >= capacity) {
      const oldestReady = [...entries].find(([, entry]) => entry.ready);
      if (!oldestReady) return undefined;
      entries.delete(oldestReady[0]);
    }

    const entry = { result: load(), ready: false };
    entries.set(key, entry);
    entry.result.then(() => { entry.ready = true; }, () => { entries.delete(key); });
    return entry.result;
  };
}
