/** The part of a catalogue entry that decides whether it costs disk. */
export type DiskEntry = {
  downloaded: boolean;
  sizeGb: number;
};

/**
 * How much of the drive this product has actually taken.
 *
 * Embedding models count even though the model picker hides them: they sit on
 * the same drive, and a footer that under-reports is worse than one that
 * reports nothing, because the user will trust the number and then wonder
 * where the gigabytes went.
 *
 * What is merely *offered* by the catalogue never counts. The figure answers
 * "what have I already paid", not "what could I spend".
 */
export function diskUsedGb(entries: DiskEntry[]): number {
  return entries
    .filter((e) => e.downloaded)
    .reduce((sum, e) => sum + e.sizeGb, 0);
}

/**
 * A byte count as a person reads it: gigabytes with two decimals from 1 GB up,
 * whole megabytes below.
 *
 * Decimal units (1 GB = 10^9 bytes), matching the sizes the catalogue and the
 * model hosts publish. Mixing in binary gibibytes would make a 4.68 GB model
 * show as 4.36 on disk, and the two numbers would look like a disagreement.
 */
export function formatGb(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(2)} GB`;
  return `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}
