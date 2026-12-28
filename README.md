# ABPS standalone for SPT 5.0.0

This overlay builds Acid's Bot Placement System (ABPS) server and IL2CPP client only. It does not build, modify or bundle Acid's Progressive Bot System (APBS), PBT/Harmony Profiles or Bot Callsigns. Install the official SPT 5.0-compatible APBS independently if desired. Historic overlay archives are retained to preserve the original ABPS port.

## Raid behavior

- PMC: normal full map duration, initial PMC population from ABPS map limits and ordinary PMC reinforcement waves (enabled by default).
- Player scav: randomized late entry, normally 18–40% of the original map duration remaining (rounded to whole minutes, biased toward the lower end). Zero to two PMC survivors by default, individually spawned, and no new PMC waves.
- Other bosses and allowed scav spawns are retained/adapted to the shortened raid. Unsupported locations and PMC raids are not modified by the late-entry patch. This simulates survivors, not a fully simulated preceding raid.

The new configuration is part of the ABPS server's `config.json`:

```json
{
  "lateScavRaid": {
    "enable": true,
    "minRemainingFraction": 0.18,
    "maxRemainingFraction": 0.40,
    "minRemainingPmcs": 0,
    "maxRemainingPmcs": 2
  }
}
```

This is a fragment, not a complete config. On first migration from an old ABPS config without the new section, standard PMC waves are enabled. All other existing normal PMC settings are preserved. Maps excluded by existing ABPS settings (e.g. Labyrinth) remain excluded.

## Build and installation

Run the **ABPS standalone SPT 5.0.0 build** workflow. A successful build publishes the `abps-spt-5.0.0` artifact containing `abps-spt-5.0.0.zip`.

Back up your SPT profile and ABPS config. Remove the old PBT server and client plugin folders if installed; the new archive does not remove existing files. Use the official APBS release separately instead of the old patched APBS package. Extract this archive into the SPT root (replace existing ABPS files).

The smoke test checks the SPT server patch registration, timer/count bounds, side detection and hostility initialization. A successful CI run is not proof of game behavior: verify the client timer, actual spawned bot count, and consecutive PMC/scav/PMC raids in-game.
