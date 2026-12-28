# ABPS V5 + PBT + Bot Callsigns for SPT 5.0.0

This overlay builds ABPS V5, the previously ported PBT/Harmony Profiles 2.0.1 and Bot Callsigns 3.0.0 from its SPT-5.0 branch. It does not build, modify or bundle Acid's Progressive Bot System (APBS). Install the official SPT 5.0-compatible APBS independently; PBT requires the compatible APBS API and metadata. Historic overlay archives are retained to preserve the original ABPS port.

## Raid behavior

- PMC: normal full map duration, one initial PMC population filling the map's maximum player capacity (MaxPlayers minus the human PMC; configured ABPS maximum is a fallback). No PMC reinforcement waves.
- Player scav: randomized late entry, normally 18–40% of the original map duration remaining (rounded to whole minutes, biased toward the lower end). Adaptive PMC survivors: each original PMC slot has a survival probability increasing from 4% at 18% remaining time to 20.5% at 40%. The result is capped at the smaller of four and 25% of map capacity rounded up. Survivors are individually spawned; no new PMC waves.
- Other bosses and allowed scav spawns are retained/adapted to the shortened raid. Unsupported locations and PMC raids are not modified by the late-entry patch. This simulates survivors, not a fully simulated preceding raid.

The new configuration is part of the ABPS server's `config.json`:

```json
{
  "lateScavRaid": {
    "enable": true,
    "minRemainingFraction": 0.18,
    "maxRemainingFraction": 0.40,
    "minRemainingPmcs": 0,
    "maxRemainingPmcs": 4,
    "survivorCapFraction": 0.25
  }
}
```

This is a fragment, not a complete config. Upgrading the legacy stock 0–2 range to the adaptive defaults raises its cap to four once; other custom ranges are kept. Map capacity comes from the actual server map, using the configured ABPS maximum only if unavailable. The probability curve is a gameplay heuristic, not online raid telemetry. PMC reinforcement waves are disabled in defaults, normalized in old configs at startup, and never generated even if the old flag is re-enabled. The starting PMC switch and grouping settings remain available. Ordinary scav spawning is unchanged for PMC raids. Maps excluded by existing ABPS settings (e.g. Labyrinth) remain excluded.

## Build and installation

Run the **ABPS V5 + PBT + Bot Callsigns for SPT 5.0.0** workflow. A successful build publishes the `abps-pbt-callsigns-spt-5.0.0` artifact containing `abps-pbt-callsigns-spt-5.0.0.zip`.

Back up your SPT profile and ABPS config. Replace the previous ABPS and PBT DLLs and Bot Callsigns name data; keep existing config and profile data backed up. Use the official APBS release separately instead of the old patched APBS package. Extract this archive into the SPT root (replace existing mod files).

The smoke test checks the SPT server patch registration, timer/count bounds, adaptive population monotonicity, maximum starting PMC count, side detection and hostility initialization. A successful CI run is not proof of game behavior: verify the client timer, actual spawned bot count, and consecutive PMC/scav/PMC raids in-game.

## Runtime troubleshooting (v3)

The client now asks the ABPS server for a shared raid plan and applies the duration at TarkovApplication.LocalGameSessionTime, then limits the cached PMC wave list and ABPS PMC spawning path. Both the server and client DLLs must be replaced. Look for `[ABPS raid v3]` in the server console and BepInEx/LogOutput.log. For a scav raid, expect client side detection, a plan request, client timer application and a wave count. Missing logs or a failed plan request mean the new runtime path has not been applied; check installation and report both logs. The actual IL2CPP runtime remains untested by CI.

## PBT and Bot Callsigns

PBT reuses the pinned port and existing compatibility migrations; it is not a new progression implementation. Bot Callsigns runs before PBT imports names and resolves SPT 5 `pmcusec`/`pmcbear` templates, with legacy fallback. APBS is supplied externally, so CI does not validate the exact separately installed official APBS assembly. In-game verification with that official version remains required.

## SAIN compatibility (PBT profile-only)

PBT client no longer registers BTR hostility overrides, cheater AI/SAIN exclusion hooks, custom cheater brains or simulated combat freezes. Persistent profiles, names, progression, statistics, killer/death UI and passive raid observations remain. SAIN controls combat AI; ABPS V5 and Bot Callsigns are unchanged. Special PBT cheater behavior, truces, BTR protection and network freeze simulation are intentionally disabled. Test actual bot combat in-game; CI does not execute the game.
