# SPT 5.0.0 compatibility overlay

This repository contains patch overlays for three existing SPT mods. It does not mirror their full upstream source trees; the GitHub Actions workflow checks out the pinned upstream revisions, applies the port patches, builds all projects against SPT 5.0 packages, and uploads a combined installable artifact.

## Mods

- **Harmony Profiles / PBT** — server and IL2CPP client.
- **Acid's Bot Placement System (ABPS)** — server and IL2CPP client.
- **Acid's Progressive Bot System (APBS)** — server.

## Build

Open the **Actions** tab and run **SPT 5.0.0 build**, or push a change to `main`. A successful run publishes the `spt-5.0.0-mods` artifact containing the three mods in their SPT folder layout.

The build is not considered game-tested until the artifact is installed in a clean SPT 5.0.0 instance and the server/client logs are checked.

See [UPSTREAMS.md](UPSTREAMS.md) for the exact source revisions and [patches/](patches/) for the compatibility changes.

## SPT 5.0 port status

SPT 5.0.0 removed the server `RaidTimeAdjustmentService` and `RaidChanges` model. The build excludes ABPS's two legacy hooks targeting that service; its ordinary map wave generation and late-scav generation helpers remain in source. The [official SPT 5.0 server migration guide](https://wiki.sp-tushonka.com/modding/SPT_50_Modding/Porting_Server_Mods_41_to_50) confirms that stock scav raids now run their full length. The removed hooks are therefore unnecessary for stock SPT 5.0; interoperability with mods that reintroduce shortened scav raids is not yet implemented. In-game feature parity still needs testing. All five compilation steps run independently after patch application to expose remaining errors; packaging requires all five to succeed.
