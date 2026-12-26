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

SPT 5.0.0 removed the server `RaidTimeAdjustmentService` and `RaidChanges` model. The build excludes ABPS's two obsolete hooks and installs a replacement postfix on `LocationLifecycleService.StartLocalRaidAsync`. It applies per-map late-entry timing to player-Scav raids only: keeps the full map raid duration and shifts `UnixDateTime` back by the simulated elapsed time (the SPT 5 client derives `GameTimer` from the raid start timestamp), shifts train-extract windows and bot-spawn timers, regenerates the remaining PMC population from the time left, and builds late-start Scav waves (with native-wave filtering as a fallback for maps not covered by ABPS). PMC raids are unchanged. The build smoke-tests the new Harmony target and postfix signature. This restores the timing and bot-population behavior; the old dynamic/static loot reduction and survived-time compensation are not included. In-game feature parity still needs testing. All compilation steps run independently after patch application to expose remaining errors; packaging requires all to succeed.
