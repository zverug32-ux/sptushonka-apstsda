# Pinned upstream revisions

The patches are based on the exact source archives supplied for this port. Their Git blob hashes were checked against the upstream revisions below.

| Mod | Upstream repository | Source version | Pinned commit |
|---|---|---:|---|
| Harmony Profiles / PBT | [harmonyzt/Harmony_Profiles](https://github.com/harmonyzt/Harmony_Profiles) | 2.0.1 | `ae529da81f5280a37fd02e5afba6a93567e89d06` |
| Bot Placement System / ABPS | [acidphantasm/botplacementsystem-csharp](https://github.com/acidphantasm/botplacementsystem-csharp) | 2.1.0 | `8cd7f40c6d7237aa45f7bcff55aa6498357c3c3a` |
| Progressive Bot System / APBS | [acidphantasm/progressivebotsystem-csharp](https://github.com/acidphantasm/progressivebotsystem-csharp) | 2.0.0 (SPT 5.0x-dev) | `c2dab96a505c54aee3515762d5516d312cc0ee50` |
| Bot Callsigns | [harmonyzt/BotCallsigns](https://github.com/harmonyzt/BotCallsigns) | 3.0.0 (SPT 5.0 branch) | `5a8392d8008cc9f9ced57cde428409d86da5ff11` |

The workflow intentionally checks out these immutable commits rather than tracking upstream `main`/`master`. Update a pin and regenerate its patch only after reviewing upstream changes.
