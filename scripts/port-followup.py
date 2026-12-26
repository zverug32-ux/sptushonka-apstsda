"""SPT 5.0 follow-up migrations after the pinned overlay."""
from pathlib import Path
import os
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

# The 5.0x-dev APBS branch already targets SPT 5.0 and carries its
# migrated item constants. The release branch needs the explicit 4.1->5.0
# ItemTpl mapping below; keep both source paths deterministic.
if os.environ.get("APBS_UPSTREAM_PREPORTED") != "1":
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
        text = p.read_text(encoding="utf-8-sig")
        original = text
        for old, new in mapping.items():
            text, n = re.subn(r"\\b" + old + r"\\b", new, text)
            counts[old] += n
        if text != original:
            p.write_text(text, encoding="utf-8")
    assert all(counts.values()), counts
    print("APBS migrated constants:", counts)
else:
    print("APBS source is already on the SPT 5.0x-dev branch; skipping 4.1 ItemTpl migration.")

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

# Bridge the managed/IL2CPP boundary while preserving the original algorithms.
replace(client, "cgClass.openedPositions = openedPositions;", "cgClass.openedPositions = openedPositions.ToIl2CppList();")
replace(client, "cgClass.side, cgClass.openedPositions, true", "cgClass.side, cgClass.openedPositions.ToList(), true")
replace(client, "originalClassData.side, @originalClassData.openedPositions, true", "originalClassData.side, @originalClassData.openedPositions.ToList(), true")
replace(client, "List<BossLocationSpawnSubData> escors = wave.GetEscors();", "var escors = wave.GetEscors()?.ToList();")
p = root / client
s = p.read_text(encoding="utf-8-sig")
if "using SPTushonka.Reflection.Il2Cpp;" not in s:
    s = "using SPTushonka.Reflection.Il2Cpp;\n" + s
s = "using CancellationToken = Il2CppSystem.Threading.CancellationToken;\n" + s
s, n = re.subn(r"(SelectAISpawnPoints\([^;]+\));", r"\1.ToList();", s)
assert n == 3, f"Unexpected SelectAISpawnPoints sites: {n}"
s = s.replace("new Stopwatch()", "new Il2CppSystem.Diagnostics.Stopwatch()")
p.write_text(s, encoding="utf-8")

replace("BotPlacementSystem/Client/Patches/NonWavesSpawnSystemPatch.cs",
        "spot.RandomElement()", "spot[System.Random.Shared.Next(spot.Length)]")

# WorldToScreenPoint already returns screen pixels; the old SSAA interface was
# removed. Keep the debug overlay, using Unity's current screen coordinates.
p = root / "BotPlacementSystem/Client/Utils/SpawnPointGetter.cs"
s = p.read_text(encoding="utf-8-sig")
s, n = re.subn(r"if \(CameraManager\.Instance\.SSAA\.isActiveAndEnabled\)\s*\{[^}]*\}", "_screenScale = 1.0f;", s)
# The original comment contains an interpolated expression with a brace.
# Match the entire old block up to the following RefreshZones instead.
if n != 1 or "CameraManager.Instance.SSAA" in s:
    s = p.read_text(encoding="utf-8-sig")
    s, n = re.subn(r"if \(CameraManager\.Instance\.SSAA\.isActiveAndEnabled\).*?(?=\s*RefreshZones\(\);)", "_screenScale = 1.0f;\n", s, flags=re.S)
else:
    # Remove any trailing old block fragments from the first match.
    s = p.read_text(encoding="utf-8-sig")
    s, n = re.subn(r"if \(CameraManager\.Instance\.SSAA\.isActiveAndEnabled\).*?(?=\s*RefreshZones\(\);)", "_screenScale = 1.0f;\n", s, flags=re.S)
assert n == 1
p.write_text(s, encoding="utf-8")

# Use a managed JSON serializer: the game-provided Newtonsoft.Json is IL2CPP.
p = root / "BotPlacementSystem/Client/Spawning/BossSpawnTracking.cs"
s = p.read_text(encoding="utf-8-sig").replace("using Newtonsoft.Json;", "using System.Text.Json;\nusing System.Text.Json.Serialization;")
s = s.replace("public class BossSpawnTracking\n{", "public class BossSpawnTracking\n{\n    private static readonly JsonSerializerOptions JsonOptions = new() { IncludeFields = true, PropertyNameCaseInsensitive = true, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull };")
s, n = re.subn(r"JsonConvert\.SerializeObject\(\s*new RequestData\(\) \{ Data = BossInfoOutOfRaid, ProfileId = profile \}, Formatting\.None, new JsonSerializerSettings \{ NullValueHandling = NullValueHandling\.Ignore \}\)", "JsonSerializer.Serialize(new RequestData() { Data = BossInfoOutOfRaid, ProfileId = profile }, JsonOptions)", s)
assert n == 1
s = s.replace("JsonConvert.DeserializeObject<Dictionary<string, Dictionary<string, CustomizedObject>>>(payload)", "JsonSerializer.Deserialize<Dictionary<string, Dictionary<string, CustomizedObject>>>(payload, JsonOptions)")
assert "JsonConvert." not in s
p.write_text(s, encoding="utf-8")

# MenuLoadPatch previously enumerated every EFT type through PatchConstants.EftTypes.
# Some SPT 5 IL2CPP converter wrappers throw TypeLoadException during that scan.
# Retain the loadable types and resolve the RequestBuilds target without aborting
# the entire APBS plugin if unrelated converter wrappers cannot be materialized.
menu_load = root / "BotPlacementSystem/Client/Patches/MenuLoadPatch.cs"
s = menu_load.read_text(encoding="utf-8-sig")
old_target = """        Type type = PatchConstants.EftTypes.Single(
            t => !t.IsAbstract &&
                 typeof(ClientBackendSession).IsAssignableFrom(t) &&
                 t.GetMethod("RequestBuilds") != null);
        return AccessTools.Method(type, "RequestBuilds");"""
new_target = """        Type[] eftTypes;
        try
        {
            eftTypes = typeof(ClientBackendSession).Assembly.GetTypes();
        }
        catch (ReflectionTypeLoadException ex)
        {
            eftTypes = ex.Types.OfType<Type>().ToArray();
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogWarning("APBS MenuLoadPatch skipped: could not enumerate loadable EFT types. " + ex.Message);
            return null!;
        }

        var type = eftTypes.FirstOrDefault(t =>
            !t.IsAbstract &&
            typeof(ClientBackendSession).IsAssignableFrom(t) &&
            t.GetMethod("RequestBuilds") != null);
        if (type is null)
        {
            Plugin.LogSource.LogWarning("APBS MenuLoadPatch skipped: no ClientBackendSession RequestBuilds target found.");
            return null!;
        }

        return AccessTools.Method(type, "RequestBuilds");"""
assert s.count(old_target) == 1, "Unexpected APBS MenuLoadPatch target lookup"
s = s.replace(old_target, new_target, 1)
menu_load.write_text(s, encoding="utf-8")

(root / "BotPlacementSystem/Client/Utils/ManagedTaskExtensions.cs").write_text("""
using System;
using System.Threading.Tasks;
namespace BotPlacementSystemClient.Utils;
internal static class ManagedTaskExtensions
{
    internal static async void HandleExceptions(this Task task)
    {
        try { await task; }
        catch (OperationCanceledException) { }
        catch (Exception ex) { Plugin.LogSource.LogError(ex.ToString()); }
    }
}
""", encoding="utf-8")

# RequestBuilds returns an IL2CPP Task and shares a native body with thousands
# of unrelated methods. Load APBS progression after the main menu is shown.
# This is a unique UI lifecycle hook and does not inject or await __result.
menu_load.write_text("""using System;
using System.Reflection;
using BotPlacementSystemClient.Spawning;
using BotPlacementSystemClient.Utils;
using HarmonyLib;

namespace BotPlacementSystemClient.Patches;

internal static class MenuLoadPatch
{
    private static Harmony harmony;
    private static bool requested;

    internal static void Install()
    {
        try
        {
            // Resolve the concrete game type directly. AccessTools.TypeByName scans every
            // loaded assembly and triggers ReflectionTypeLoadException on SPT 5 IL2CPP
            // JsonConverter wrappers in Assembly-CSharp.
            var menuScreen = typeof(EFT.UI.MenuScreen);
            var show = AccessTools.FirstMethod(menuScreen, method =>
            {
                var parameters = method.GetParameters();
                return method.Name == "Show"
                    && parameters.Length == 1
                    && parameters[0].ParameterType.Name == "MainMenuBaseScreenController";
            });
            if (show is null)
                throw new MissingMethodException("SPT 5.0 MenuScreen.Show(MainMenuBaseScreenController) not found.");

            harmony = new Harmony("com.acidphantasm.botplacementsystem.menuload");
            harmony.Patch(show, postfix: new HarmonyMethod(typeof(MenuLoadPatch), nameof(Postfix)));
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogWarning("APBS menu progression load hook disabled: " + ex.Message);
        }
    }

    private static void Postfix()
    {
        if (requested)
            return;
        requested = true;
        BossSpawnTracking.LoadFromServer().HandleExceptions();
    }
}
""", encoding="utf-8")
replace(
    "BotPlacementSystem/Client/Plugin.cs",
    "new MenuLoadPatch().Enable();",
    "MenuLoadPatch.Install();"
)


# SPT 5.0 native spawn API: verified against restored Assembly-CSharp metadata.
boss_patch = "BotPlacementSystem/Client/Patches/BossProgressiveRegressivePatch.cs"
replace(boss_patch, "nameof(BotSpawner.method_10)", "nameof(BotSpawner.ActivateBotFromPool)")
p = root / boss_patch
s = p.read_text(encoding="utf-8-sig")
s, n = re.subn(r"private static void PatchPostfix\([^\n]*\)", "private static void PatchPostfix(BotCreationData data)", s)
assert n == 1
p.write_text(s, encoding="utf-8")

replace(client, "zone, @class.shallBeGroup, new Func<BotOwner, BotZone, BotsGroup>(GetGroupAndSetEnemies)", "zone, new BotSpawnBossAndGroupParams(@class.data.IsBossOrFollowerByTime(), @class.shallBeGroup), new Func<BotOwner, BotZone, BotSpawnBossAndGroupParams, BotsGroup>(GetGroupAndSetEnemies)")
replace(client, "GetGroupAndSetEnemies(BotOwner bot, BotZone zone)", "GetGroupAndSetEnemies(BotOwner bot, BotZone zone, BotSpawnBossAndGroupParams groupParams)")
p = root / client
s = p.read_text(encoding="utf-8-sig")
s, n = re.subn(r"foreach\s*\(var botOwner in _botSpawner\.GetBotEnemiesList\(bot\)\)\s*\{\s*botOwners\.Add\(botOwner\);\s*\}", "", s)
assert n == 1
s, n = re.subn(r"_botSpawner\.SetBotAsEnemy\(bot\);", "", s)
assert n == 2
s, n = re.subn(r"new BotsGroup\(zone, _botSpawner\.BotGame, bot, botOwners, _botSpawner\._deadBodiesController, _botSpawner\._allPlayers, true\)", "_botSpawner.CreateNewGroup(bot, zone, true)", s)
assert n == 1
s, n = re.subn(r"_botSpawner\.Groups\.Add\(zone, side, botsGroup, true\);", "", s)
assert n == 1
s = s.replace("List<BotOwner> botOwners = [];", "")
p.write_text(s, encoding="utf-8")

# Fix IL2CPP Harmony signatures identified by the SPT build analyzer.
boss_progress = "BotPlacementSystem/Client/Patches/BossSpawnScenarioSpawnProgressPatch.cs"
p = root / boss_progress
s = p.read_text(encoding="utf-8-sig")
s, n = re.subn(r"private static void PatchPrefix\([^\n]*\)", "private static void PatchPrefix(Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppReferenceArray<BossLocationSpawn> bossWaves)", s)
assert n == 1
p.write_text(s, encoding="utf-8")

zone_patch = "BotPlacementSystem/Client/Patches/TryToSpawnInZonePatch.cs"
p = root / zone_patch
s = p.read_text(encoding="utf-8-sig")
if "using SPTushonka.Reflection.Il2Cpp;" not in s:
    s = "using SPTushonka.Reflection.Il2Cpp;\n" + s
s, n = re.subn(r"private static void PatchPrefix\(", "private static void PatchPrefixManaged(", s, count=1)
assert n == 1
wrapper = """private static void PatchPrefix(BotSpawner __instance, BotZone botZone, BotCreationData data, bool withCheckMinMax, bool newWave, ref Il2CppSystem.Collections.Generic.List<ISpawnPoint> pointsToSpawn, bool forcedSpawn)
    {
        if (pointsToSpawn != null) return;
        List<ISpawnPoint> managedPoints = null;
        PatchPrefixManaged(__instance, botZone, data, withCheckMinMax, newWave, ref managedPoints, forcedSpawn);
        if (managedPoints != null) pointsToSpawn = managedPoints.ToIl2CppList();
    }

    """
s = s.replace("private static void PatchPrefixManaged(", wrapper + "private static void PatchPrefixManaged(", 1)
p.write_text(s, encoding="utf-8")

# Match by argument position instead of the obsolete parameter names.
p = root / "BotPlacementSystem/Client/Patches/IsPlayerEnemyPatch.cs"
s = p.read_text(encoding="utf-8-sig")
s, n1 = re.subn(r"\bsource\b", "__0", s)
s, n2 = re.subn(r"\btarget\b", "__1", s)
assert n1 >= 1 and n2 >= 1
p.write_text(s, encoding="utf-8")

# Native fields are exposed as IL2CPP properties, so Harmony's ____field
# injection cannot be used. Read/write the native state directly.
p = root / "BotPlacementSystem/Client/Patches/NonWavesSpawnSystemPatch.cs"
s = p.read_text(encoding="utf-8-sig")
s, n = re.subn(r"private static bool PatchPrefix\(\s*NonWavesSpawnScenario __instance,.*?\)\s*\{", "private static bool PatchPrefix(NonWavesSpawnScenario __instance)\n    {", s, count=1, flags=re.S)
assert n == 1
aliases = {
    "isActive": "_started", "isAtBotCap": "_maxWasReached",
    "isInSpawnWindow": "_isSpawnTime", "nextWindowToggleTime": "_botSpawnTime",
    "spawnAttemptInterval": "_botSpawnPeriodCheck", "lastSpawnAttemptTime": "_lastCheckTime",
    "difficultyWeights": "_botDifficultiesWights",
}
for alias, field in aliases.items():
    s, n = re.subn(r"^\s*ref var " + alias + r" = ref ____\w+;\s*$", "", s, count=1, flags=re.M)
    assert n == 1, alias
    s = re.sub(r"\b" + alias + r"\b", "__instance." + field, s)
for field in ("botsController", "game", "location", "botDifficultiesWights", "wildTypesWeights", "groupScenario"):
    s = re.sub(r"\b____" + field + r"\b", "__instance._" + field, s)
s = s.replace("__instance._botSpawnTime.Equals(null) || __instance._botSpawnTime <=", "!__instance._botSpawnTime.HasValue || __instance._botSpawnTime.Value <=")
s, n = re.subn(r"__instance\._botSpawnTime\s*=\s*(__instance\._game\.PastTime\s*\+\s*\(.*?\));", r"__instance._botSpawnTime = new Il2CppSystem.Nullable<float>(\1);", s, count=1, flags=re.S)
assert n == 1
assert "____" not in s
p.write_text(s, encoding="utf-8")

# The 4.1 release needs its legacy method parameter removed. The native
# 5.0x-dev branch already has the three-parameter Prefix and creates the full
# MinMax range inside the method.
if os.environ.get("APBS_UPSTREAM_PREPORTED") != "1":
    level_patch = "ProgressiveBotSystem/Patches/GenerateBotLevel.cs"
    p = root / level_patch
    s = p.read_text(encoding="utf-8-sig")
    s, n = re.subn(r"\s*MinMax<int> levelDetails,", "", s, count=1)
    assert n == 1, "Expected legacy levelDetails patch parameter"
    s = s.replace("_populationHelper.GenerateLevel(botGenerationDetails, levelDetails, expTable.Length)", "_populationHelper.GenerateLevel(botGenerationDetails, new MinMax<int>(1, expTable.Length), expTable.Length)")
    assert "levelDetails" not in s
    p.write_text(s, encoding="utf-8")
else:
    level_patch = root / "ProgressiveBotSystem/Patches/GenerateBotLevel.cs"
    level_source = level_patch.read_text(encoding="utf-8-sig")
    assert "Prefix(ref RandomisedBotLevelResult __result, BotGenerationDetails botGenerationDetails, BotBase bot)" in level_source
    assert "new MinMax<int>(1, expTable.Length)" in level_source

# Ensure the existing game-version override really assigns the Harmony result.
replace("ProgressiveBotSystem/Patches/SetRandomisedGameVersionAndCategory.cs",
        "Prefix(Info botInfo, string __result)", "Prefix(Info botInfo, ref string __result)")

# SPT 5 maps may omit AdditionalHostilitySettings. Leave absent map-specific
# overrides absent (the stock server uses global hostility settings), and still
# apply the global ABPS adjustments. Write back the modified list when present.
hostility_file = "BotPlacementSystem/Server/Controllers/VanillaAdjustments.cs"
replace(hostility_file, "locationBase.BotLocationModifier?.AdditionalHostilitySettings.ToList()", "locationBase.BotLocationModifier?.AdditionalHostilitySettings?.ToList()")
replace(hostility_file, "if (hostility is not null || hostility.Any())", "if (hostility is not null && hostility.Count > 0)")
replace(hostility_file, "foreach (var botType in newHostilitySettings.AlwaysEnemies)", "foreach (var botType in (newHostilitySettings.AlwaysEnemies ?? []).ToArray())")
replace(hostility_file, "newHostilitySettings.AlwaysFriends.Add(botType);", "(newHostilitySettings.AlwaysFriends ??= []).Add(botType);")
replace(hostility_file, "var databaseBots = botTable.Types;", "if (hostility is not null && locationBase.BotLocationModifier is not null)\n            locationBase.BotLocationModifier.AdditionalHostilitySettings = hostility;\n\n        var databaseBots = botTable.Types;")
p = root / hostility_file
s = p.read_text(encoding="utf-8-sig")
s = s.replace('if (bot.Contains("assault") || bot.Contains("marksman"))', 'if (data?.BotDifficulty is not null && (bot.Contains("assault") || bot.Contains("marksman")))')
s = s.replace("foreach (var (difficulty, dataSet) in databaseBots[bot].BotDifficulty)", "foreach (var (difficulty, dataSet) in data.BotDifficulty)")
start = s.index("                    if (databaseBots[bot].BotDifficulty[difficulty].Mind.EnemyBotTypes is null)")
end = s.index("\n                }", start)
s = s[:start] + """                    if (dataSet?.Mind is not { } mind) continue;
                    mind.EnemyBotTypes ??= [];
                    if (!mind.EnemyBotTypes.Contains(WildSpawnType.pmcUSEC))
                        mind.EnemyBotTypes.Add(WildSpawnType.pmcUSEC);
                    if (!mind.EnemyBotTypes.Contains(WildSpawnType.pmcBEAR))
                        mind.EnemyBotTypes.Add(WildSpawnType.pmcBEAR);""" + s[end:]
s = s.replace("if (pmcConfig.HostilitySettings[bot].AdditionalEnemyTypes is not null)", "pmcConfig.HostilitySettings[bot].AdditionalEnemyTypes ??= [];\n            if (pmcConfig.HostilitySettings[bot].AdditionalEnemyTypes is not null)")
s = s.replace("foreach (var chancedEnemy in pmcConfig.HostilitySettings[bot].ChancedEnemies)", "foreach (var chancedEnemy in pmcConfig.HostilitySettings[bot].ChancedEnemies ?? [])")
p.write_text(s, encoding="utf-8")

# Rebuild the upstream APBS integrity manifest from the exact patched data bytes,
# preserving its list of required files and keeping runtime validation enabled.
import hashlib
manifest = root / "ProgressiveBotSystem/Constants/JsonFileHashes.cs"
data = root / "ProgressiveBotSystem/Data"
source = manifest.read_text(encoding="utf-8-sig")
def regenerate_hash(match):
    relative = match.group(1)
    digest = hashlib.sha256((data / relative).read_bytes()).hexdigest().upper()
    return '{ "' + relative + '", "' + digest + '" }'
source, n = re.subn(r'\{\s*"([^"]+\.json)",\s*"[A-Fa-f0-9]{64}"\s*\}', regenerate_hash, source)
assert n == 44, f"Unexpected APBS manifest count: {n}"
manifest.write_text(source, encoding="utf-8")
print(f"Recomputed {n} APBS data integrity hashes")

# The native 5.0x-dev project references a developer-local DataValidation DLL
# that is not part of this source checkout. The manifest has just been
# regenerated above, so remove only that redundant pre-build target.
if os.environ.get("APBS_UPSTREAM_PREPORTED") == "1":
    project = root / "ProgressiveBotSystem/acidphantasm-progressivebotsystem.csproj"
    project_text = project.read_text(encoding="utf-8-sig")
    project_text, n = re.subn(
        r'\s*<Target Name="GenerateJsonHashes".*?</Target>\s*',
        "\n",
        project_text,
        count=1,
        flags=re.S
    )
    assert n == 1, "Expected native APBS DataValidation pre-build target"
    project.write_text(project_text, encoding="utf-8")

    # The upstream release archive target hard-codes a Windows 7-Zip path.
    # This workflow creates its own cross-platform combined ZIP after all builds.
    project_text = project.read_text(encoding="utf-8-sig")
    project_text, n = re.subn(
        r'\s*<Target Name="PostBuild" AfterTargets="PostBuildEvent".*?</Target>\s*',
        "\n",
        project_text,
        count=1,
        flags=re.S
    )
    assert n == 1, "Expected native APBS Windows-only post-build packaging target"
    project.write_text(project_text, encoding="utf-8")




# APBS 5.0x-dev advertises ModMetadata version 3.0.0. PBT's reflected
# career/gear adapters are separately validated against that API below, so its
# loader dependency must admit 3.0.x rather than rejecting the mod before load.
replace(
    "HarmonyProfiles/src/PBT.Server/ModMetadata.cs",
    'new(">=2.5.0 <3.0.0")',
    'new(">=2.5.0 <3.1.0")'
)

# The SPT 5.0 APBS port removes the obsolete template-bound parameter from
# GenerateBotLevel.Prefix and supplies the full range internally. Teach PBT's
# reflection adapter that current signature while retaining the legacy shape.
replace(
    "HarmonyProfiles/src/PBT.Server/Apbs/ApbsIntegration.cs",
    """        prefix = AccessTools.Method(
            type,
            "Prefix",
            [typeof(RandomisedBotLevelResult).MakeByRefType(), typeof(MinMax<int>), typeof(BotGenerationDetails), typeof(BotBase)]
        );""",
    """        prefix = AccessTools.Method(
            type,
            "Prefix",
            [typeof(RandomisedBotLevelResult).MakeByRefType(), typeof(BotGenerationDetails), typeof(BotBase)]
        ) ?? AccessTools.Method(
            type,
            "Prefix",
            [typeof(RandomisedBotLevelResult).MakeByRefType(), typeof(MinMax<int>), typeof(BotGenerationDetails), typeof(BotBase)]
        );"""
)

# SPT 5.0 stores PMC templates under pmcusec/pmcbear, not the legacy
# usec/bear keys. Resolve the real PMC role first, retain legacy fallbacks,
# and fail with the available keys if a pool is actually absent or empty.
pbt_store = root / "HarmonyProfiles/src/PBT.Server/Store/PopulationStore.cs"
s = pbt_store.read_text(encoding="utf-8-sig")
needle = "    private void ImportNames()"
helper = """    internal static BotType ResolveNamePool(BotTable botTable, string side)
    {
        string[] keys = side switch
        {
            "Usec" => ["pmcusec", "usec"],
            "Bear" => ["pmcbear", "bear"],
            _ => throw new ArgumentOutOfRangeException(nameof(side), side, "Expected Usec or Bear.")
        };

        foreach (var key in keys)
        {
            var match = botTable.Types.FirstOrDefault(pair =>
                string.Equals(pair.Key, key, StringComparison.OrdinalIgnoreCase));
            if (match.Value is null)
                continue;
            if (match.Value.FirstNames is { Count: > 0 })
                return match.Value;
            throw new InvalidDataException($"Empty {side} name pool in bot type '{match.Key}'.");
        }

        throw new InvalidDataException(
            $"Missing {side} name pool. Expected '{keys[0]}' (legacy fallback '{keys[1]}'). " +
            $"Available bot types: {string.Join(", ", botTable.Types.Keys.OrderBy(x => x))}");
    }

"""
assert s.count(needle) == 1, "Could not locate PBT ImportNames method"
s = s.replace(needle, helper + needle, 1)
old = """                if (!bots.Types.TryGetValue(side.ToLowerInvariant(), out var type) || type is null)
                    throw new InvalidDataException($"Missing {side} name pool");"""
assert s.count(old) == 1, "Unexpected PBT name pool lookup"
s = s.replace(old, "                var type = ResolveNamePool(bots, side);", 1)
pbt_store.write_text(s, encoding="utf-8")



# PBT profile-gear generation must resolve SPT 5.0 PMC template aliases too.
pbt_gear = root / "HarmonyProfiles/src/PBT.Server/Apbs/CareerGear.cs"
s = pbt_gear.read_text(encoding="utf-8-sig")
old_gear_lookup = """    private JsonObject GenerateIsolatedEquipment(Career career, MongoId session, int extraTiers = 0, bool cheaterLook = true)
    {
        if (gearFactory is null || !bots.Types.TryGetValue(career.Side.ToLowerInvariant(), out var source))
        {
            throw new InvalidOperationException("APBS PMC equipment services are unavailable.");
        }"""
new_gear_lookup = """    internal static BotType? ResolvePmcTemplate(Dictionary<string, BotType?> botTypes, string side)
    {
        string normalized = side.ToLowerInvariant();
        string[] keys = normalized switch
        {
            "usec" => ["pmcusec", "usec"],
            "bear" => ["pmcbear", "bear"],
            _ => throw new ArgumentOutOfRangeException(nameof(side), side, "Expected Usec or Bear.")
        };

        foreach (var key in keys)
        {
            var match = botTypes.FirstOrDefault(entry =>
                string.Equals(entry.Key, key, StringComparison.OrdinalIgnoreCase));
            if (match.Value is not null)
                return match.Value;
        }

        return null;
    }

    private JsonObject GenerateIsolatedEquipment(Career career, MongoId session, int extraTiers = 0, bool cheaterLook = true)
    {
        if (gearFactory is null)
            throw new InvalidOperationException("APBS gear factory is unavailable.");

        var source = ResolvePmcTemplate(bots.Types, career.Side);
        if (source is null)
            throw new InvalidOperationException(
                $"SPT PMC template for {career.Side} is unavailable. Tried pmc{career.Side.ToLowerInvariant()} and legacy {career.Side.ToLowerInvariant()}."
            );"""
assert s.count(old_gear_lookup) == 1, "Unexpected PBT gear lookup source block"
s = s.replace(old_gear_lookup, new_gear_lookup, 1)
pbt_gear.write_text(s, encoding="utf-8")

# Bot Callsigns 3.0.0 still looked up the pre-5.0 "usec"/"bear" aliases.
# SPT 5.0 stores those templates as "pmcusec"/"pmcbear". Resolve current keys
# first, keep legacy fallbacks, and report names actually inserted.
callsign_file = root / "BotCallsigns/BotCallsigns.cs"
s = callsign_file.read_text(encoding="utf-8-sig")
callsign_block = """        var botTypes = botTable.Types;
        var usecBots = ResolveBotType(botTypes, "pmcusec", "usec");
        var bearBots = ResolveBotType(botTypes, "pmcbear", "bear");

        int usecAdded = 0;
        int bearAdded = 0;
        if (usecBots is not null)
            usecAdded = PushCallsignsToBotType(usecBots, usecNames.Names, _userDefinedBotCallsignNames?.UsecNames);
        else
            logger.Error("[Bot Callsigns] USEC bot type not found (tried pmcusec/usec).");

        if (bearBots is not null)
            bearAdded = PushCallsignsToBotType(bearBots, bearNames.Names, _userDefinedBotCallsignNames?.BearNames);
        else
            logger.Error("[Bot Callsigns] BEAR bot type not found (tried pmcbear/bear).");

        logger.Success($"[Bot Callsigns] Added {usecAdded} USEC names and {bearAdded} BEAR names");
"""
s, n = re.subn(r"        var botTypes = botTable\.Types;.*?(?=\n        // Signal to Twitch Players)", callsign_block.rstrip(), s, count=1, flags=re.S)
assert n == 1, "Could not locate Bot Callsigns name assignment block"

resolver = """    internal static BotType? ResolveBotType(Dictionary<string, BotType?> botTypes, params string[] keys)
    {
        foreach (var key in keys)
        {
            var match = botTypes.FirstOrDefault(entry =>
                string.Equals(entry.Key, key, StringComparison.OrdinalIgnoreCase));
            if (match.Value is not null)
                return match.Value;
        }

        return null;
    }

"""
needle = "    private void PushCallsignsToBotType"
assert s.count(needle) == 1
s = s.replace(needle, resolver + needle, 1)
method_pattern = r"    private void PushCallsignsToBotType\(BotType botType, List<string> defaultCallsigns, List<string>\? userDefinedCallsigns\)\s*\{.*?\n    \}"
method = """    private int PushCallsignsToBotType(BotType botType, List<string> defaultCallsigns, List<string>? userDefinedCallsigns)
    {
        var firstNames = botType.FirstNames ??= [];
        int added = 0;

        if (!_config.IncludeDefaultNames)
            firstNames.Clear();

        if (defaultCallsigns != null)
        {
            foreach (var callsign in defaultCallsigns)
            {
                if (firstNames.Contains(callsign)) continue;
                firstNames.Add(callsign);
                added++;
            }
        }

        if (_config.EnableUserDefinedNames && userDefinedCallsigns != null)
        {
            foreach (var callsign in userDefinedCallsigns)
            {
                if (firstNames.Contains(callsign)) continue;
                firstNames.Add(callsign);
                added++;
            }
        }

        return added;
    }"""
s, n = re.subn(method_pattern, method, s, count=1, flags=re.S)
assert n == 1, "Could not update Bot Callsigns insertion count"
callsign_file.write_text(s, encoding="utf-8")


# PBT SPT 5.0 client hooks. Select the overload whose first argument is
# IPlayer. AccessTools.Method(name-only) can resolve a different overload in
# the IL2CPP Player type. The current profile-view API returns an IL2CPP Task,
# so keep that optional feature isolated from killer capture.
pbt_client = root / "HarmonyProfiles/src/PBT.Client/Plugin.cs"
s = pbt_client.read_text(encoding="utf-8-sig")
old_killed_lookup = """            var killed = AccessTools.Method(typeof(Player), nameof(Player.OnBeenKilledByAggressor));"""
new_killed_lookup = """            var killed = AccessTools.GetDeclaredMethods(typeof(Player)).FirstOrDefault(method =>
                method.Name == nameof(Player.OnBeenKilledByAggressor)
                && method.GetParameters().Length > 0
                && method.GetParameters()[0].ParameterType == typeof(IPlayer));"""
assert s.count(old_killed_lookup) == 1, "Unexpected PBT killer method lookup"
s = s.replace(old_killed_lookup, new_killed_lookup, 1)
old_guard = """                || view?.ReturnType != typeof(Task<Result<OtherPlayerProfileDescriptor>>)
                || Array.Find(killed.GetParameters(), p => p.Name == "aggressor")?.ParameterType != typeof(IPlayer)"""
new_guard = """"""
assert s.count(old_guard) == 1, "Unexpected PBT killer hook validation"
s = s.replace(old_guard, new_guard, 1)
old_view_patch = """            harmony.Patch(view, prefix: new HarmonyMethod(typeof(Plugin), nameof(View)));"""
new_view_patch = """            if (view?.ReturnType == typeof(Task<Result<OtherPlayerProfileDescriptor>>))
                harmony.Patch(view, prefix: new HarmonyMethod(typeof(Plugin), nameof(View)));
            else
                log?.LogWarning("PBT killer profile view delay disabled; GetOtherPlayerProfile uses an unsupported return type.");"""
assert s.count(old_view_patch) == 1, "Unexpected PBT profile view hook"
s = s.replace(old_view_patch, new_view_patch, 1)
killed_regex = r"    private static void Killed\(Player __instance, IPlayer aggressor, bool ___AggressorFound\)\s*\{.*?\n    \}\n\n    internal static bool IsBot"
killed_method = """    private static void Killed(Player __instance, IPlayer __0)
    {
        IPlayer aggressor = __0;
        if (aggressor is null)
            return;

        if (compatible)
        {
            try
            {
                // SPT 5.0 no longer exposes the old AggressorFound injection field.
                RaidActivity.Killed(__instance, aggressor, false);
            }
            catch (Exception ex)
            {
                Report("Raid death observation failed: " + ex.Message);
            }
        }

        if (
            !compatible
            || captured
            || raidId.Length == 0
            || !__instance.IsYourPlayer
            || aggressor is not Player killer
            || !IsBot(killer)
            || killer.ProfileId == __instance.ProfileId
            || killer.Profile.Side is not (EPlayerSide.Bear or EPlayerSide.Usec)
        )
            return;
        try
        {
            // Never serialize live Unity item objects directly.
            var descriptor = new ProfileDescriptor(killer.Profile, VisualsOnlySearchController.Instance);
            var profile = descriptor.ToUnparsedData(Array.Empty<JsonConverter>()).JObject;
            if (
                profile["Inventory"] is not JObject inventory
                || inventory["equipment"] is not JValue equipmentId
                || inventory["items"] is not JArray items
            )
                throw new InvalidOperationException("Native descriptor did not provide equipment and items.");
            if (!int.TryParse(killer.Profile.AccountId, out int accountId))
                throw new InvalidOperationException("Killer account ID is not numeric.");
            var payload = new JObject
            {
                ["ProtocolVersion"] = 1,
                ["RaidId"] = raidId,
                ["RuntimeProfileId"] = killer.ProfileId,
                ["AccountId"] = accountId,
                ["Equipment"] = EquipmentTree(equipmentId, items),
                ["Customization"] = profile["Customization"]?.DeepClone() ?? new JObject(),
            };

            // Finish all access to game objects on this thread; the asynchronous upload owns only text.
            string body = payload.ToString(Formatting.None);
            captured = true;
            pendingAccount = accountId.ToString();
            pendingProfile = killer.ProfileId;
            pendingUpload = Upload(body);
        }
        catch (Exception ex)
        {
            log?.LogWarning("PBT killer capture failed; generated loadout remains available. " + ex);
        }
    }

    internal static bool IsBot"""
s, n = re.subn(killed_regex, killed_method, s, count=1, flags=re.S)
assert n == 1, "Could not update PBT killer capture prefix"
pbt_client.write_text(s, encoding="utf-8")

pbt_project = root / "HarmonyProfiles/src/PBT.Client/PBT.Client.csproj"
project_text = pbt_project.read_text(encoding="utf-8-sig")
# PBT's Newtonsoft usage resolves through the SPT 5 GameLibs compile reference.
# Never add a standalone NuGet copy that can shadow the runtime IL2CPP bridge.
project_text = re.sub(
    r'\s*<PackageReference Include="Newtonsoft\.Json"[^>]*/>',
    "",
    project_text
)
project_text = re.sub(
    r'\s*<Reference Include="Newtonsoft\.Json">.*?</Reference>',
    "",
    project_text,
    flags=re.S
)
pbt_project.write_text(project_text, encoding="utf-8")


# SPT 5.0 changed the death-screen Show overload. Find it by the stable
# Profile/ExitStatus arguments and read arguments by runtime type.
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    """        var show = AccessTools.Method(
            typeof(SessionResultExitStatus),
            nameof(SessionResultExitStatus.Show),
            new[]
            {
                typeof(Profile),
                typeof(PlayerVisualRepresentation),
                typeof(ESideType),
                typeof(ExitStatus),
                typeof(TimeSpan),
                typeof(IEftSession),
                typeof(bool),
            }
        );""",
    """        var show = AccessTools.FirstMethod(
            typeof(SessionResultExitStatus),
            method => method.Name == nameof(SessionResultExitStatus.Show)
                && method.GetParameters().Any(parameter => parameter.ParameterType == typeof(Profile))
                && method.GetParameters().Any(parameter => parameter.ParameterType == typeof(ExitStatus))
        );"""
)
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    """        Profile __0,
        ExitStatus __3,
        IEftSession __5,""",
    """        object[] __args,"""
)
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    "            var aggressor = __0.EftStats?.Aggressor;",
    """            var profile = __args.OfType<Profile>().FirstOrDefault();
            var status = __args.OfType<ExitStatus>().FirstOrDefault();
            var session = __args.OfType<IEftSession>().FirstOrDefault();
            var aggressor = profile?.EftStats?.Aggressor;"""
)
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    "__3 != ExitStatus.Killed",
    "status != ExitStatus.Killed"
)
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    """            )
                return;

            var menu =""",
    """            )
                return;
            if (session is null)
            {
                Plugin.Report("Killer profile menu unavailable; SPT death screen did not expose an IEftSession argument.");
                return;
            }

            var menu ="""
)
replace(
    "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs",
    "                __5,",
    "                session,"
)
replace(
    "HarmonyProfiles/src/PBT.Client/Plugin.cs",
    "            DeathProfileUi.Install(harmony);",
    """            try
            {
                DeathProfileUi.Install(harmony);
            }
            catch (Exception ex)
            {
                log?.LogWarning("PBT death-screen UI disabled; raid and killer capture hooks remain active. " + ex.Message);
            }"""
)

# ABPS references EFT JsonConverter subclasses in Assembly-CSharp. Compile
# against the same Newtonsoft contract as SPT 5/PBT, without shipping a private
# copy that could shadow EFT runtime assemblies.
abps_project = root / "BotPlacementSystem/Client/acidphantasm-botplacementsystem.csproj"
abps_text = abps_project.read_text(encoding="utf-8-sig")
# BossSpawnTracking was migrated to System.Text.Json; APBS client must not
# introduce a second Newtonsoft implementation into the IL2CPP process.
abps_text = re.sub(
    r'\s*<PackageReference Include="Newtonsoft\.Json"[^>]*/>',
    "",
    abps_text
)
abps_text = re.sub(
    r'\s*<Reference Include="Newtonsoft\.Json">.*?</Reference>',
    "",
    abps_text,
    flags=re.S
)
abps_project.write_text(abps_text, encoding="utf-8")

# EFT exposes its own Il2Cpp JsonConvert overloads in the client namespace.
# Force the managed Newtonsoft serializer for this plain HTTP JSON payload.
replace(
    "HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
    "JsonConvert.SerializeObject(new { AccountId = account })",
    "Newtonsoft.Json.JsonConvert.SerializeObject(new { AccountId = account })"
)


# SPT 5.0 UnparsedData exposes JToken rather than the removed JObject property.
# Convert the game's token to text, then parse it with the managed Newtonsoft
# reference used by the PBT client.
replace(
    "HarmonyProfiles/src/PBT.Client/Plugin.cs",
    "var profile = descriptor.ToUnparsedData(Array.Empty<JsonConverter>()).JObject;",
    """var unparsed = descriptor.ToUnparsedData(Array.Empty<JsonConverter>());
            var profile = JObject.Parse(unparsed.JToken.ToString());"""
)

# Avoid the EFT Il2Cpp JsonConvert overload for anonymous managed objects.
replace(
    "HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
    "Newtonsoft.Json.JsonConvert.SerializeObject(new { AccountId = account })",
    'new JObject { ["AccountId"] = account }.ToString(Formatting.None)'
)

# SPT 5 IL2CPP's Newtonsoft bridge cannot safely unbox nullable value types
# through JToken.Value<T?>. Read the token first, then unbox the non-nullable
# value type so absent/null JSON values still retain their documented defaults.
jtoken_migrations = [
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<float?>("TargetsYou") ?? .35f',
     'play["TargetsYou"]?.Value<float>() ?? .35f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<float?>("Rivalry") ?? .5f',
     'play["Rivalry"]?.Value<float>() ?? .5f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'p?.Value<float?>(cheat.ToString()) ?? 0',
     'p?[cheat.ToString()]?.Value<float>() ?? 0'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'p?.Value<float?>("AimAccuracy") ?? .7f',
     'p?["AimAccuracy"]?.Value<float>() ?? .7f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'p?.Value<float?>("ReactionTime") ?? 1f',
     'p?["ReactionTime"]?.Value<float>() ?? 1f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'p?.Value<float?>("SpeedMultiplier") ?? 2.2f',
     'p?["SpeedMultiplier"]?.Value<float>() ?? 2.2f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     '(table[type.ToString()] as JObject)?.Value<float?>("Weight") ?? 0',
     '(table[type.ToString()] as JObject)?["Weight"]?.Value<float>() ?? 0'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<float?>("BlatantBanBoost") ?? 1',
     'play["BlatantBanBoost"]?.Value<float>() ?? 1'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<float?>("BanPerMinute") ?? 0',
     'play["BanPerMinute"]?.Value<float>() ?? 0'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<bool?>("BanNotice") ?? true',
     'play["BanNotice"]?.Value<bool>() ?? true'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'entry.Value<float?>("AimAccuracy") ?? .7f',
     'entry["AimAccuracy"]?.Value<float>() ?? .7f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'entry.Value<float?>("ReactionTime") ?? 1f',
     'entry["ReactionTime"]?.Value<float>() ?? 1f'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'entry.Value<float?>("SpeedMultiplier") ?? 2.2f',
     'entry["SpeedMultiplier"]?.Value<float>() ?? 2.2f'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<bool?>("Wait") == true',
     'response["Wait"]?.Value<bool>() == true'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int?>("Looking") is int served and > 0',
     'response["Looking"]?.Value<int>() is int served and > 0'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'status.Value<bool?>("CheatReports") == true',
     'status["CheatReports"]?.Value<bool>() == true'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<bool?>("RubberBand") == true',
     's["RubberBand"]?.Value<bool>() == true'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<bool?>("RubberBandBots") == true',
     's["RubberBandBots"]?.Value<bool>() == true'),
    ("HarmonyProfiles/src/PBT.Client/UI/KillerProfileMenu.cs",
     'resolved.Value<int?>("AccountId")?.ToString()',
     'resolved["AccountId"]?.Value<int>().ToString()'),

    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'play.Value<string?>(\"Mode\") != \"PerType\"',
     'play[\"Mode\"]?.Value<string>() != \"PerType\"'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'response.Value<int>(\"ProtocolVersion\") != 2',
     'response[\"ProtocolVersion\"]!.Value<int>() != 2'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'response.Value<bool>(\"Behaviour\")',
     'response[\"Behaviour\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'entry.Value<int>(\"AccountId\")',
     'entry[\"AccountId\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
     'entry.Value<string>(\"Type\")',
     'entry[\"Type\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'status.Value<int>(\"ProtocolVersion\")',
     'status[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'status.Value<bool>(\"Ready\")',
     'status[\"Ready\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'status.Value<int>(\"ActivityProtocolVersion\")',
     'status[\"ActivityProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'item.Value<string>(\"_id\")',
     'item[\"_id\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'item.Value<string>(\"parentId\")',
     'item[\"parentId\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'response.Value<int>(\"ProtocolVersion\")',
     'response[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/Plugin.cs",
     'response.Value<bool>(\"Accepted\")',
     'response[\"Accepted\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/RaidActivity.cs",
     'response.Value<int>(\"Loaded\")',
     'response[\"Loaded\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/RaidActivity.cs",
     'response.Value<int>(\"ProtocolVersion\")',
     'response[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<string>(\"Name\")',
     's[\"Name\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<int>(\"Ping\")',
     's[\"Ping\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<int>(\"Jitter\")',
     's[\"Jitter\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<double>(\"Loss\")',
     's[\"Loss\"]!.Value<double>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<bool>(\"Bad\")',
     's[\"Bad\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<bool>(\"Simulate\")',
     's[\"Simulate\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<bool>(\"LossEvents\")',
     's[\"LossEvents\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
     's.Value<string>(\"Region\")',
     's[\"Region\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
     'result.Value<int>(\"ProtocolVersion\")',
     'result[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
     'result.Value<bool>(\"Managed\")',
     'result[\"Managed\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
     'result.Value<bool>(\"CanEnter\")',
     'result[\"CanEnter\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs",
     'result.Value<string>(\"Reason\")',
     'result[\"Reason\"]?.Value<string>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
     'response.Value<int>(\"ProtocolVersion\")',
     'response[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
     'map.Value.Value<double>(\"Share\")',
     'map.Value[\"Share\"]!.Value<double>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
     'map.Value.Value<int>(\"QueueSeconds\")',
     'map.Value[\"QueueSeconds\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
     'map.Value.Value<bool>(\"WeeklyBoss\")',
     'map.Value[\"WeeklyBoss\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"ProtocolVersion\")',
     'response[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"Seconds\")',
     'response[\"Seconds\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"Matched\")',
     'response[\"Matched\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"Target\")',
     'response[\"Target\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'poll.Value<int>(\"ProtocolVersion\")',
     'poll[\"ProtocolVersion\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'poll.Value<int>(\"Found\")',
     'poll[\"Found\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'poll.Value<bool>(\"Done\")',
     'poll[\"Done\"]!.Value<bool>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'poll.Value<int>(\"Looking\")',
     'poll[\"Looking\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"Looking\")',
     'response[\"Looking\"]!.Value<int>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<long>(\"ElapsedMs\")',
     'response[\"ElapsedMs\"]!.Value<long>()'),
    ("HarmonyProfiles/src/PBT.Client/UI/Matching.cs",
     'response.Value<int>(\"Loaded\")',
     'response[\"Loaded\"]!.Value<int>()'),
]
for path, old, new in jtoken_migrations:
    replace(path, old, new)

# SPT 5 renamed the hostility-evaluation arguments. Use positional Harmony
# names in both the signature and body; do not inject aliases into expression bodies.
pbt_client_root = root / "HarmonyProfiles/src/PBT.Client"

# Map indicators must not enumerate JObject.Properties through the IL2CPP
# Newtonsoft bridge; use the managed System.Text.Json parser.
replace(
    "HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
    """    private static async Task Fetch()
    {
        try
        {
            var response = JObject.Parse(await RequestHandler.GetJsonAsync("/pbt/world/maps"));
            if (response["ProtocolVersion"]!.Value<int>() != 1 || response["Maps"] is not JObject maps)
            {
                return;
            }

            var next = new Dictionary<string, Stat>(StringComparer.OrdinalIgnoreCase);
            foreach (var map in maps.Properties())
                next[map.Name] = new Stat
                {
                    Share = map.Value["Share"]!.Value<double>(),
                    QueueSeconds = map.Value["QueueSeconds"]!.Value<int>(),
                    WeeklyBoss = map.Value["WeeklyBoss"]!.Value<bool>(),
                };
            stats = next;
            changed = true;
        }
        catch (Exception ex)
        {
            Plugin.Report("Map online fetch failed: " + ex.Message);
        }
    }""",
    """    private static async Task Fetch()
    {
        try
        {
            using var document = System.Text.Json.JsonDocument.Parse(
                await RequestHandler.GetJsonAsync("/pbt/world/maps")
            );
            var rootElement = document.RootElement;
            if (
                !rootElement.TryGetProperty("ProtocolVersion", out var protocol)
                || !protocol.TryGetInt32(out var version)
                || version != 1
                || !rootElement.TryGetProperty("Maps", out var maps)
                || maps.ValueKind != System.Text.Json.JsonValueKind.Object
            )
                return;

            var next = new Dictionary<string, Stat>(StringComparer.OrdinalIgnoreCase);
            foreach (var map in maps.EnumerateObject())
            {
                var value = map.Value;
                double share = value.TryGetProperty("Share", out var shareElement)
                    && shareElement.TryGetDouble(out var shareValue) ? shareValue : 0d;
                int queueSeconds = value.TryGetProperty("QueueSeconds", out var queueElement)
                    && queueElement.TryGetInt32(out var queueValue) ? queueValue : 0;
                bool weeklyBoss = value.TryGetProperty("WeeklyBoss", out var bossElement)
                    && bossElement.ValueKind == System.Text.Json.JsonValueKind.True;
                next[map.Name] = new Stat
                {
                    Share = share,
                    QueueSeconds = queueSeconds,
                    WeeklyBoss = weeklyBoss,
                };
            }
            stats = next;
            changed = true;
        }
        catch (Exception ex)
        {
            Plugin.Report("Map online fetch failed: " + ex.Message);
        }
    }"""
)

# Keep the Factory 4 day/night aggregate nullable-safe.
replace(
    "HarmonyProfiles/src/PBT.Client/UI/MapIndicators.cs",
    """    private static bool TryStat(string id, out Stat stat)
    {
        if (!id.StartsWith("factory4", StringComparison.OrdinalIgnoreCase))
            return stats.TryGetValue(id, out stat!);
        bool day = stats.TryGetValue("factory4_day", out var d),
            night = stats.TryGetValue("factory4_night", out var n);
        stat =
            !day ? n!
            : !night ? d
            : new Stat
            {
                Share = d.Share + n.Share,
                QueueSeconds = Math.Min(d.QueueSeconds, n.QueueSeconds),
                WeeklyBoss = d.WeeklyBoss || n.WeeklyBoss,
            };
        return day || night;
    }""",
    """    private static bool TryStat(string id, out Stat stat)
    {
        if (!id.StartsWith("factory4", StringComparison.OrdinalIgnoreCase))
            return stats.TryGetValue(id, out stat!);

        var hasDay = stats.TryGetValue("factory4_day", out var day);
        var hasNight = stats.TryGetValue("factory4_night", out var night);
        if (!hasDay && !hasNight)
        {
            stat = null!;
            return false;
        }
        if (!hasDay)
        {
            stat = night!;
            return true;
        }
        if (!hasNight)
        {
            stat = day!;
            return true;
        }

        stat = new Stat
        {
            Share = day!.Share + night!.Share,
            QueueSeconds = Math.Min(day.QueueSeconds, night.QueueSeconds),
            WeeklyBoss = day.WeeklyBoss || night.WeeklyBoss,
        };
        return true;
    }"""
)

# AccessTools.TypeByName scans every loaded assembly and calls GetTypes(),
# which raises ReflectionTypeLoadException for SPT 5 IL2CPP wrapper assemblies.
# Resolve optional ORBIT types by exact name in each loaded assembly instead.
replace(
    "HarmonyProfiles/src/PBT.Client/Cheaters/OrbitCompat.cs",
    "internal static class OrbitCompat\n{",
    """internal static class OrbitCompat
{
    private static Type? FindLoadedType(string fullName)
    {
        foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
        {
            try
            {
                var type = assembly.GetType(fullName, false);
                if (type is not null)
                    return type;
            }
            catch { }
        }
        return null;
    }"""
)
replace("HarmonyProfiles/src/PBT.Client/Cheaters/OrbitCompat.cs",
        'AccessTools.TypeByName("Orbit.Api.OrbitBotControl")',
        'FindLoadedType("Orbit.Api.OrbitBotControl")')
replace("HarmonyProfiles/src/PBT.Client/Cheaters/OrbitCompat.cs",
        'AccessTools.TypeByName("Orbit.Systems.DormancySystem")',
        'FindLoadedType("Orbit.Systems.DormancySystem")')
replace("HarmonyProfiles/src/PBT.Client/Cheaters/OrbitCompat.cs",
        'AccessTools.TypeByName("Orbit.Systems.NativeGhostSystem")',
        'FindLoadedType("Orbit.Systems.NativeGhostSystem")')

# IL2CPP's Newtonsoft bridge exposes JObject's managed GetEnumerator with an
# incompatible Il2CppSystem IEnumerator signature. Parse the price response
# with System.Text.Json instead of enumerating JObject.
replace(
    "HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
    """    private static void LoadPrices()
    {
        if (prices.Count > 0)
            return;
        try
        {
            if (JObject.Parse(RequestHandler.PostJson("/pbt/raid/prices", "{}"))["Prices"] is JObject table)
                foreach (var pair in table)
                    prices[pair.Key] = (int)Math.Min(int.MaxValue, pair.Value?.Value<double>() ?? 0);
            Log($"Loaded {prices.Count} loot prices.");
        }
        catch (Exception ex)
        {
            Plugin.Report("Loot prices unavailable: " + ex.Message);
        }
    }""",
    """    private static void LoadPrices()
    {
        if (prices.Count > 0)
            return;
        try
        {
            using var document = System.Text.Json.JsonDocument.Parse(
                RequestHandler.PostJson("/pbt/raid/prices", "{}")
            );
            if (
                document.RootElement.TryGetProperty("Prices", out var table)
                && table.ValueKind == System.Text.Json.JsonValueKind.Object
            )
            {
                foreach (var property in table.EnumerateObject())
                {
                    if (!property.Value.TryGetDouble(out var value))
                        continue;
                    prices[property.Name] = (int)Math.Min(int.MaxValue, Math.Max(0d, value));
                }
            }
            Log($"Loaded {prices.Count} loot prices.");
        }
        catch (Exception ex)
        {
            Plugin.Report("Loot prices unavailable: " + ex.Message);
        }
    }"""
)

# Avoid Newtonsoft's Formatting overloads: the IL2CPP bridge's generated
# JToken.ToString(Formatting, Il2CppReferenceArray<JsonConverter>) is absent.
for source_file in pbt_client_root.rglob("*.cs"):
    source_text = source_file.read_text(encoding="utf-8-sig")
    source_text, formatting_count = re.subn(
        r"\.ToString\(\s*(?:Newtonsoft\.Json\.)?Formatting\.None\s*\)",
        ".ToString()",
        source_text,
    )
    if formatting_count:
        source_file.write_text(source_text, encoding="utf-8")
        print(f"Migrated {formatting_count} Newtonsoft Formatting.None ToString call(s) in {source_file}")

for source_file in pbt_client_root.rglob("*.cs"):
    source_text = source_file.read_text(encoding="utf-8-sig")
    match = re.search(
        r"(?m)^\s*(?:private|internal|public)\s+static\s+[\w.<>,?]+\s+TruceHostility\s*\(([^)]*)\)",
        source_text,
    )
    if not match:
        continue
    parameters = match.group(1)
    if not re.search(r"\b(?:source|target)\b", parameters):
        continue
    renamed = re.sub(r"\bsource\b", "__0", parameters)
    renamed = re.sub(r"\btarget\b", "__1", renamed)
    source_text = source_text[:match.start(1)] + renamed + source_text[match.end(1):]

    body_start = match.start(1) + len(renamed) + (match.end() - match.start(1) - len(parameters))
    while body_start < len(source_text) and source_text[body_start].isspace():
        body_start += 1
    if source_text.startswith("=>", body_start):
        body_end = source_text.find(";", body_start)
        if body_end < 0:
            raise RuntimeError(f"TruceHostility expression body not terminated in {source_file}")
        body_end += 1
    elif body_start < len(source_text) and source_text[body_start] == "{":
        depth = 0
        body_end = body_start
        for index in range(body_start, len(source_text)):
            if source_text[index] == "{":
                depth += 1
            elif source_text[index] == "}":
                depth -= 1
                if depth == 0:
                    body_end = index + 1
                    break
        if body_end == body_start:
            raise RuntimeError(f"TruceHostility block body not terminated in {source_file}")
    else:
        raise RuntimeError(f"TruceHostility body not found in {source_file}")

    body = source_text[body_start:body_end]
    body = re.sub(r"\bsource\b", "__0", body)
    body = re.sub(r"\btarget\b", "__1", body)
    source_text = source_text[:body_start] + body + source_text[body_end:]
    source_file.write_text(source_text, encoding="utf-8")
    print(f"Migrated SPT 5 TruceHostility positional arguments in {source_file}")
# BotHostilityService.EvaluateHostility returns a 16-byte struct. Harmony's
# IL2CPP trampoline overflows while marshaling it. Hook the first rule instead:
# CheckDeadTargetHostilityRule returns the 4-byte BotHostilityStatus enum.
cheater_roster = pbt_client_root / "Cheaters/CheaterRoster.cs"
cheater_source = cheater_roster.read_text(encoding="utf-8-sig")

# SPT 5 is 64-bit. Keep IL2CPP object identity as IntPtr instead of
# narrowing native pointers through IntPtr.ToInt32(), which overflows.
cheater_source, truce_groups_type_count = re.subn(
    r"HashSet<int>(\s+truceGroups\b)",
    r"HashSet<System.IntPtr>\1",
    cheater_source,
    count=1,
)
if truce_groups_type_count != 1:
    raise RuntimeError(f"Expected one truceGroups HashSet<int>, migrated {truce_groups_type_count}")
cheater_source, truce_pointer_count = re.subn(r"\.Pointer\.ToInt32\(\)", ".Pointer", cheater_source)
if truce_pointer_count != 3:
    raise RuntimeError(f"Expected three truce group pointer conversions, migrated {truce_pointer_count}")

truce_pattern = (
    r"private static void TruceHostility\(\s*"
    r"BotGroupInnerHostilityData __0,\s*"
    r"PlayerHostilityData __1,\s*"
    r"ref HostilityEvaluationResult __result\s*\)\s*\{.*?\n    \}"
)
truce_replacement = """private static bool TruceHostility(
        BotGroupInnerHostilityData __0,
        PlayerHostilityData __1,
        ref BotHostilityStatus __result
    )
    {
        var group = __0?.OwnedGroup?.TryCast<BotsGroup>();
        var mainPlayer = Singleton<GameWorld>.Instance?.MainPlayer;
        if (group is not null && IsTruced(group) && mainPlayer is not null && __1?.Player == mainPlayer)
        {
            __result = BotHostilityStatus.Neutral;
            return false;
        }
        return true;
    }"""
cheater_source, truce_count = re.subn(truce_pattern, truce_replacement, cheater_source, count=1, flags=re.S)
if truce_count != 1:
    raise RuntimeError(f"Expected one PBT TruceHostility method, migrated {truce_count}")
cheater_source, target_count = re.subn(
    r"typeof\(BotHostilityService\)", "typeof(CheckDeadTargetHostilityRule)", cheater_source, count=1
)
if target_count != 1:
    raise RuntimeError(f"Expected one unsafe BotHostilityService target, migrated {target_count}")
cheater_source, name_count = re.subn(
    r"nameof\(BotHostilityService\.EvaluateHostility\)",
    "nameof(CheckDeadTargetHostilityRule.EvaluateHostility)",
    cheater_source,
    count=1,
)
if name_count != 1:
    raise RuntimeError(f"Expected one BotHostilityService method name, migrated {name_count}")
cheater_source, patch_count = re.subn(
    r"(harmony\.Patch\(hostility,\s*)postfix:",
    r"\1prefix:",
    cheater_source,
    count=1,
)
if patch_count != 1:
    raise RuntimeError(f"Expected one PBT truce postfix registration, migrated {patch_count}")
cheater_roster.write_text(cheater_source, encoding="utf-8")
print("Migrated PBT truce hostility from the unsafe 16-byte service result to the first enum rule.")

# Every keyed Newtonsoft lookup must use the indexer in the IL2CPP client.
# JToken.Value<T>() is an extension over IEnumerable<JToken>; the IL2CPP bridge
# exposes that as Il2CppSystem.Collections.Generic.IEnumerable and cannot bind it.
# Use the JToken instance method ToObject<T>() for both keyed and scalar reads.
remaining_keyed_values = []
for source_file in pbt_client_root.rglob("*.cs"):
    source_text = source_file.read_text(encoding="utf-8-sig")
    if re.search(r"\.Value<[^>]+>\s*\(\s*[^)]", source_text):
        remaining_keyed_values.append(str(source_file))
assert not remaining_keyed_values, (
    "SPT 5 PBT client still contains keyed JToken.Value<T>(key) calls: "
    + ", ".join(remaining_keyed_values)
)

remaining_value_extensions = []
for source_file in pbt_client_root.rglob("*.cs"):
    source_text = source_file.read_text(encoding="utf-8-sig")
    source_text, count = re.subn(r"\.Value<([^>]+)>\(\)", r".ToObject<\1>()", source_text)
    if count:
        source_file.write_text(source_text, encoding="utf-8")
        print(f"Migrated {count} JToken.Value<T>() calls to ToObject<T>() in {source_file}")
    if re.search(r"\.Value<", source_text):
        remaining_value_extensions.append(str(source_file))
assert not remaining_value_extensions, (
    "SPT 5 PBT client still contains unsupported JToken.Value<T> calls: "
    + ", ".join(remaining_value_extensions)
)


# SPT 5's TarkovApplication.LocalGameCreate returns an IL2CPP Task, not a
# managed System.Threading.Tasks.Task. Bridge both directions around PBT's
# managed async matching simulation.
matching_file = pbt_client_root / "UI/Matching.cs"
matching_source = matching_file.read_text(encoding="utf-8-sig")
matching_replacements = [
    (
        "create?.ReturnType != typeof(Task)",
        "create?.ReturnType != typeof(Il2CppSystem.Threading.Tasks.Task)",
    ),
    (
        "method?.ReturnType != typeof(Task)",
        "method?.ReturnType != typeof(Il2CppSystem.Threading.Tasks.Task)",
    ),
    (
        "private static void AwaitingPlayers(LocalGame __instance, ref Task __result)",
        "private static void AwaitingPlayers(LocalGame __instance, ref Il2CppSystem.Threading.Tasks.Task __result)",
    ),
    (
        "__result = TrackPlayers(__instance, __result);",
        "__result = BridgeTask(TrackPlayers(__instance, AwaitTask(__result)));",
    ),
    (
        'Plugin.Report("Awaiting players status unavailable.");',
        'Plugin.Report("Local bot spawn progress hook unavailable.");',
    ),
    (
        "private static bool Create(TarkovApplication __instance, object[] __args, ref Task __result)",
        "private static bool Create(TarkovApplication __instance, object[] __args, ref Il2CppSystem.Threading.Tasks.Task __result)",
    ),
    (
        "private static bool FikaCreate(MethodBase __originalMethod, object[] __args, ref Task __result)",
        "private static bool FikaCreate(MethodBase __originalMethod, object[] __args, ref Il2CppSystem.Threading.Tasks.Task __result)",
    ),
    (
        '__result = Queue(__instance, settings.LocationId ?? "", () => (Task)create!.Invoke(__instance, __args), forward: true);',
        '__result = BridgeTask(Queue(__instance, settings.LocationId ?? "", () => AwaitTask(create!.Invoke(__instance, __args) as Il2CppSystem.Threading.Tasks.Task), forward: true));',
    ),
    (
        'var backend = AccessTools.TypeByName("Fika.Core.Main.Utils.FikaBackendUtils");\n        var isServer = AccessTools.PropertyGetter(backend, "IsServer");\n        var isTransit = AccessTools.PropertyGetter(backend, "IsTransit");',
        'var backend = FindLoadedType("Fika.Core.Main.Utils.FikaBackendUtils");\n        var isServer = backend is null ? null : AccessTools.PropertyGetter(backend, "IsServer");\n        var isTransit = backend is null ? null : AccessTools.PropertyGetter(backend, "IsTransit");',
    ),
    (
        'var method = AccessTools.TypeByName(name) is { } type ? AccessTools.Method(type, "CreateFikaGame") : null;',
        'var method = FindLoadedType(name) is { } type ? AccessTools.Method(type, "CreateFikaGame") : null;',
    ),
    (
        "Func<Task> start = () => (Task)__originalMethod.Invoke(null, __args);",
        "Func<Task> start = () => AwaitTask(__originalMethod.Invoke(null, __args) as Il2CppSystem.Threading.Tasks.Task);",
    ),
    (
        '__result = fikaHost!()\n                ? Queue(app, settings.LocationId ?? "", start)\n                : FollowHost(app, settings.LocationId ?? "", start);',
        '__result = BridgeTask(fikaHost!()\n                ? Queue(app, settings.LocationId ?? "", start)\n                : FollowHost(app, settings.LocationId ?? "", start));',
    ),
]
for old, new in matching_replacements:
    if old not in matching_source:
        raise RuntimeError(f"Matching SPT 5 task bridge source not found: {old[:100]}")
    matching_source = matching_source.replace(old, new, 1)

matching_source, bots_hook_count = re.subn(
    r"var bots = AccessTools\.Method\(typeof\(LocalGame\),\s*[^;]+\);",
    'var bots = AccessTools.Method(typeof(LocalGame), "LocalBotsSpawnInitialization");',
    matching_source,
    count=1,
)
if bots_hook_count != 1:
    raise RuntimeError(f"Expected one SPT 5 LocalGame bot-spawn hook, migrated {bots_hook_count}")

bridge_methods = """    private static Type? FindLoadedType(string fullName)
    {
        foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
        {
            try
            {
                var type = assembly.GetType(fullName, false);
                if (type is not null)
                    return type;
            }
            catch { }
        }
        return null;
    }

    private static Task AwaitTask(Il2CppSystem.Threading.Tasks.Task task)
    {
        var source = new TaskCompletionSource<bool>();
        if (task is null)
        {
            source.SetResult(true);
            return source.Task;
        }

        task.ContinueWith((Il2CppSystem.Action<Il2CppSystem.Threading.Tasks.Task>)(completed =>
        {
            if (completed.IsFaulted)
                source.TrySetException(new Exception(completed.Exception?.Message ?? "SPT local game creation failed."));
            else if (completed.IsCanceled)
                source.TrySetException(new Exception("SPT local game creation was cancelled."));
            else
                source.TrySetResult(true);
        }));
        return source.Task;
    }

    private static Il2CppSystem.Threading.Tasks.Task BridgeTask(Task task)
    {
        var source = new Il2CppSystem.Threading.Tasks.TaskCompletionSource<bool>();
        var context = System.Threading.SynchronizationContext.Current;
        task.ContinueWith(completed =>
        {
            void Complete()
            {
                if (completed.IsFaulted)
                    source.TrySetException(new Il2CppSystem.Exception(completed.Exception?.GetBaseException().Message ?? "PBT matching failed."));
                else if (completed.IsCanceled)
                    source.TrySetException(new Il2CppSystem.Exception("PBT matching was cancelled."));
                else
                    source.TrySetResult(true);
            }

            if (context is null)
                Complete();
            else
                context.Post(_ => Complete(), null);
        });
        return source.Task;
    }

"""
if "private static bool Create(TarkovApplication __instance" not in matching_source:
    raise RuntimeError("Matching.Create insertion point missing")
matching_source = matching_source.replace(
    "    private static bool Create(TarkovApplication __instance",
    bridge_methods + "    private static bool Create(TarkovApplication __instance",
    1,
)

# SPT 5 changed UpdateMatchingStatus from a string status to an enum stage.
# Preserve the simulated-online wording by mapping the local start stage to
# the corresponding server connection stage.
old_rename = r"""    private static void Rename(ref string status)
    {
        if (simulating && !ours && !handedOver)
        {
            handedOver = true;
            Plugin.Trace($"Matching guard: the game reported \"{status}\" during simulated matching, handing the screen over.");
        }

        if (onlineWording && status == "Local game starting...")
            status = "Connecting to server";
    }"""
new_rename = r"""    private static void Rename(ref EFT.UI.Matchmaker.EMatchingStage stage)
    {
        if (simulating && !ours && !handedOver)
        {
            handedOver = true;
            Plugin.Trace($"Matching guard: the game reported stage \"{stage}\" during simulated matching, handing the screen over.");
        }

        if (onlineWording && stage == EFT.UI.Matchmaker.EMatchingStage.LocalGameStarting)
            stage = EFT.UI.Matchmaker.EMatchingStage.ServerConnecting;
    }"""
if old_rename not in matching_source:
    raise RuntimeError("SPT 5 matching status rename source not found")
matching_source = matching_source.replace(old_rename, new_rename, 1)

matching_file.write_text(matching_source, encoding="utf-8")
print("Migrated PBT matching hooks to the SPT 5 IL2CPP Task contract.")

# SPT 5.0 IL2CPP contract fixes verified against the pinned GameLibs metadata.
# EFT's Assembly-CSharp references Newtonsoft.Json 13.0.0.0. Do not compile
# either client against NuGet Newtonsoft.Json 13.0.3.0: that creates a second
# JsonConverter contract and causes TypeLoadException while APBS loads EFT converters.
for client_project in (
    root / "HarmonyProfiles/src/PBT.Client/PBT.Client.csproj",
    root / "BotPlacementSystem/Client/acidphantasm-botplacementsystem.csproj",
):
    project_text = client_project.read_text(encoding="utf-8-sig")
    project_text = re.sub(
        r'\s*<PackageReference Include="Newtonsoft\.Json"[^>]*/>',
        "",
        project_text,
    )
    project_text = re.sub(
        r'\s*<Reference Include="Newtonsoft\.Json">.*?</Reference>',
        "",
        project_text,
        flags=re.S,
    )
    assert "Newtonsoft.Json" not in project_text, f"Private Newtonsoft reference remains in {client_project}"
    client_project.write_text(project_text, encoding="utf-8")


# SPT 5.0's GetOtherPlayerProfile returns an IL2CPP Task, not System.Threading.Tasks.Task.
# The custom PBT profile menu already owns the click flow, so wait for the upload
# there rather than patching an incompatible return type.
pbt_plugin = root / "HarmonyProfiles/src/PBT.Client/Plugin.cs"
s = pbt_plugin.read_text(encoding="utf-8-sig")

# Avoid AccessTools.TypeByName for an optional Fika type: it scans every loaded
# assembly and emits ReflectionTypeLoadException for SPT 5 IL2CPP converter wrappers.
fika_lookup_pattern = r'(?m)^([ \t]*)fikaPlayer\s*=\s*AccessTools\.TypeByName\("Fika\.Core\.Main\.Players\.FikaPlayer"\);'
fika_lookup_replacement = r'\1fikaPlayer = AppDomain.CurrentDomain.GetAssemblies()\n\1    .Select(assembly => assembly.GetType("Fika.Core.Main.Players.FikaPlayer", false))\n\1    .FirstOrDefault(type => type is not null);'
s, fika_count = re.subn(fika_lookup_pattern, fika_lookup_replacement, s)
if fika_count == 0 and 'AccessTools.TypeByName("Fika.Core.Main.Players.FikaPlayer")' in s:
    raise RuntimeError("Could not migrate PBT Fika type lookup")
if fika_count > 1:
    raise RuntimeError(f"Expected one PBT Fika type lookup, migrated {fika_count}")

view_lookup = """            var view = AccessTools.Method(
                typeof(ClientBackendSession),
                nameof(ClientBackendSession.GetOtherPlayerProfile),
                new[] { typeof(string) }
            );
"""
assert s.count(view_lookup) == 1, "Unexpected PBT GetOtherPlayerProfile lookup"
s = s.replace(view_lookup, "", 1)
view_patch = """            if (view?.ReturnType == typeof(Task<Result<OtherPlayerProfileDescriptor>>))
                harmony.Patch(view, prefix: new HarmonyMethod(typeof(Plugin), nameof(View)));
            else
                log?.LogWarning("PBT killer profile view delay disabled; GetOtherPlayerProfile uses an unsupported return type.");
"""
assert s.count(view_patch) == 1, "Unexpected PBT GetOtherPlayerProfile patch"
s = s.replace(view_patch, "", 1)
view_methods = """    private static bool View(ClientBackendSession __instance, string __0, ref Task<Result<OtherPlayerProfileDescriptor>> __result)
    {
        Task upload = pendingUpload;
        if (__0 != pendingAccount || upload.IsCompleted)
            return true;
        __result = ViewAfterUpload(__instance, __0, upload);
        return false;
    }

    private static async Task<Result<OtherPlayerProfileDescriptor>> ViewAfterUpload(
        ClientBackendSession session,
        string account,
        Task upload
    )
    {
        await upload;
        return await session.GetOtherPlayerProfile(account);
    }

"""
assert s.count(view_methods) == 1, "Unexpected PBT profile view delay methods"
s = s.replace(view_methods, "", 1)
wait_method = """    internal static async Task WaitForKillerUpload()
    {
        var upload = pendingUpload;
        if (!upload.IsCompleted)
        {
            var completed = await Task.WhenAny(upload, Task.Delay(TimeSpan.FromSeconds(15)));
            if (completed != upload)
            {
                log?.LogWarning("PBT killer snapshot upload is still pending after 15 seconds; opening the profile anyway.");
                return;
            }
        }

        try
        {
            await upload;
        }
        catch (Exception ex)
        {
            log?.LogWarning("PBT killer snapshot upload failed before profile view: " + ex.Message);
        }
    }

"""
started = "    private static void Started(GameWorld __instance)\n"
assert s.count(started) == 1, "PBT Started insertion point missing"
s = s.replace(started, wait_method + started, 1)
pbt_plugin.write_text(s, encoding="utf-8")


# Wait at the actual PBT profile-menu click before asking EFT to fetch the profile.
killer_menu = root / "HarmonyProfiles/src/PBT.Client/UI/KillerProfileMenu.cs"
s = killer_menu.read_text(encoding="utf-8-sig")
old_open = """            await ItemUiContext.Instance.ShowPlayerProfileScreen(target, EItemViewType.OtherPlayerProfileSimple);"""
new_open = """            await Plugin.WaitForKillerUpload();
            if (this == null || !isActiveAndEnabled || revision != currentRevision)
                return;
            await ItemUiContext.Instance.ShowPlayerProfileScreen(target, EItemViewType.OtherPlayerProfileSimple);"""
assert s.count(old_open) == 1, "Killer profile open call changed"
s = s.replace(old_open, new_open, 1)
killer_menu.write_text(s, encoding="utf-8")


# SPT 5 exposes UI backing members as properties, not Harmony-injectable fields.
death_ui = root / "HarmonyProfiles/src/PBT.Client/UI/DeathProfileUi.cs"
s = death_ui.read_text(encoding="utf-8-sig")
old_before = """    private static void BeforeShown(ReportPanel ____reportPanel)
    {
        if (____reportPanel == null)
            return;
        try
        {
            var menu = ____reportPanel.GetComponent<KillerProfileMenu>();"""
new_before = """    private static void BeforeShown(SessionResultExitStatus __instance)
    {
        var reportPanel = AccessTools.Property(typeof(SessionResultExitStatus), "_reportPanel")?.GetValue(__instance) as ReportPanel;
        if (reportPanel == null)
            return;
        try
        {
            var menu = reportPanel.GetComponent<KillerProfileMenu>();"""
assert s.count(old_before) == 1, "Death-screen BeforeShown contract changed"
s = s.replace(old_before, new_before, 1)
s = s.replace("            ____reportPanel.Close();", "            reportPanel.Close();", 1)

shown_start = s.index("    private static void Shown(")
shown_end = s.index("    internal static bool CareerAccount", shown_start)
shown = s[shown_start:shown_end]
assert "ReportPanel ____reportPanel" in shown and "ComplementaryButton ____showProfileButton" in shown, "Death-screen field injection signature changed"
shown = shown.replace(
    "        ReportPanel ____reportPanel,\n        EFT.Hideout.ComplementaryButton ____showProfileButton\n",
    "",
    1,
)
shown = shown.replace("        object[] __args,\n    )", "        object[] __args\n    )", 1)
shown = shown.replace(
    "    {\n        try\n        {\n",
    """    {
        var reportPanel = AccessTools.Property(typeof(SessionResultExitStatus), "_reportPanel")?.GetValue(__instance) as ReportPanel;
        var showProfileButton = AccessTools.Property(typeof(SessionResultExitStatus), "_showProfileButton")?.GetValue(__instance) as EFT.Hideout.ComplementaryButton;
        try
        {
""",
    1,
)
shown = shown.replace("____reportPanel", "reportPanel").replace("____showProfileButton", "showProfileButton")
s = s[:shown_start] + shown + s[shown_end:]

# The SPT 5 profile screen Show overload has five parameters and its report panel is a property.
old_profile_lookup = 'm => m.Name == "Show" && m.GetParameters().Length == 4'
new_profile_lookup = 'm => m.Name == "Show" && m.GetParameters().Length == 5 && m.GetParameters().Any(parameter => parameter.ParameterType == typeof(OtherPlayerProfile)) && m.GetParameters().Any(parameter => parameter.ParameterType == typeof(IEftSession))'
assert s.count(old_profile_lookup) == 1, "OtherPlayerProfileScreen Show lookup changed"
s = s.replace(old_profile_lookup, new_profile_lookup, 1)

before_profile_start = s.index("    private static void BeforeProfileShown(")
before_profile_end = s.index("    private static void ProfileShown(", before_profile_start)
before_profile = s[before_profile_start:before_profile_end]
before_profile = before_profile.replace(
    "private static void BeforeProfileShown(OtherPlayerProfile __0, IEftSession __3, ReportPanel ____reportPanel)",
    "private static void BeforeProfileShown(OtherPlayerProfile __0, IEftSession __3, OtherPlayerProfileScreen __instance)",
    1,
)
before_profile = before_profile.replace("____reportPanel", "reportPanel")
before_profile, count = re.subn(
    r'(private static void BeforeProfileShown\([^)]*\)\s*\{)',
    lambda match: match.group(1) + "\n        var reportPanel = AccessTools.Property(typeof(OtherPlayerProfileScreen), \"_reportPanel\")?.GetValue(__instance) as ReportPanel;",
    before_profile,
    count=1,
)
assert count == 1 and "var reportPanel =" in before_profile, "Could not inject SPT 5 report panel property into BeforeProfileShown"
s = s[:before_profile_start] + before_profile + s[before_profile_end:]

profile_start = s.index("    private static void ProfileShown(")
profile_end = s.index("    private static void ReportsInteractionUpdated", profile_start)
profile = s[profile_start:profile_end]
profile = profile.replace(
    "private static void ProfileShown(IEftSession __3, ReportPanel ____reportPanel)",
    "private static void ProfileShown(IEftSession __3, OtherPlayerProfileScreen __instance)",
    1,
)
profile = profile.replace("____reportPanel", "reportPanel")
profile, count = re.subn(
    r'(private static void ProfileShown\([^)]*\)\s*\{)',
    lambda match: match.group(1) + "\n        var reportPanel = AccessTools.Property(typeof(OtherPlayerProfileScreen), \"_reportPanel\")?.GetValue(__instance) as ReportPanel;",
    profile,
    count=1,
)
assert count == 1 and "var reportPanel =" in profile, "Could not inject SPT 5 report panel property into ProfileShown"
s = s[:profile_start] + profile + s[profile_end:]

lifetime_start = s.index("    private static void LifetimeShown(")
lifetime_end = s.rfind("\n}")
lifetime = s[lifetime_start:lifetime_end]
old_lifetime_signature = """    private static void LifetimeShown(
        EFT.Counters.CountersCollection ____pmcStats,
        int ____registrationDate,
        bool ____selfStats,
        LocalizedText ____overallLifetimeLabel
    )"""
new_lifetime_signature = """    private static void LifetimeShown(OverallStatsPanel __instance)"""
assert lifetime.count(old_lifetime_signature) == 1, "OverallStatsPanel lifetime hook signature changed"
lifetime = lifetime.replace(old_lifetime_signature, new_lifetime_signature, 1)
lifetime = lifetime.replace(
    "        try\n        {\n",
    """        try
        {
            var pmcStats = AccessTools.Property(typeof(OverallStatsPanel), "_pmcStats")?.GetValue(__instance) as EFT.Counters.CountersCollection;
            var registrationDate = (int?)AccessTools.Property(typeof(OverallStatsPanel), "_registrationDate")?.GetValue(__instance) ?? 0;
            var selfStats = (bool?)AccessTools.Property(typeof(OverallStatsPanel), "_selfStats")?.GetValue(__instance) ?? true;
            var overallLifetimeLabel = AccessTools.Property(typeof(OverallStatsPanel), "_overallLifetimeLabel")?.GetValue(__instance) as LocalizedText;
            if (overallLifetimeLabel == null)
                return;
""",
    1,
)
lifetime = lifetime.replace("____pmcStats", "pmcStats").replace("____registrationDate", "registrationDate").replace("____selfStats", "selfStats").replace("____overallLifetimeLabel", "overallLifetimeLabel")
s = s[:lifetime_start] + lifetime + s[lifetime_end:]
death_ui.write_text(s, encoding="utf-8")


# HideoutScreenOverlay and HideoutScreenRear expose these members as properties.
hideout_gate = root / "HarmonyProfiles/src/PBT.Client/UI/HideoutAccessGate.cs"
s = hideout_gate.read_text(encoding="utf-8-sig")
old_show = """        var show = AccessTools.Method(
            typeof(HideoutScreenOverlay),
            "Show",
            new[] { typeof(HideoutPlayerOwner), typeof(bool), typeof(IEftSession), typeof(AreaData[]), typeof(HideoutScreenRear) }
        );"""
new_show = """        var show = AccessTools.FirstMethod(
            typeof(HideoutScreenOverlay),
            method =>
            {
                var parameters = method.GetParameters();
                return method.Name == "Show"
                    && parameters.Length == 5
                    && parameters[0].ParameterType == typeof(HideoutPlayerOwner)
                    && parameters[1].ParameterType == typeof(bool)
                    && parameters[2].ParameterType == typeof(IEftSession)
                    && parameters[4].ParameterType == typeof(HideoutScreenRear);
            }
        );"""
assert s.count(old_show) == 1, "HideoutScreenOverlay.Show lookup changed"
s = s.replace(old_show, new_show, 1)
hideout_gate.write_text(s, encoding="utf-8")


# Do not let an optional Hideout UI contract disable PBT raid/killer capture.
pbt_plugin = root / "HarmonyProfiles/src/PBT.Client/Plugin.cs"
s = pbt_plugin.read_text(encoding="utf-8-sig")
old_gate_install = "            HideoutAccessGate.Install(harmony);"
new_gate_install = """            try
            {
                HideoutAccessGate.Install(harmony);
            }
            catch (Exception ex)
            {
                log?.LogWarning("PBT hideout access gate disabled; raid and killer capture remain active. " + ex.Message);
            }"""
assert s.count(old_gate_install) == 1, "HideoutAccessGate install call changed"
s = s.replace(old_gate_install, new_gate_install, 1)
old_btr_install = "            BtrGuard.Install(harmony);"
new_btr_install = """            try
            {
                BtrGuard.Install(harmony);
            }
            catch (Exception ex)
            {
                log?.LogWarning("PBT BTR guard disabled; raid and killer capture remain active. " + ex.Message);
            }"""
assert s.count(old_btr_install) == 1, "BtrGuard install call changed"
s = s.replace(old_btr_install, new_btr_install, 1)
old_visit_install = "            HideoutVisitGuard.Install(harmony);"
new_visit_install = """            try
            {
                HideoutVisitGuard.Install(harmony);
            }
            catch (Exception ex)
            {
                log?.LogWarning("PBT hideout visit guard disabled; raid and killer capture remain active. " + ex.Message);
            }"""
assert s.count(old_visit_install) == 1, "HideoutVisitGuard install call changed"
s = s.replace(old_visit_install, new_visit_install, 1)
pbt_plugin.write_text(s, encoding="utf-8")


# Avoid a native-body collision in IL2CPP. ManualFixedUpdate shares its body
# with unrelated rendering methods, so this optional cheater movement hook is unsafe.
replace(
    "HarmonyProfiles/src/PBT.Client/Cheaters/CheaterRoster.cs",
    """        var steer = AccessTools.Method(typeof(BotSteering), nameof(BotSteering.ManualFixedUpdate));
        if (steer is null)
            Plugin.Report("Cheater spinbot movement fix unavailable.");
        else
            harmony.Patch(steer, postfix: new HarmonyMethod(typeof(CheaterRoster), nameof(SpinMove)));""",
    """        Plugin.Report("Cheater spinbot movement fix disabled on SPT 5; ManualFixedUpdate has a shared IL2CPP body.");"""
)


# The 5.0 bot hostility pipeline uses CheckDeadTargetHostilityRule and
# BotGroupHostility, not the removed BotsGroup.IsPlayerEnemy/AddEnemy methods.
btr_guard = root / "HarmonyProfiles/src/PBT.Client/Cheaters/BtrGuard.cs"
btr_guard.write_text("""using EFT;
using HarmonyLib;

namespace PBT.Client.Cheaters;

// Keeps every bot, cheaters included, from treating the BTR as an enemy.
// SPT 5.0 evaluates hostility through CheckDeadTargetHostilityRule and
// BotGroupHostility; the 4.x IsPlayerEnemy/AddEnemy hooks no longer exist.
internal static class BtrGuard
{
    internal static void Install(PBT.Client.PatchRouter harmony)
    {
        var botRule = AccessTools.Method(
            typeof(CheckDeadTargetHostilityRule),
            nameof(CheckDeadTargetHostilityRule.EvaluateHostility),
            new[] { typeof(BotGroupInnerHostilityData), typeof(BotHostilityData) }
        );
        var addEnemy = AccessTools.Method(typeof(BotGroupHostility), nameof(BotGroupHostility.AddEnemyAction));
        var isEnemy = AccessTools.Method(typeof(BotsGroup), nameof(BotsGroup.IsEnemy), new[] { typeof(IPlayer) });

        if (botRule == null)
            throw new MissingMethodException("SPT 5.0 bot hostility rule unavailable.");

        harmony.Patch(botRule, prefix: new HarmonyMethod(typeof(BtrGuard), nameof(BotRule)));
        if (addEnemy != null)
            harmony.Patch(addEnemy, prefix: new HarmonyMethod(typeof(BtrGuard), nameof(AddEnemyAction)));
        if (isEnemy != null)
            harmony.Patch(isEnemy, prefix: new HarmonyMethod(typeof(BtrGuard), nameof(IsEnemy)));
    }

    internal static bool IsBtr(IPlayer? player)
    {
        try
        {
            return player?.AIData?.BotOwner?.Profile?.Info?.Settings?.Role == WildSpawnType.shooterBTR;
        }
        catch
        {
            return false;
        }
    }

    private static bool IsBtrGroup(object? group)
    {
        try
        {
            if (group is BotsGroup botsGroup)
                return botsGroup.InitialBotType == WildSpawnType.shooterBTR;
            var role = group == null ? null : AccessTools.Property(group.GetType(), "InitialBotType")?.GetValue(group);
            return role is WildSpawnType spawnType && spawnType == WildSpawnType.shooterBTR;
        }
        catch
        {
            return false;
        }
    }

    private static bool IsBtrGroup(BotGroupInnerHostilityData? data) =>
        data?.InitialBotRole == WildSpawnType.shooterBTR || IsBtrGroup(data?.OwnedGroup);

    private static bool BotRule(
        BotGroupInnerHostilityData __0,
        BotHostilityData __1,
        ref BotHostilityStatus __result
    )
    {
        var target = __1?.Player;
        if (target == null || target.HealthController?.IsAlive != true)
            return true;
        if (!IsBtrGroup(__0) && !IsBtr(target))
            return true;

        __result = BotHostilityStatus.Neutral;
        return false;
    }

    private static bool AddEnemyAction(BotGroupHostility __instance, IPlayer __0) =>
        __0 == null || (!IsBtrGroup(__instance?.OwnedGroup) && !IsBtr(__0));

    private static bool IsEnemy(BotsGroup __instance, IPlayer __0, ref bool __result)
    {
        if (!IsBtrGroup(__instance) && !IsBtr(__0))
            return true;

        __result = false;
        return false;
    }
}
""", encoding="utf-8")


# Hideout visit guard: SPT 5 has a five-argument profile Show overload and
# exposes the hideout button as a property. Keep the optional guard fail-soft.
hideout_visit = root / "HarmonyProfiles/src/PBT.Client/UI/HideoutVisitGuard.cs"
s = hideout_visit.read_text(encoding="utf-8-sig")
if "using EFT;\n" not in s:
    s = s.replace("using System.Reflection;\n", "using System.Reflection;\nusing EFT;\n", 1)
s = s.replace(
    'm => m.Name == "Show" && m.GetParameters().Length == 4',
    'm => m.Name == "Show" && m.GetParameters().Length == 5 && m.GetParameters().Any(parameter => parameter.ParameterType == typeof(OtherPlayerProfile)) && m.GetParameters().Any(parameter => parameter.ParameterType == typeof(IEftSession))',
)
s = s.replace("HideoutButton?.FieldType", "HideoutButton?.PropertyType")
s = s.replace(
    "private static DefaultUIButton? disabled;",
    "private static object? disabled;\n    private static bool disabledInteractive;\n    private static string disabledTooltip = string.Empty;"
)
s = s.replace(
    "GameMember.MemberType(HideoutButton) != typeof(DefaultUIButton)",
    "GameMember.MemberType(HideoutButton) != typeof(DefaultUiButtonNewStyle)"
)
s = s.replace(
    'var menu = AccessTools.FirstMethod(typeof(MenuScreen), m => m.Name == "Show" && m.GetParameters().Length == 3);',
    'var menus = AccessTools.GetDeclaredMethods(typeof(MenuScreen)).Where(method => method.Name == "Show" && (method.GetParameters().Length == 1 || method.GetParameters().Length == 5)).ToArray();'
)
s = s.replace("            || menu == null", "            || menus.Length == 0")
s = s.replace(
    '        harmony.Patch(menu, postfix: new HarmonyMethod(typeof(HideoutVisitGuard), nameof(MenuShown)));',
    '        foreach (var menu in menus)\n            harmony.Patch(menu, postfix: new HarmonyMethod(typeof(HideoutVisitGuard), nameof(MenuShown)));'
)
profile_start = s.index("    private static void ProfileShown(")
profile_end = s.index("    private static bool BeforeLoad()", profile_start)
new_profile = """    private static void ProfileShown(OtherPlayerProfileScreen __instance)
    {
        try
        {
            var button = GameMember.GetValue(HideoutButton, __instance);
            if (button == null)
                return;

            var type = button.GetType();
            var interactive = AccessTools.Property(type, "IsInteractive");
            var tooltip = AccessTools.Property(type, "_tooltip");
            var setAvailability = AccessTools.Method(type, "SetAvailability", new[] { typeof(bool), typeof(string) });
            if (interactive == null || setAvailability == null)
                throw new MissingMemberException("DefaultUiButtonNewStyle availability contract unavailable.");

            if (!sessionEnd)
            {
                if (ReferenceEquals(button, disabled))
                {
                    setAvailability.Invoke(button, new object[] { disabledInteractive, disabledTooltip });
                    disabled = null;
                }
                return;
            }

            var isInteractive = (bool)(interactive.GetValue(button) ?? false);
            if (!isInteractive)
                return;

            disabled = button;
            disabledInteractive = isInteractive;
            disabledTooltip = tooltip?.GetValue(button) as string ?? string.Empty;
            setAvailability.Invoke(button, new object[] { false, Reason });
        }
        catch (Exception ex)
        {
            Plugin.Report("Hideout visit guard failed: " + ex.Message);
        }
    }

"""
s = s[:profile_start] + new_profile + s[profile_end:]
hideout_visit.write_text(s, encoding="utf-8")


# Restore Live-like Scav late entry on SPT 5.0. The old RaidTimeAdjustmentService
# was removed from the SPT 5 API, so install an equivalent ABPS postfix on the
# completed StartLocalRaidAsync response. It changes only player-Scav raids.
replace(
    "BotPlacementSystem/Server/Controllers/PmcSpawns.cs",
    """        var mapMinMax = ModConfig.Config.PmcConfig.StartingPMCs.MapLimits[location];
        var minPmcCount = mapMinMax.Min;
        var maxPmcCount = mapMinMax.Max;
        var generatedPmcCount = randomUtil.GetInt(minPmcCount, maxPmcCount);""",
    """        if (!ModConfig.Config.PmcConfig.StartingPMCs.Enable || location.Contains("labyrinth"))
        {
            return startingPmcWaveInfo;
        }

        // The remaining-raid-time bands below determine the count. Do not index
        // the legacy map-limit table here: SPT 5 adds maps that table does not know.
        var generatedPmcCount = 0;"""
)

raid_timing_patch = root / "BotPlacementSystem/Server/Patches/ScavRaidTimingPatch.cs"
raid_timing_patch.write_text(r"""using System.Globalization;
using System.Reflection;
using BotPlacementSystemServer.Controllers;
using BotPlacementSystemServer.Globals;
using HarmonyLib;
using SPTarkov.Common.Models.Logging;
using SPTarkov.DI.Annotations;
using SPTarkov.Reflection.Patching;
using SPTarkov.Server.Core.Helpers;
using SPTarkov.Server.Core.Models.Eft.Common;
using SPTarkov.Server.Core.Models.Eft.Match;
using SPTarkov.Server.Core.Models.Enums;
using SPTarkov.Server.Core.Services.InRaid;
using SPTarkov.Server.Core.Utils;

namespace BotPlacementSystemServer.Patches;

[Injectable]
public class ScavRaidTimingPatch : AbstractPatch
{
    private const double TrainArrivalDelayObservedSeconds = 90d;

    private static PmcSpawns _pmcSpawns = null!;
    private static ScavSpawns _scavSpawns = null!;
    private static RandomUtil _randomUtil = null!;
    private static WeightedRandomHelper _weightedRandomHelper = null!;
    private static ISptLogger<ScavRaidTimingPatch> _logger = null!;

    private static readonly Dictionary<string, double> CommonReductionWeights = new()
    {
        ["40"] = 2, ["42"] = 2, ["44"] = 2, ["46"] = 2, ["48"] = 2,
        ["50"] = 2, ["52"] = 2, ["54"] = 2, ["56"] = 2, ["58"] = 2,
        ["60"] = 2, ["62"] = 2, ["64"] = 2, ["66"] = 2, ["68"] = 2,
        ["70"] = 1
    };

    private sealed record RaidTimingProfile(
        double ReducedChancePercent,
        Dictionary<string, double> ReductionPercentWeights
    );

    private static readonly RaidTimingProfile DefaultProfile = new(
        95,
        new Dictionary<string, double>
        {
            ["10"] = 1, ["20"] = 2, ["30"] = 5, ["40"] = 5,
            ["50"] = 5, ["60"] = 2, ["70"] = 1
        }
    );

    // These are the per-map SPT 4.1 scav timing defaults, retained as the
    // baseline for SPT 5.0. Interchange always starts late, leaving about
    // 12–24 minutes on its standard 40-minute raid.
    private static readonly Dictionary<string, RaidTimingProfile> MapProfiles = new(StringComparer.OrdinalIgnoreCase)
    {
        ["bigmap"] = new(100, CommonReductionWeights),
        ["factory4_day"] = new(95, new Dictionary<string, double>
        {
            ["5"] = 2, ["20"] = 3, ["25"] = 3, ["30"] = 5,
            ["40"] = 5, ["50"] = 5, ["60"] = 2, ["65"] = 2
        }),
        ["factory4_night"] = new(75, new Dictionary<string, double>
        {
            ["20"] = 4, ["30"] = 3, ["40"] = 3, ["60"] = 2, ["65"] = 2
        }),
        ["interchange"] = new(100, CommonReductionWeights),
        ["rezervbase"] = new(95, new Dictionary<string, double>
        {
            ["20"] = 3, ["30"] = 3, ["40"] = 4, ["50"] = 4, ["60"] = 2
        }),
        ["laboratory"] = new(100, CommonReductionWeights),
        ["lighthouse"] = new(100, CommonReductionWeights),
        ["shoreline"] = new(100, CommonReductionWeights),
        ["tarkovstreets"] = new(100, CommonReductionWeights),
        ["woods"] = new(100, CommonReductionWeights),
        ["sandbox"] = new(95, new Dictionary<string, double>
        {
            ["20"] = 3, ["30"] = 5, ["40"] = 5, ["50"] = 4, ["60"] = 1, ["65"] = 1
        }),
        ["sandbox_high"] = new(100, CommonReductionWeights)
    };

    public ScavRaidTimingPatch(
        PmcSpawns pmcSpawns,
        ScavSpawns scavSpawns,
        RandomUtil randomUtil,
        WeightedRandomHelper weightedRandomHelper,
        ISptLogger<ScavRaidTimingPatch> logger)
    {
        _pmcSpawns = pmcSpawns;
        _scavSpawns = scavSpawns;
        _randomUtil = randomUtil;
        _weightedRandomHelper = weightedRandomHelper;
        _logger = logger;
    }

    protected override MethodBase GetTargetMethod()
    {
        return AccessTools.Method(
            typeof(LocationLifecycleService),
            nameof(LocationLifecycleService.StartLocalRaidAsync)
        );
    }

    [PatchPostfix]
    public static void Postfix(
        StartLocalRaidRequestData request,
        ref Task<StartLocalRaidResponseData> __result)
    {
        if (
            request is null
            || __result is null
            || request.Transition is not null
            || (
                !string.Equals(request.PlayerSide, "savage", StringComparison.OrdinalIgnoreCase)
                && !string.Equals(request.PlayerSide, "scav", StringComparison.OrdinalIgnoreCase)
            )
        )
        {
            return;
        }

        __result = ApplyScavRaidTimingAsync(__result, request);
    }

    private static async Task<StartLocalRaidResponseData> ApplyScavRaidTimingAsync(
        Task<StartLocalRaidResponseData> original,
        StartLocalRaidRequestData request)
    {
        var response = await original;
        if (response.LocationLoot is not { } locationBase)
        {
            return response;
        }

        try
        {
            var locationName = (request.Location ?? locationBase.Id).ToLowerInvariant();
            if (string.IsNullOrWhiteSpace(locationName))
            {
                return response;
            }

            var baseRaidMinutes = locationBase.EscapeTimeLimitPVE is > 0
                ? locationBase.EscapeTimeLimitPVE.Value
                : locationBase.EscapeTimeLimit;
            if (baseRaidMinutes <= 1d)
            {
                return response;
            }

            var profile = GetMapProfile(locationName);
            if (!_randomUtil.GetChance100(profile.ReducedChancePercent))
            {
                _logger.Debug($"[ABPS] Scav raid timing: {locationName} retained full raid duration.");
                return response;
            }

            var reductionPercent = int.Parse(
                _weightedRandomHelper.GetWeightedValue(profile.ReductionPercentWeights),
                CultureInfo.InvariantCulture
            );
            var remainingRaidMinutes = Math.Max(
                1d,
                Math.Floor(baseRaidMinutes * (100d - reductionPercent) / 100d)
            );
            var elapsedSeconds = Math.Max(0d, (baseRaidMinutes - remainingRaidMinutes) * 60d);
            if (elapsedSeconds <= 0d)
            {
                return response;
            }

            var remainingRaidSeconds = remainingRaidMinutes * 60d;
            AdjustTrainExits(locationBase, baseRaidMinutes, remainingRaidMinutes, elapsedSeconds);

            // The SPT 5 client builds GameTimer from the map's original raid
            // duration and UnixDateTime. Shortening EscapeTimeLimit alone is
            // ignored by the client timer (the previous test still showed 40:00).
            // Model a raid already in progress: keep the full duration, but
            // move the raid's Unix start timestamp back by the simulated elapsed time.
            var elapsedWholeSeconds = (int)Math.Floor(elapsedSeconds);
            locationBase.UnixDateTime = Math.Max(0L, locationBase.UnixDateTime - elapsedWholeSeconds);

            // Preserve the full map duration for both standard and PvE timer readers.
            locationBase.EscapeTimeLimit = baseRaidMinutes;
            locationBase.EscapeTimeLimitPVE = (int)baseRaidMinutes;

            locationBase.BotStart = Math.Max(0, locationBase.BotStart - elapsedWholeSeconds);
            if (ModConfig.Config.ScavConfig.Waves.Enable)
            {
                locationBase.BotStop = Math.Max(
                    0,
                    (int)remainingRaidSeconds - ModConfig.Config.ScavConfig.Waves.StopSpawns
                );
            }
            else
            {
                locationBase.BotStop = Math.Max(0, locationBase.BotStop - elapsedWholeSeconds);
            }

            var remainingPmcCount = -1;
            var remainingScavWaveCount = -1;

            // Match the old SPT/ABPS threshold: a very early entry should not
            // rebuild the bot population. Once more than a minute has elapsed,
            // regenerate the PMC population and the late-start Scav waves.
            if (elapsedSeconds > 60d)
            {
                remainingPmcCount = AdjustBossAndPmcSpawns(
                    locationBase,
                    locationName,
                    remainingRaidSeconds,
                    elapsedSeconds
                );
                remainingScavWaveCount = AdjustScavWaves(
                    locationBase,
                    locationName,
                    remainingRaidSeconds,
                    elapsedSeconds
                );
            }

            _logger.Info(
                $"[ABPS] Scav late entry on {locationName}: reduced {reductionPercent}%, " +
                $"elapsed {elapsedSeconds / 60d:0} min, remaining {remainingRaidMinutes:0} min, " +
                $"map duration {baseRaidMinutes:0} min, raid UnixDateTime shifted to {locationBase.UnixDateTime}, " +
                $"remaining PMCs {remainingPmcCount}, Scav waves {remainingScavWaveCount}."
            );
        }
        catch (Exception ex)
        {
            // Timing must never prevent a raid from starting if another mod
            // changes a map model or one of ABPS's spawn profiles.
            _logger.Error($"[ABPS] Could not apply Scav late-entry timing: {ex}");
        }

        return response;
    }

    private static RaidTimingProfile GetMapProfile(string locationName)
    {
        if (MapProfiles.TryGetValue(locationName, out var profile))
        {
            return profile;
        }

        return locationName switch
        {
            "factory_event" => MapProfiles["factory4_day"],
            "laboratory_dark" or "laboratory_event" => MapProfiles["laboratory"],
            "lighthouse2" => MapProfiles["lighthouse"],
            "sandbox_start" => MapProfiles["sandbox"],
            _ => DefaultProfile
        };
    }

    private static int AdjustBossAndPmcSpawns(
        LocationBase locationBase,
        string locationName,
        double remainingRaidSeconds,
        double elapsedSeconds)
    {
        var originalSpawns = locationBase.BossLocationSpawn ?? [];
        var retainedBosses = originalSpawns
            .Where(spawn => !IsPmc(spawn.BossName))
            .Where(spawn => !spawn.Time.HasValue || spawn.Time.Value < 0d || spawn.Time.Value > elapsedSeconds)
            .ToList();

        foreach (var boss in retainedBosses)
        {
            if (boss.Time.HasValue && boss.Time.Value >= 0d)
            {
                boss.Time = Math.Max(1d, boss.Time.Value - elapsedSeconds);
            }
        }

        var remainingPmcs = _pmcSpawns.GenerateScavRaidRemainingPmcs(locationName, remainingRaidSeconds);
        locationBase.BossLocationSpawn = remainingPmcs.Concat(retainedBosses).ToList();

        return remainingPmcs.Sum(spawn =>
        {
            var escorts = int.TryParse(
                spawn.BossEscortAmount,
                NumberStyles.Integer,
                CultureInfo.InvariantCulture,
                out var count
            ) ? count : 0;
            return 1 + Math.Max(0, escorts);
        });
    }

    private static int AdjustScavWaves(
        LocationBase locationBase,
        string locationName,
        double remainingRaidSeconds,
        double elapsedSeconds)
    {
        var lateStartWaves = _scavSpawns.GetLateStartMapData(locationName, remainingRaidSeconds);
        if (lateStartWaves.Count > 0)
        {
            locationBase.Waves = lateStartWaves;
            return lateStartWaves.Count;
        }

        // Maps not yet covered by ABPS use their native SPT waves. Remove
        // waves that would already have fired and shift future waves forward.
        var elapsedWholeSeconds = (int)Math.Floor(elapsedSeconds);
        var remainingWaves = (locationBase.Waves ?? [])
            .Where(wave => wave.TimeMax > elapsedSeconds)
            .ToList();

        foreach (var wave in remainingWaves)
        {
            wave.TimeMin = Math.Max(0, wave.TimeMin - elapsedWholeSeconds);
            wave.TimeMax = Math.Max(0, wave.TimeMax - elapsedWholeSeconds);
        }

        locationBase.Waves = remainingWaves;
        return remainingWaves.Count;
    }

    private static bool IsPmc(string? bossName)
    {
        return string.Equals(bossName, "pmcUSEC", StringComparison.OrdinalIgnoreCase)
            || string.Equals(bossName, "pmcBEAR", StringComparison.OrdinalIgnoreCase);
    }

    private static void AdjustTrainExits(
        LocationBase locationBase,
        double baseRaidMinutes,
        double remainingRaidMinutes,
        double elapsedSeconds)
    {
        foreach (var exit in locationBase.Exits)
        {
            if (exit.PassageRequirement != RequirementState.Train)
            {
                continue;
            }

            var originalMinTime = exit.MinTimePVE ?? exit.MinTime ?? 0d;
            var originalCount = exit.CountPVE ?? exit.Count ?? 0;
            var originalExfiltrationTime = exit.ExfiltrationTimePVE ?? exit.ExfiltrationTime;
            var earliestDepartureMinutes = (
                originalMinTime + originalCount + originalExfiltrationTime + TrainArrivalDelayObservedSeconds
            ) / 60d;
            var latestRemainingAfterDeparture = baseRaidMinutes - earliestDepartureMinutes;

            if (remainingRaidMinutes < latestRemainingAfterDeparture)
            {
                exit.Chance = 0d;
                exit.ChancePVE = 0d;
                continue;
            }

            if (exit.MinTime.HasValue)
            {
                exit.MinTime = Math.Max(0d, exit.MinTime.Value - elapsedSeconds);
            }
            if (exit.MaxTime.HasValue)
            {
                exit.MaxTime = Math.Max(0d, exit.MaxTime.Value - elapsedSeconds);
            }
            if (exit.MinTimePVE.HasValue)
            {
                exit.MinTimePVE = Math.Max(0d, exit.MinTimePVE.Value - elapsedSeconds);
            }
            if (exit.MaxTimePVE.HasValue)
            {
                exit.MaxTimePVE = Math.Max(0d, exit.MaxTimePVE.Value - elapsedSeconds);
            }
        }
    }
}
""", encoding="utf-8")

print("Installed SPT 5 Scav raid timing patch source:", raid_timing_patch)
