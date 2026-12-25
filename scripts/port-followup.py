"""SPT 5.0 follow-up migrations after the pinned overlay."""
from pathlib import Path
import re

root = Path("upstream")

def replace(path, old, new):
    p = root / path
    text = p.read_text(encoding="utf-8-sig")
    if old not in text:
        raise RuntimeError(f"Expected source not found in {p}: {old}")
    p.write_text(text.replace(old, new), encoding="utf-8")

# 5.0 has no separate PMC wave configuration; DisableVanillaSettings already
# disables the new shared custom-wave system. Avoid touching other mods' data.
p = root / "BotPlacementSystem/Server/Controllers/VanillaAdjustments.cs"
s = p.read_text(encoding="utf-8-sig")
s, count = re.subn(r"public void RemoveCustomPmcWaves\(\)\s*\{\s*pmcConfig\.RemoveExistingPmcWaves\s*=\s*false;\s*pmcConfig\.CustomPmcWaves\s*=\s*new Dictionary<string, List<BossLocationSpawn>>\(\);\s*\}", "", s)
assert count == 1, "Unexpected RemoveCustomPmcWaves implementation"
p.write_text(s, encoding="utf-8")
replace("BotPlacementSystem/Server/Controllers/MapSpawns.cs",
        "vanillaAdjustments.RemoveCustomPmcWaves();", "")

# Identical game template IDs in the official 4.1 and 5.0 ItemTpl definitions.
mapping = {
    "MACHINEGUN_KALASHNIKOV_PKTM_762X54R_MODERNIZED_TANK_MACHINE_GUN": "STATIONARYWEAPON_KALASHNIKOV_PKTM_762X54R_MODERNIZED_TANK_MACHINE_GUN",
    "REVOLVER_MTS25512_12GA_SHOTGUN": "REVOLVERSHOTGUN_MTS25512_12GA_SHOTGUN",
    "REVOLVER_MILKOR_M32A1_MSGL_40MM_GRENADE_LAUNCHER": "REVOLVERLAUNCHER_MILKOR_M32A1_MSGL_40MM_GRENADE_LAUNCHER",
    "KNIFE_SUPERFORS_DB_2020_DEAD_BLOW_HAMMER": "TWOHANDEDMELEE_SUPERFORS_DB_2020_DEAD_BLOW_HAMMER",
    "KNIFE_INFECTIOUS_STRIKE": "ONEHANDEDSHORTMELEE_INFECTIOUS_STRIKE",
    "KNIFE_CHAINED_LABRYS": "TWOHANDEDMELEE_CHAINED_LABRYS",
    "MACHINEGUN_NSV_UTYOS_127X108_HEAVY_MACHINE_GUN": "STATIONARYWEAPON_NSV_UTYOS_127X108_HEAVY_MACHINE_GUN",
    "MACHINEGUN_AGS30_30X29MM_AUTOMATIC_GRENADE_LAUNCHER": "STATIONARYWEAPON_AGS30_30X29MM_AUTOMATIC_GRENADE_LAUNCHER",
    "ASSAULTCARBINE_AS_VAL_9X39_SPECIAL_ASSAULT_RIFLE": "ASSAULTRIFLE_AS_VAL_9X39_SPECIAL_ASSAULT_RIFLE",
    "HEADWEAR_JACKOLANTERN_TACTICAL_PUMPKIN_HELMET": "HELMET_JACKOLANTERN_TACTICAL_PUMPKIN",
    "HEADWEAR_MASKA1SCH_BULLETPROOF_HELMET_CHRISTMAS_EDITION": "HELMET_MASKA1SCH_BULLETPROOF_HELMET_CHRISTMAS_EDITION",
    "ARMOREDEQUIPMENT_MASKA1SCH_FACE_SHIELD_KILLA_EDITION": "FACESHIELDS_MASKA1SCH_FACE_SHIELD_KILLA_EDITION",
    "SMG_SOYUZTM_STM9_GEN2_9X19_CARBINE": "ASSAULTCARBINE_SOYUZTM_STM9_GEN2_9X19_CARBINE",
}
counts = {key: 0 for key in mapping}
for p in (root / "ProgressiveBotSystem").rglob("*.cs"):
    s = p.read_text(encoding="utf-8-sig")
    original = s
    for old, new in mapping.items():
        s, n = re.subn(r"\b" + old + r"\b", new, s)
        counts[old] += n
    if s != original:
        p.write_text(s, encoding="utf-8")
assert all(counts.values()), counts
print("APBS migrated constants:", counts)

# The SPT IL2CPP analyzer flagged the managed generic type test.
replace("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
        "if (game.Status != GameStatus.Started || game is not BaseLocalGame<EftGamePlayerOwner> local)",
        "if (game.Status != GameStatus.Started || game.TryCast<BaseLocalGame<EftGamePlayerOwner>>() is not { } local)")

# Renamed compiler-generated classes in the 5.0 IL2CPP Assembly-CSharp.
# Verified by the GameApiDump output (run 51761986048); the corresponding
# properties and callback methods are present in each new class.
replace("BotPlacementSystem/Client/Patches/NonWavesSpawnSystemPatch.cs",
        "using Systems.Effects;", "using Il2CppSystems.Effects;")
client = "BotPlacementSystem/Client/Spawning/PMCSpawning.cs"
replace(client, "BotBossSpawn.CG_Class332", "BotBossSpawn.__c__DisplayClass24_0")
replace(client, "BotBossSpawn.CG_Class335", "BotBossSpawn.__c__DisplayClass28_0")
replace(client, "BotSpawner.CG_Class1164", "BotSpawner.__c__DisplayClass102_0")
replace(client, "cgClass.BotBossSpawn", "cgClass.__4__this")
replace(client, "@class.botSpawner_0", "@class.__4__this")
replace(client, "cgClass.method_0", "cgClass._SpawnBossAndFollowers_b__0")
p = root / client
s = p.read_text(encoding="utf-8-sig")
assert s.count("@class.method_0") == 2, "Unexpected closure callback sites"
s = s.replace("@class.method_0", "@class._SpawnBossMain_b__0", 1)
s = s.replace("@class.method_0", "@class._ActivateBotFromPool_b__0", 1)
p.write_text(s, encoding="utf-8")
