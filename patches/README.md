The ten numbered `.b64` files are consecutive chunks of one base64-encoded gzip/tar archive. The build workflow concatenates them in numeric order, decodes the archive, and applies the three unified diffs to the pinned upstream source revisions.

Do not edit an individual chunk. Regenerate the archive from the corresponding source diff, then replace all ten chunks together.
