/** Shared UI formatting helpers. */

export function formatSimilarityPct(similarity: number | null | undefined): number {
  return Math.round((similarity ?? 0) * 100);
}
