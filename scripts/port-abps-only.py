"""ABPS-only SPT 5.0 follow-up migrations after the pinned overlay."""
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

# Install the standalone late-scav raid implementation.
import json
from shutil import copyfile
base = root / "BotPlacementSystem/Server"
copyfile("overlays/abps/LateScavRaidPatch.cs", base / "Patches/LateScavRaidPatch.cs")

replace("BotPlacementSystem/Server/Models/AbpsConfig.cs",
        "public record AbpsConfig\n{",
        """public record AbpsConfig
{
    [JsonPropertyName("lateScavRaid")] public LateScavRaidConfig LateScavRaid { get; set; } = new();""")
with (base / "Models/AbpsConfig.cs").open("a", encoding="utf-8") as file:
    file.write("""
public sealed record LateScavRaidConfig
{
    [JsonPropertyName("enable")] public bool Enable { get; set; } = true;
    [JsonPropertyName("minRemainingFraction")] public double MinRemainingFraction { get; set; } = 0.18;
    [JsonPropertyName("maxRemainingFraction")] public double MaxRemainingFraction { get; set; } = 0.40;
    [JsonPropertyName("minRemainingPmcs")] public int MinRemainingPmcs { get; set; } = 0;
    [JsonPropertyName("maxRemainingPmcs")] public int MaxRemainingPmcs { get; set; } = 4;
    [JsonPropertyName("survivorCapFraction")] public double SurvivorCapFraction { get; set; } = 0.25;
}
""")

# Disable PMC reinforcements: all PMCs are placed at the start of a normal raid.
default = base / "Defaults/config.default.json"
data = json.loads(default.read_text(encoding="utf-8-sig"))
data["lateScavRaid"] = {"enable": True, "minRemainingFraction": 0.18, "maxRemainingFraction": 0.40, "minRemainingPmcs": 0, "maxRemainingPmcs": 4, "survivorCapFraction": 0.25}
data["pmcConfig"]["waves"]["enable"] = False
default.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

# Reuse upstream PMC generation, but pass a strict raid-local population count.
p = base / "Controllers/PmcSpawns.cs"
s = p.read_text(encoding="utf-8-sig")
old = "GenerateScavRaidRemainingPmcs(string location, double remainingRaidTime)"
assert s.count(old) == 1
s = s.replace(old, "GenerateScavRaidRemainingPmcs(string location, double remainingRaidTime, int? countOverride = null)")
start = s.index("        generatedPmcCount = remainingRaidTime switch", s.index("public List<BossLocationSpawn> GenerateScavRaidRemainingPmcs"))
end = s.index("        while (currentPmcCount < generatedPmcCount)", start)
s = s[:start] + """        generatedPmcCount = countOverride ?? (remainingRaidTime switch
        {
            >= 3000 => randomUtil.GetInt(7, 10),
            >= 2400 => randomUtil.GetInt(6, 9),
            >= 1800 => randomUtil.GetInt(5, 8),
            >= 1200 => randomUtil.GetInt(4, 6),
            >= 600  => randomUtil.GetInt(2, 4),
            _       => randomUtil.GetInt(1, 2)
        });
        if (countOverride.HasValue)
        {
            groupChance = 0;
            ignoreMaxBotCaps = true;
        }
        else if ((location.Contains("factory") || location.Contains("labyrinth") || location.Contains("laboratory")) && generatedPmcCount >= 8)
            generatedPmcCount -= 2;

""" + s[end:]
# The preceding random map count is redundant and can reject zero-sized ranges.
a = s.index("public List<BossLocationSpawn> GenerateScavRaidRemainingPmcs")
s = s[:a] + s[a:].replace("var generatedPmcCount = randomUtil.GetInt(minPmcCount, maxPmcCount);", "var generatedPmcCount = 0;", 1)
p.write_text(s, encoding="utf-8")

# Never generate PMC reinforcement waves, regardless of an old config's flag.
# Use the actual map MaxPlayers (including the human PMC), with the configured
# ABPS maximum as fallback if the map has no usable maximum.
p = base / "Controllers/PmcSpawns.cs"
s = p.read_text(encoding="utf-8-sig")
old = "GetCustomMapData(string location, double escapeTimeLimit)"
assert s.count(old) == 1
s = s.replace(old, "GetCustomMapData(string location, double escapeTimeLimit, int mapMaxPlayers)")
old = "return GetConfigValueForLocation(location, escapeTimeLimit);"
assert s.count(old) == 1
s = s.replace(old, "return GetConfigValueForLocation(location, escapeTimeLimit, mapMaxPlayers);")
old = "GetConfigValueForLocation(string location, double escapeTimeLimit)"
assert s.count(old) == 1
s = s.replace(old, "GetConfigValueForLocation(string location, double escapeTimeLimit, int mapMaxPlayers)")
old = "pmcSpawnInfo.AddRange(GenerateStartingPmcWaves(location));"
assert s.count(old) == 1
s = s.replace(old, "pmcSpawnInfo.AddRange(GenerateStartingPmcWaves(location, mapMaxPlayers));")
start = s.index("        var canGenerateWaves =")
end = s.index("        return pmcSpawnInfo;", start)
s = s[:start] + s[end:]
old = "private List<BossLocationSpawn> GenerateStartingPmcWaves(string location)"
assert s.count(old) == 1
s = s.replace(old, """public static int GetStartingPmcCount(int mapMaxPlayers, int configuredMax)
    {
        return mapMaxPlayers > 0 ? Math.Max(0, mapMaxPlayers - 1) : Math.Max(0, configuredMax);
    }

    private List<BossLocationSpawn> GenerateStartingPmcWaves(string location, int mapMaxPlayers)""")
old = "var generatedPmcCount = randomUtil.GetInt(minPmcCount, maxPmcCount);"
assert s.count(old) == 1
s = s.replace(old, "var generatedPmcCount = GetStartingPmcCount(mapMaxPlayers, maxPmcCount);")
# Keep the deliberately excluded Labyrinth map excluded by default.
s = s.replace("var generatedPmcCount = GetStartingPmcCount(mapMaxPlayers, maxPmcCount);",
              "var generatedPmcCount = location == \"labyrinth\" && maxPmcCount == 0 ? 0 : GetStartingPmcCount(mapMaxPlayers, maxPmcCount);")
# Initial PMC population is not limited by the ordinary active-bot cap.
s = s.replace("var ignoreMaxBotCaps = ModConfig.Config.PmcConfig.StartingPMCs.IgnoreMaxBotCaps;", "var ignoreMaxBotCaps = true;", 1)
p.write_text(s, encoding="utf-8")

p = base / "Controllers/MapSpawns.cs"
s = p.read_text(encoding="utf-8-sig")
pattern = r"(pmcSpawns\.GetCustomMapData\(\s*(?:map|location),\s*_locationData\[actualKey\]\.Base\.EscapeTimeLimit(?:\.GetValueOrDefault\(\))?)(\s*\))"
s, n = re.subn(pattern, r"\1, Convert.ToInt32(_locationData[actualKey].Base.MaxPlayers)\2", s)
assert n == 2, f"Expected two PMC map generation calls, found {n}"
p.write_text(s, encoding="utf-8")

# Normalize stale configurations at startup as well as fresh defaults. The
# generator itself ignores the reinforcement flag, including after a web reload.
p = base / "Globals/ModConfig.cs"
s = p.read_text(encoding="utf-8-sig")
needle = "        if (ConfigHelper.IsJsonOutdated(rawConfig, rawDefaultConfig, Config))"
assert s.count(needle) == 1
s = s.replace(needle, """        // Upgrade the old stock 0-2 cap once; preserve other manually set limits.
        using (var document = JsonDocument.Parse(rawConfig))
        {
            if (document.RootElement.TryGetProperty("lateScavRaid", out var previous) &&
                previous.ValueKind == JsonValueKind.Object &&
                !previous.TryGetProperty("survivorCapFraction", out _) &&
                Config.LateScavRaid.MaxRemainingPmcs == 2 &&
                Config.LateScavRaid.MinRemainingPmcs == 0)
                Config.LateScavRaid.MaxRemainingPmcs = 4;
        }
        var hadPmcWaves = Config.PmcConfig.Waves.Enable;
        Config.PmcConfig.Waves.Enable = false;
        if (ConfigHelper.IsJsonOutdated(rawConfig, rawDefaultConfig, Config) || hadPmcWaves)""")
p.write_text(s, encoding="utf-8")

# Both native client and server consume one raid plan. The old server response
# alone did not control the actual IL2CPP game timer on every local raid.
copyfile("overlays/abps/LateScavClient.cs", root / "BotPlacementSystem/Client/Patches/LateScavClient.cs")
p = base / "Routers/StaticRouters.cs"
s = p.read_text(encoding="utf-8-sig")
s = "using BotPlacementSystemServer.Patches;\n" + s
needle = '            new RouteAction<BossTrackingStats>("/botplacementsystem/save",'
assert s.count(needle) == 1
s = s.replace(needle, """            new RouteAction<LateScavRaidPatch.RaidPlanRequest>("/botplacementsystem/raid/plan",
                async (url, info, sessionId, output, token) =>
                {
                    var plan = LateScavRaidPatch.GetOrCreatePlan(sessionId, info.Minutes, info.Location);
                    _logger.Info($"[ABPS raid v3] Client plan request: {info.Minutes} minutes -> {plan.Minutes}, PMC cap={plan.Pmcs}, enabled={plan.Enabled}");
                    return _jsonUtil.Serialize(plan);
                }),
""" + needle)
needle = "if (!_raidLifecycleService.CacheRebuilt && !string.IsNullOrEmpty(_raidLifecycleService.CurrentMap))"
assert s.count(needle) == 1
s = s.replace(needle, "LateScavRaidPatch.ClearPlan(sessionID.ToString());\n                    " + needle)
p.write_text(s, encoding="utf-8")

replace("BotPlacementSystem/Client/Plugin.cs",
        "MenuLoadPatch.Install();",
        "MenuLoadPatch.Install();\n        LateScavClient.Install();")
replace("BotPlacementSystem/Client/Patches/BossSpawnScenarioSpawnProgressPatch.cs",
        "private static void PatchPrefix(Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppReferenceArray<BossLocationSpawn> bossWaves)\n    {",
        "private static void PatchPrefix(ref Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppReferenceArray<BossLocationSpawn> bossWaves)\n    {\n        LateScavClient.LimitWaves(ref bossWaves);")
# The existing ABPS PMC spawning prefix is a second hard guard. Put it after
# finding a valid point and checking cancellation, immediately before spawn.
p = root / "BotPlacementSystem/Client/Patches/PmcSpawnHookPatch.cs"
s = p.read_text(encoding="utf-8-sig")
needle = "PmcGroupSpawner.StartSpawnPmcGroup("
assert s.count(needle) == 1
s = s.replace(needle, """if (!LateScavClient.AllowPmcSpawn(1 + wave.EscortCount))
                    {
                        __result = true;
                        return false;
                    }

                    """ + needle)
p.write_text(s, encoding="utf-8")
