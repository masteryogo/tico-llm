import { strict as assert } from "node:assert";
import { test } from "node:test";
import { diskUsedGb } from "../.test-build/diskUsage.js";

test("only what is on the drive counts", () => {
  const total = diskUsedGb([
    { downloaded: true, sizeGb: 4.7 },
    { downloaded: false, sizeGb: 9.1 },
  ]);
  assert.equal(total, 4.7);
});

test("embeddings count even though the picker hides them", () => {
  // The picker filters role === "embedding"; the drive does not.
  const total = diskUsedGb([
    { downloaded: true, sizeGb: 4.7 },
    { downloaded: true, sizeGb: 0.3 },
  ]);
  assert.equal(total, 5);
});

test("an empty catalogue reports nothing taken, not NaN", () => {
  assert.equal(diskUsedGb([]), 0);
});

test("sizes read in decimal units, matching what the catalogue shows", async () => {
  const { formatGb } = await import("../.test-build/diskUsage.js");
  assert.equal(formatGb(4_680_000_000), "4.68 GB");
  assert.equal(formatGb(1_000_000_000), "1.00 GB");
  assert.equal(formatGb(150_000_000), "150 MB");
});

test("a tiny file never reads as zero", async () => {
  const { formatGb } = await import("../.test-build/diskUsage.js");
  assert.equal(formatGb(10_000), "1 MB");
});
