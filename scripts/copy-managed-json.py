"""Copy the exact managed Newtonsoft.Json runtime resolved for PBT."""
import json
import shutil
import sys
from pathlib import Path

assets = json.loads(Path("upstream/HarmonyProfiles/src/PBT.Client/obj/project.assets.json").read_text())
for target in assets["targets"].values():
    for name, info in target.items():
        if name.split("/")[0].lower() != "newtonsoft.json":
            continue
        library = assets["libraries"][name]["path"]
        for runtime in info.get("runtime", {}):
            if runtime.endswith("/Newtonsoft.Json.dll"):
                for folder in assets["packageFolders"]:
                    source = Path(folder) / library / runtime
                    if source.is_file():
                        shutil.copy2(source, Path(sys.argv[1]) / "Newtonsoft.Json.dll")
                        print("Copied managed JSON:", source)
                        sys.exit(0)
raise SystemExit("Managed Newtonsoft.Json runtime was not found in PBT assets")
