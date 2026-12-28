"""Restore only the previously working PBT and Bot Callsigns migrations."""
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


# The SPT IL2CPP analyzer flagged the managed generic type test.
replace("HarmonyProfiles/src/PBT.Client/UI/Connection.cs",
        "if (game.Status != GameStatus.Started || game is not BaseLocalGame<EftGamePlayerOwner> local)",
        "if (game.Status != GameStatus.Started || game.TryCast<BaseLocalGame<EftGamePlayerOwner>>() is not { } local)")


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
matching_file.write_text(matching_source, encoding="utf-8")
print("Migrated PBT matching hooks to the SPT 5 IL2CPP Task contract.")


# SPT 5.0 IL2CPP contract fixes verified against the pinned GameLibs metadata.
# EFT's Assembly-CSharp references Newtonsoft.Json 13.0.0.0. Do not compile
# either client against NuGet Newtonsoft.Json 13.0.3.0: that creates a second
# JsonConverter contract and causes TypeLoadException while APBS loads EFT converters.
for client_project in (
    root / "HarmonyProfiles/src/PBT.Client/PBT.Client.csproj",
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


# SAIN compatibility: PBT is a profile/persistence mod, not an AI controller.
# SPT 5 IL2CPP hostility patches can share native bodies and affect unrelated
# calls. Even a nominally pass-through prefix is unsafe here. Do not register
# BTR hostility, cheater brain / SAIN exclusions, or connection freeze hooks.
# Keep the server-side profile generation, death UI and passive observations.
pbt_plugin = root / "HarmonyProfiles/src/PBT.Client/Plugin.cs"
s = pbt_plugin.read_text(encoding="utf-8-sig")
for old, new in [
    ("BtrGuard.Install(harmony);",
     'log?.LogInfo("[PBT SAIN compat] BTR hostility hooks disabled.");'),
    ("CheaterRoster.Install(harmony, Config);",
     'log?.LogInfo("[PBT SAIN compat] Cheater AI and SAIN exclusion hooks disabled.");'),
    ("RegisterCheaterBrain();",
     'log?.LogInfo("[PBT SAIN compat] Custom cheater brain not registered.");'),
    ("CheaterRoster.BrainInstalled = true;",
     "CheaterRoster.BrainInstalled = false;"),
    ("CheaterRoster.RaidStarted(raidId);",
     '// SAIN owns AI; do not activate the cheater roster.'),
    ("CheaterRoster.Tick();",
     '// SAIN owns AI; no per-frame cheater movement/targeting.'),
    ("Connection.Install(harmony);",
     'log?.LogInfo("[PBT SAIN compat] Connection combat/freeze hooks disabled.");'),
    ("Connection.Tick();",
     '// No simulated combat freeze.'),
    ("Connection.Allowed = !headless;",
     "Connection.Allowed = false;"),
]:
    assert s.count(old) == 1, f"Unexpected PBT AI hook call: {old}"
    s = s.replace(old, new, 1)
pbt_plugin.write_text(s, encoding="utf-8")

# Fail closed on the two known risky install paths even if another code path
# invokes these optional modules in a later revision.
for relative, signature in [
    ("Cheaters/BtrGuard.cs", "internal static void Install(PBT.Client.PatchRouter harmony)"),
]:
    p = pbt_client_root / relative
    text = p.read_text(encoding="utf-8-sig")
    start = text.index(signature)
    begin = text.index("{", start)
    # This pinned method contains no nested blocks.
    end = text.index("\n    }", begin)
    text = text[:begin+1] + "\n        // SAIN compatibility: never register global hostility prefixes.\n" + text[end:]
    p.write_text(text, encoding="utf-8")
print("PBT SAIN compatibility: no hostility, cheater brain, SAIN exclusions or connection freeze hooks installed.")


# SPT 5 death screen: use the actual native profile button, not the old
# report dropdown's managed FieldInfo/IDictionary contract.
death_ui = pbt_client_root / "UI/DeathProfileUi.cs"
s = death_ui.read_text(encoding="utf-8-sig")
start = s.index("    internal static void Install(")
# Preserve the legacy implementation and its formatting helpers for the stats UI.
# Only the new Install is called; the legacy dropdown hooks are never registered.
s = s[:start] + s[start:].replace("    internal static void Install(", "    private static void LegacyInstall(", 1)
end = start
s = s[:start] + """    internal static void Install(PBT.Client.PatchRouter harmony)
    {
        foreach (var method in AccessTools.GetDeclaredMethods(typeof(SessionResultExitStatus))
            .Where(m => m.Name == "Show" || m.Name == "ShowAggressor" || m.Name == "ApplyGameOverSaveStatus"))
        {
            try
            {
                harmony.Patch(method, postfix: new HarmonyMethod(typeof(DeathProfileUi), nameof(ShowNativeProfile)) { priority = Priority.Last });
                Plugin.Trace("[PBT UI] Native killer button hook: " + method.Name);
            }
            catch (Exception ex) { Plugin.Report("[PBT UI] Death hook unavailable: " + method.Name + ": " + ex.Message); }
        }
        // Optional stats rendering must never prevent the native profile button.
        try
        {
            var lifetime = AccessTools.Method(typeof(OverallStatsPanel), "SetOverallLifetime", Type.EmptyTypes);
            if (lifetime != null)
                harmony.Patch(lifetime, postfix: new HarmonyMethod(typeof(DeathProfileUi), nameof(LifetimeShown)));
        }
        catch (Exception ex) { Plugin.Report("[PBT UI] Lifetime display unavailable: " + ex.Message); }
    }

    private static int revision;
    private static bool opening;
    private static UnityEngine.UI.Image? sizedIcon;
    private static UnityEngine.Vector3 originalIconScale;

    private static void ResizeProfileIcon(EFT.Hideout.ComplementaryButton button)
    {
        var icon = button._icon;
        if (icon == null) return;
        if (sizedIcon != icon)
        {
            sizedIcon = icon;
            originalIconScale = icon.rectTransform.localScale;
        }
        icon.rectTransform.localScale = originalIconScale * 0.8f;
    }

    private static string ReadValue(object? value, string name)
    {
        if (value == null) return "";
        try
        {
            var type = value.GetType();
            return (AccessTools.Property(type, name)?.GetValue(value)
                ?? AccessTools.Field(type, name)?.GetValue(value))?.ToString() ?? "";
        }
        catch { return ""; }
    }

    private static void ShowNativeProfile(SessionResultExitStatus __instance)
    {
        try
        {
            if (__instance._exitStatus != ExitStatus.Killed) return;
            var button = __instance._showProfileButton;
            if (button == null) return;
            object? aggressor = __instance._gameOverAggressor;
            if (aggressor == null || string.IsNullOrEmpty(ReadValue(aggressor, "Name")))
                aggressor = __instance._activeProfile?.EftStats?.Aggressor;
            var side = ReadValue(aggressor, "Side");
            var account = ReadValue(aggressor, "AccountId");
            var runtime = ReadValue(aggressor, "ProfileId");
            var nickname = ReadValue(aggressor, "Name");
            if (!side.Equals("Bear", StringComparison.OrdinalIgnoreCase) &&
                !side.Equals("Usec", StringComparison.OrdinalIgnoreCase))
            {
                // Capture is from this raid only. Do not expose a profile for a known scav.
                if (!string.IsNullOrEmpty(side) || string.IsNullOrEmpty(Plugin.KillerAccount)) return;
            }
            if (string.IsNullOrEmpty(account) && (string.IsNullOrEmpty(runtime) || runtime == Plugin.KillerProfileId))
                account = Plugin.KillerAccount;
            if (string.IsNullOrEmpty(runtime)) runtime = Plugin.KillerProfileId;
            if (string.IsNullOrEmpty(account) && string.IsNullOrEmpty(runtime) && string.IsNullOrEmpty(nickname))
                return;
            int current = ++revision;
            opening = false;
            button.gameObject.SetActive(true);
            button.Show(
                (Il2CppSystem.Action<bool>)(new Action<bool>(_ => OpenNativeProfile(button, current, account, runtime, nickname, side))),
                (Il2CppSystem.Action<UnityEngine.EventSystems.PointerEventData>)(new Action<UnityEngine.EventSystems.PointerEventData>(_ => { })),
                (Il2CppSystem.Action)(new Action(() => { })),
                true, 0);
            button.SetUnlockStatus(true);
            ResizeProfileIcon(button);
            button.gameObject.SetActive(true);
            Plugin.Trace("[PBT UI] Native killer profile button enabled: " + nickname);
        }
        catch (Exception ex) { Plugin.Report("[PBT UI] Native killer button failed: " + ex); }
    }

    private static async void OpenNativeProfile(EFT.Hideout.ComplementaryButton button, int current, string account, string runtime, string nickname, string side)
    {
        if (opening || current != revision) return;
        opening = true;
        try
        {
            await Plugin.WaitForKillerUpload();
            var payload = System.Text.Json.JsonSerializer.Serialize(new
            {
                AccountId = account, RuntimeProfileId = runtime, Nickname = nickname, Side = side
            });
            var response = await SPTushonka.Common.Http.RequestHandler.PostJsonAsync("/pbt/killer/resolve", payload);
            using var json = System.Text.Json.JsonDocument.Parse(response);
            string? target = null;
            if (json.RootElement.TryGetProperty("AccountId", out var aid) &&
                aid.ValueKind != System.Text.Json.JsonValueKind.Null)
                target = aid.ToString();
            if (string.IsNullOrWhiteSpace(target) && long.TryParse(account, out var fallback) && fallback > 0)
                target = account;
            if (button == null || current != revision || !button.gameObject.activeInHierarchy) return;
            if (string.IsNullOrWhiteSpace(target))
            {
                Plugin.Report("[PBT UI] Killer account could not be resolved.");
                return;
            }
            await EFT.UI.ItemUiContext.Instance.ShowPlayerProfileScreen(target, EItemViewType.OtherPlayerProfileSimple);
        }
        catch (Exception ex) { Plugin.Report("[PBT UI] Native killer profile open failed: " + ex); }
        finally { if (current == revision) opening = false; }
    }

""" + s[end:]
# Preserve the old report dropdown class for source compatibility, but never
# instantiate it or call its failing reflection contract.
if "using EFT.InventoryLogic;" not in s:
    s = "using EFT.InventoryLogic;\n" + s
death_ui.write_text(s, encoding="utf-8")

# Match status is display-only. Retain the current simulated stage while the
# server is matching, even when the offline loader emits an early loot status.
matching_file = pbt_client_root / "UI/Matching.cs"
s = matching_file.read_text(encoding="utf-8-sig")
start = s.index("    private static void Rename(")
end = s.index("    private static int BeginSimulation()", start)
s = s[:start] + """    private static string? visibleStage;
    private static TarkovApplication? visibleApp;
    private static long nextUiRefresh;
    private static TMPro.TMP_Text? actualLoadingLabel;
    private static string originalLoadingText = "";
    private static string lastPaintedText = "";
    private static bool russianLoadingLabel;

    private static bool IsLootStatus(string value)
    {
        var text = value.ToLowerInvariant();
        return (text.Contains("генерац") && text.Contains("лут"))
            || (text.Contains("generat") && text.Contains("loot"));
    }

    private static string DisplayStage(string stage)
    {
        if (!russianLoadingLabel) return stage;
        return stage switch
        {
            "Matching..." => "ПОИСК МАТЧА...",
            "Looking for server..." => "ПОИСК СЕРВЕРА...",
            "Preparing the game..." => "ПОДГОТОВКА ИГРЫ...",
            "Awaiting server response..." => "ОЖИДАНИЕ ОТВЕТА СЕРВЕРА...",
            _ => stage
        };
    }

    // SPT 5 can leave the offline loading screen active while PBT waits.
    // The string Matchmaker API does not necessarily own that screen.
    // Select only the visible loot-status label, never a global text hook.
    private static void PaintLoadingLabel(string stage)
    {
        if (actualLoadingLabel == null || !actualLoadingLabel.gameObject.activeInHierarchy)
        {
            actualLoadingLabel = null;
            foreach (var label in UnityEngine.Resources.FindObjectsOfTypeAll<TMPro.TMP_Text>())
            {
                if (label == null || !label.isActiveAndEnabled || !label.gameObject.activeInHierarchy)
                    continue;
                if (!IsLootStatus(label.text ?? "")) continue;
                actualLoadingLabel = label;
                originalLoadingText = label.text;
                russianLoadingLabel = originalLoadingText.Any(c => c >= 'А' && c <= 'я');
                Plugin.Trace("[PBT UI] Direct loading label found: " + label.gameObject.name + " / " + originalLoadingText);
                break;
            }
        }
        if (actualLoadingLabel == null) return;
        var current = actualLoadingLabel.text ?? "";
        if (current != lastPaintedText) originalLoadingText = current;
        lastPaintedText = DisplayStage(stage);
        if (current != lastPaintedText) actualLoadingLabel.text = lastPaintedText;
    }

    private static void ReleaseLoadingLabel()
    {
        if (actualLoadingLabel != null && actualLoadingLabel.text == lastPaintedText)
            actualLoadingLabel.text = originalLoadingText;
        actualLoadingLabel = null;
        originalLoadingText = lastPaintedText = "";
    }

    private static bool releaseLoadingLabel;

    private static void Rename(ref string __0)
    {
        if (simulating && !ours && !string.IsNullOrEmpty(visibleStage))
            __0 = visibleStage;
        else if (onlineWording && __0 == "Local game starting...")
            __0 = "Connecting to server";
    }

    // Main-thread refresh: asynchronous queue continuations may not own Unity UI.
    internal static void TickStatus()
    {
        if (releaseLoadingLabel || !simulating)
        {
            releaseLoadingLabel = false;
            ReleaseLoadingLabel();
        }
        if (!simulating || visibleApp == null || string.IsNullOrEmpty(visibleStage)) return;
        long now = Environment.TickCount64;
        if (now < nextUiRefresh) return;
        nextUiRefresh = now + 250;
        ours = true;
        try
        {
            Status(visibleApp, visibleStage);
            PaintLoadingLabel(visibleStage);
        }
        finally { ours = false; }
    }

""" + s[end:]
s = s.replace("        handedOver = false;\n        staleNoticed = false;", "        handedOver = false;\n        visibleStage = null;\n        visibleApp = null;\n        releaseLoadingLabel = true;\n        nextUiRefresh = 0;\n        staleNoticed = false;", 1)
s = s.replace("        if (id == run)\n            simulating = false;", "        if (id == run)\n        {\n            simulating = false;\n            visibleStage = null;\n            visibleApp = null;\n            releaseLoadingLabel = true;\n        }", 1)
s = s.replace("        if (handedOver)\n            return;\n        ours = true;", "        if (handedOver)\n            return;\n        visibleApp = app;\n        visibleStage = text;\n        nextUiRefresh = 0;\n        ours = true;", 1)
# Use the string overload only; avoid ambiguous reflection or enum overloads.
start = s.index("    private static void InstallStatus(")
end = s.index("    private static string? visibleStage;", start)
s = s[:start] + """    private static void InstallStatus(PBT.Client.PatchRouter harmony)
    {
        var methods = AccessTools.GetDeclaredMethods(typeof(EFT.UI.Matchmaker.MatchmakerPlayersController))
            .Where(m => m.Name == "UpdateMatchingStatus" && m.GetParameters().Length > 0
                && m.GetParameters()[0].ParameterType == typeof(string));
        foreach (var method in methods)
        {
            try { harmony.Patch(method, prefix: new HarmonyMethod(typeof(Matching), nameof(Rename))); }
            catch (Exception ex) { Plugin.Report("[PBT UI] Matching text hook unavailable: " + ex.Message); }
        }
    }

""" + s[end:]
# Show matching immediately while the server's first response is pending.
needle = "        int id = BeginSimulation();\n        try\n        {\n            var response = JObject.Parse("
assert s.count(needle) == 1, "Queue matching entry changed"
s = s.replace(needle, "        int id = BeginSimulation();\n        Simulated(app, id, \"Matching...\");\n        try\n        {\n            var response = JObject.Parse(", 1)
matching_file.write_text(s, encoding="utf-8")
pbt_plugin = pbt_client_root / "Plugin.cs"
s = pbt_plugin.read_text(encoding="utf-8-sig")
needle = "            MapIndicators.Tick();"
assert s.count(needle) == 1
s = s.replace(needle, "            Matching.TickStatus();\n" + needle)
pbt_plugin.write_text(s, encoding="utf-8")
print("PBT UI: native killer profile button and simulated matching status refresh; combat hooks stay disabled.")
