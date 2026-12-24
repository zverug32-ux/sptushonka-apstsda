The canonical patch archive is split across `chunks/00.b64` through `chunks/27.b64`. The build workflow concatenates them in lexical order, decodes the gzip/tar archive, and applies the three unified diffs to the pinned upstream source revisions.

All 28 chunk contents were checked against their local source hashes. Do not edit an individual chunk. Regenerate the archive from the corresponding source diffs, split it into consecutive 1,000-character chunks, then replace the complete numbered sequence together.
