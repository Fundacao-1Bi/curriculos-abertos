import { batchLearnings, LIMITS } from '@/domain/service';
import type { Learning } from '@/shared/contracts';

/** Resolve only links on the current page, within the same public edition. */
export async function linkedLearnings(ids: string[], publication: string) {
  const unique = [...new Set(ids)];
  const items = new Map<string, Learning>();
  for (let start = 0; start < unique.length; start += LIMITS.batch) {
    const batch = await batchLearnings(unique.slice(start, start + LIMITS.batch), { publication });
    for (const entry of batch.data) {
      if (entry.item) items.set(entry.item.id, entry.item);
    }
  }
  return items;
}
