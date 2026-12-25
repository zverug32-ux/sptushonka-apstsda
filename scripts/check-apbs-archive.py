"""Verify the ZIP contains exactly the data bytes covered by the compiled manifest."""
import hashlib
import re
import sys
import zipfile
from pathlib import Path
manifest = Path("upstream/ProgressiveBotSystem/Constants/JsonFileHashes.cs").read_text()
entries = re.findall(r'\{\s*"([^"]+\.json)",\s*"([A-Fa-f0-9]{64})"\s*\}', manifest)
assert len(entries) == 44
with zipfile.ZipFile(sys.argv[1]) as archive:
    for name, digest in entries:
        actual = hashlib.sha256(archive.read("SPT_Runtime/user/mods/acidphantasm-progressivebotsystem/Data/" + name)).hexdigest()
        assert actual.upper() == digest.upper(), name
print(f"Verified {len(entries)} APBS data hashes in final archive.")
