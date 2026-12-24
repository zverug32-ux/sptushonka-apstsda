The canonical patch archive is split across `chunks-v3/00.b64` through `chunks-v3/33.b64`. The build workflow concatenates them in lexical order, decodes the gzip/tar archive, and applies the three unified diffs to the pinned upstream source revisions.

All 34 chunk contents were checked against their local Git blob hashes. Do not edit an individual chunk. Regenerate the archive from the corresponding source diffs, split it into consecutive 1,000-character chunks, then replace the complete numbered sequence together.
