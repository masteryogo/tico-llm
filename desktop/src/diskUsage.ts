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
