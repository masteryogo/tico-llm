/**
 * Splitting the document list into the user's own files and indexed docsets.
 *
 * A single DevDocs set is thousands of documents - Node alone is over a
 * thousand pages - so listing them beside a handful of personal notes buries
 * the notes under a scroll of rows nobody reads one by one. They are also
 * managed as a set, not individually: the panel above the table installs and
 * removes whole docsets, which is the only granularity that makes sense.
 *
 * Kept out of api.ts so it can be tested without the Tauri runtime.
 */

/** Source prefix the daemon writes for DevDocs content. Mirrors devdocs.py. */
export const DEVDOCS_PREFIX = "devdocs:";

export function isDevDocsSource(source: string): boolean {
  return source.startsWith(DEVDOCS_PREFIX);
}

/** The docset slug of a `devdocs:<slug>:<path>` source, or null. */
export function docsetOf(source: string): string | null {
  if (!isDevDocsSource(source)) return null;
  const rest = source.slice(DEVDOCS_PREFIX.length);
  const slug = rest.split(":", 1)[0];
  return slug || null;
}

export type DocLike = { source: string };

export interface DocsetSplit<T extends DocLike> {
  /** Everything the user ingested themselves, in the order given. */
  own: T[];
  /** How many documents came from docsets. */
  docsetPages: number;
  /** How many distinct docsets those pages belong to. */
  docsetCount: number;
}

export function splitDocsets<T extends DocLike>(documents: T[]): DocsetSplit<T> {
  const own: T[] = [];
  const slugs = new Set<string>();
  let docsetPages = 0;

  for (const doc of documents) {
    const slug = docsetOf(doc.source);
    if (slug === null) {
      own.push(doc);
      continue;
    }
    docsetPages += 1;
    slugs.add(slug);
  }

  return { own, docsetPages, docsetCount: slugs.size };
}
