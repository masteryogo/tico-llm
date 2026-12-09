"""Pin every catalogued model to an exact commit and an exact file digest.

Why this exists
---------------
``ModelSpec.download_url`` interpolates ``hf_revision`` into HuggingFace's
``/resolve/`` path. Left at ``main``, that is a *moving* pointer: the repository
can publish recompiled weights tomorrow and the same URL will quietly serve
different bytes.

So the two fields are pinned together, and only together. Pinning ``sha256``
while ``hf_revision`` stays on ``main`` would turn any legitimate upstream
update into a hard download failure for every user; pinning ``hf_revision``
alone would leave the catalog trusting whatever digest HuggingFace advertises
at download time. Pinned as a pair, the revision names the commit the digest
was taken from, so the bytes cannot change underneath us.

No weights are downloaded. HuggingFace stores GGUF files in Git LFS, and an LFS
pointer's ``oid`` *is* the SHA-256 of the file it stands for, so the tree API
yields the digest directly. That is the same source the runtime already falls
back to today; what changes is *when* it is recorded. Written into this
repository, the digest sits in a public, dated commit, and a later substitution
at the origin becomes a refused download instead of a silent acceptance.

Usage::

    python scripts/sync_model_digests.py            # rewrite catalog.py
    python scripts/sync_model_digests.py --check    # CI: fail if stale

Updating a model is therefore a deliberate act: run this, read the diff.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tico_llm.core.catalog import CATALOG  # noqa: E402

CATALOG_PATH = Path(__file__).resolve().parent.parent / "tico_llm" / "core" / "catalog.py"
API = "https://huggingface.co/api/models"
TIMEOUT = 30


def _get_json(url: str) -> Any:
    import json

    req = urllib.request.Request(url, headers={"User-Agent": "tico-llm-digest-sync"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 - fixed host
        return json.load(resp)


def resolve(repo: str, filename: str) -> tuple[str, str]:
    """Return ``(commit_sha, file_sha256)`` for ``filename`` at the repo's head.

    The commit is read first so the digest is taken *at that commit* rather than
    at whatever ``main`` happens to point to a moment later.
    """
    commit = _get_json(f"{API}/{repo}")["sha"]
    tree = _get_json(f"{API}/{repo}/tree/{commit}?recursive=true")

    for entry in tree:
        if entry.get("path") != filename:
            continue
        oid = (entry.get("lfs") or {}).get("oid")
        if not oid:
            raise RuntimeError(
                f"{repo}/{filename} is not an LFS file, so no digest is published. "
                "Download it and compute the SHA-256 by hand."
            )
        return commit, oid

    raise RuntimeError(f"{repo} has no file named {filename} at commit {commit}")


def rewrite(source: str, model_id: str, commit: str, digest: str) -> str:
    """Set ``hf_revision`` and ``sha256`` on one ``ModelSpec`` block.

    The block is located by its ``id=`` line and bounded by the next ``id=`` or
    the end of the list, so neighbouring entries can never be touched.
    """
    start = source.index(f'id="{model_id}"')
    nxt = source.find('        id="', start + 1)
    end = nxt if nxt != -1 else source.index("\n]", start)
    block = source[start:end]

    for field, value in (("hf_revision", commit), ("sha256", digest)):
        line = f'        {field}="{value}",\n'
        existing = re.search(rf'^        {field}=.*\n', block, re.M)
        if existing:
            block = block[: existing.start()] + line + block[existing.end() :]
        else:
            # Append just before the block's closing paren, keeping its indent.
            close = block.rindex("    ),")
            block = block[:close] + line + block[close:]

    return source[:start] + block + source[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if the catalog is stale; write nothing",
    )
    args = parser.parse_args()

    source = CATALOG_PATH.read_text(encoding="utf-8")
    updated = source
    stale: list[str] = []

    # Resolve everything first. A half-pinned catalog is worse than an unpinned
    # one, because the mismatch only surfaces on a user's machine mid-download.
    for model in CATALOG:
        try:
            commit, digest = resolve(model.hf_repo, model.hf_filename)
        except (urllib.error.URLError, RuntimeError, KeyError) as exc:
            print(f"FALHOU  {model.id}: {exc}", file=sys.stderr)
            return 1

        if model.hf_revision != commit or model.sha256 != digest:
            stale.append(model.id)
        print(f"  {model.id:28s} {commit[:12]}  {digest[:16]}...")
        updated = rewrite(updated, model.id, commit, digest)

    if not stale:
        print("\nCatalogo ja esta fixado e atualizado.")
        return 0

    if args.check:
        print(f"\nDesatualizado: {', '.join(stale)}", file=sys.stderr)
        print("Rode: python scripts/sync_model_digests.py", file=sys.stderr)
        return 1

    CATALOG_PATH.write_text(updated, encoding="utf-8")
    print(f"\nAtualizado ({len(stale)}): {', '.join(stale)}")
    print("Revise o diff antes de commitar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
