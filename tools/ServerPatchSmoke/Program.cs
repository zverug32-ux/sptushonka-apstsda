using System.Reflection;
using System.Runtime.CompilerServices;
using HarmonyLib;
using BotPlacementSystemServer.Models;
using BotPlacementSystemServer.Controllers;
using BotPlacementSystemServer.Patches;
using SPTarkov.Server.Core.Services.InRaid;

var failures = new List<string>();
try
{
    var pmc = (SPTarkov.Server.Core.Models.Spt.Config.PmcConfig)RuntimeHelpers.GetUninitializedObject(typeof(SPTarkov.Server.Core.Models.Spt.Config.PmcConfig));
    pmc.HostilitySettings = new() { ["pmcUSEC"] = new() };
    var bots = (SPTarkov.Server.Core.Models.Spt.Tables.BotTable)RuntimeHelpers.GetUninitializedObject(typeof(SPTarkov.Server.Core.Models.Spt.Tables.BotTable));
    typeof(SPTarkov.Server.Core.Models.Spt.Tables.BotTable).GetProperty("Types")!.SetValue(bots, new Dictionary<string, SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?>());
    var adjust = new BotPlacementSystemServer.Controllers.VanillaAdjustments(null!, null!, pmc, null!, bots);
    var map = (SPTarkov.Server.Core.Models.Eft.Common.LocationBase)RuntimeHelpers.GetUninitializedObject(typeof(SPTarkov.Server.Core.Models.Eft.Common.LocationBase));
    adjust.FixPmcHostility(map);
    var modifier = (SPTarkov.Server.Core.Models.Eft.Common.BotLocationModifier)RuntimeHelpers.GetUninitializedObject(typeof(SPTarkov.Server.Core.Models.Eft.Common.BotLocationModifier));
    map.BotLocationModifier = modifier;
    adjust.FixPmcHostility(map);
    if (modifier.AdditionalHostilitySettings is not null || pmc.HostilitySettings["pmcUSEC"].SavageEnemyChance != 100) throw new Exception("Unexpected null-hostility behavior");
    modifier.AdditionalHostilitySettings = [];
    adjust.FixPmcHostility(map);
    Console.WriteLine("PASS ABPS hostility initialization: absent modifier, null and empty map hostility, null global chanced enemies");
}
catch (Exception e)
{
    failures.Add("ABPS hostility initialization");
    Console.Error.WriteLine(e);
}

try
{
    if (PmcSpawns.GetStartingPmcCount(14, 8) != 13 ||
        PmcSpawns.GetStartingPmcCount(6, 9) != 5 ||
        PmcSpawns.GetStartingPmcCount(1, 8) != 0 ||
        PmcSpawns.GetStartingPmcCount(0, 8) != 8)
        throw new Exception("PMC starting population must fill map capacity minus the player");
    var config = new LateScavRaidConfig();
    if (!LateScavRaidPatch.IsScav("Savage") || !LateScavRaidPatch.IsScav("scav") ||
        LateScavRaidPatch.IsScav("pmc") || LateScavRaidPatch.IsScav("usec") ||
        LateScavRaidPatch.IsScav("bear") || LateScavRaidPatch.IsScav(null))
        throw new Exception("Raid side detection incorrect");
    var random = new Random(123);
    var seen = new HashSet<int>();
    var times = new HashSet<int>();
    foreach (var full in new[] { 10d, 15d, 40d, 50d })
    {
        for (int i = 0; i < 1000; i++)
        {
            var minutes = LateScavRaidPatch.RemainingMinutes(full, config, random.NextDouble());
            if (minutes < Math.Max(1, Math.Round(full * .18)) || minutes > Math.Round(full * .40))
                throw new Exception("Scav duration outside expected interval");
            times.Add(minutes);
            var count = LateScavRaidPatch.RemainingPmcCount(config, 14, minutes / full, random);
            if (count < 0 || count > 4) throw new Exception("PMC count exceeds cap");
            seen.Add(count);
        }
    }
    if (!seen.SetEquals(new[] { 0, 1, 2, 3, 4 }) || times.Count < 2)
        throw new Exception("Scav raid randomization not observed");
    if (LateScavRaidPatch.SurvivorCap(config, 6) != 2 ||
        LateScavRaidPatch.SurvivorCap(config, 10) != 3 ||
        LateScavRaidPatch.SurvivorCap(config, 14) != 4 ||
        LateScavRaidPatch.SurvivorCap(config, 0) != 0)
        throw new Exception("Adaptive survivor cap incorrect");
    double Average(int capacity, double fraction)
    {
        var rng = new Random(9876);
        return Enumerable.Range(0, 20000)
            .Average(_ => LateScavRaidPatch.RemainingPmcCount(config, capacity, fraction, rng));
    }
    var smallLate = Average(6, .18);
    var largeLate = Average(14, .18);
    var smallEarly = Average(6, .40);
    var largeEarly = Average(14, .40);
    if (!(smallLate < largeLate && smallLate < smallEarly &&
          largeLate < largeEarly && smallEarly < largeEarly))
        throw new Exception("Survivor count does not increase with capacity and remaining time");
    if (LateScavRaidPatch.RemainingPmcCount(config, 0, .4, random) != 0 ||
        LateScavRaidPatch.RemainingPmcCount(config with { MaxRemainingPmcs = 0 }, 14, .4, random) != 0)
        throw new Exception("Zero capacity / disabled survivors must stay zero");
    Console.WriteLine($"PASS adaptive population: small late={smallLate:F2}, large late={largeLate:F2}, small early={smallEarly:F2}, large early={largeEarly:F2}");
    var target = AccessTools.Method(typeof(LocationLifecycleService), "StartLocalRaidAsync")
        ?? throw new Exception("SPT 5 raid lifecycle method missing");
    var postfix = AccessTools.Method(typeof(LateScavRaidPatch), "Postfix")
        ?? throw new Exception("Late scav postfix missing");
    new Harmony("abps.smoke.latescav").Patch(target, postfix: new HarmonyMethod(postfix));
    Console.WriteLine("PASS starting PMC capacity, late scav side detection, random timer bounds, PMC cap and Harmony registration");
}
catch (Exception e)
{
    failures.Add("Late scav raid");
    Console.Error.WriteLine(e);
}
try
{
    var metadataType = typeof(PBT.Server.PopulationStore).Assembly.GetType("PBT.Server.ModMetadata")
        ?? throw new Exception("PBT mod metadata type missing");
    var metadata = Activator.CreateInstance(metadataType)
        ?? throw new Exception("PBT mod metadata could not be constructed");
    var dependencies = metadataType.GetProperty("ModDependencies")?.GetValue(metadata) as System.Collections.IDictionary
        ?? throw new Exception("PBT mod dependency metadata missing");
    var apbsRange = dependencies["com.acidphantasm.progressivebotsystem"]?.ToString();
    if (apbsRange is null || !apbsRange.Contains("<3.1.0", StringComparison.Ordinal))
        throw new Exception($"PBT loader dependency does not admit APBS 3.0.x: {apbsRange}");
    Console.WriteLine("PASS PBT APBS loader dependency metadata: APBS 3.0.x accepted");
}
catch (Exception e)
{
    failures.Add("PBT APBS loader dependency metadata");
    Console.Error.WriteLine(e);
}

try
{
    var resolver = typeof(PBT.Server.PopulationStore).GetMethod("ResolveNamePool", BindingFlags.Static | BindingFlags.NonPublic)
        ?? throw new Exception("PBT name pool resolver missing");
    var pbtBotTable = new SPTarkov.Server.Core.Models.Spt.Tables.BotTable
    {
        Types = new Dictionary<string, SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?>
        {
            ["pmcusec"] = new() { FirstNames = ["USEC_TEST_NAME"] },
            ["pmcbear"] = new() { FirstNames = ["BEAR_TEST_NAME"] }
        },
        Base = null!,
        Core = null!
    };
    var usec = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [pbtBotTable, "Usec"]);
    var bear = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [pbtBotTable, "Bear"]);
    if (usec?.FirstNames.Single() != "USEC_TEST_NAME" || bear?.FirstNames.Single() != "BEAR_TEST_NAME")
        throw new Exception("PBT resolved the wrong SPT 5 PMC name pools.");

    var legacyTable = new SPTarkov.Server.Core.Models.Spt.Tables.BotTable
    {
        Types = new Dictionary<string, SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?>
        {
            ["usec"] = new() { FirstNames = ["LEGACY_USEC"] },
            ["bear"] = new() { FirstNames = ["LEGACY_BEAR"] }
        },
        Base = null!,
        Core = null!
    };
    var legacyUsec = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [legacyTable, "Usec"]);
    var legacyBear = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [legacyTable, "Bear"]);
    if (legacyUsec?.FirstNames.Single() != "LEGACY_USEC" || legacyBear?.FirstNames.Single() != "LEGACY_BEAR")
        throw new Exception("PBT legacy name pool fallback failed.");
    Console.WriteLine("PASS PBT name pool resolution: SPT 5.0 pmcusec/pmcbear and legacy usec/bear");
}
catch (Exception e)
{
    failures.Add("PBT name pool resolution");
    Console.Error.WriteLine(e);
}

try
{
    var resolver = typeof(PBT.Server.PopulationStore).GetMethod("ResolvePmcTemplate", BindingFlags.Static | BindingFlags.NonPublic)
        ?? throw new Exception("PBT PMC gear template resolver missing");
    var currentTypes = new Dictionary<string, SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?>
    {
        ["pmcusec"] = new() { FirstNames = ["USEC_GEAR_TEMPLATE"] },
        ["pmcbear"] = new() { FirstNames = ["BEAR_GEAR_TEMPLATE"] }
    };
    var usec = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [currentTypes, "Usec"]);
    var bear = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [currentTypes, "Bear"]);
    if (usec?.FirstNames.Single() != "USEC_GEAR_TEMPLATE" || bear?.FirstNames.Single() != "BEAR_GEAR_TEMPLATE")
        throw new Exception("PBT did not resolve SPT 5 PMC gear templates.");

    var legacyTypes = new Dictionary<string, SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?>
    {
        ["usec"] = new() { FirstNames = ["LEGACY_USEC_GEAR"] },
        ["bear"] = new() { FirstNames = ["LEGACY_BEAR_GEAR"] }
    };
    var legacyUsec = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [legacyTypes, "Usec"]);
    var legacyBear = (SPTarkov.Server.Core.Models.Eft.Common.Tables.BotType?)resolver.Invoke(null, [legacyTypes, "Bear"]);
    if (legacyUsec?.FirstNames.Single() != "LEGACY_USEC_GEAR" || legacyBear?.FirstNames.Single() != "LEGACY_BEAR_GEAR")
        throw new Exception("PBT legacy PMC gear template fallback failed.");
    Console.WriteLine("PASS PBT PMC gear template resolution: SPT 5 pmcusec/pmcbear and legacy fallback");
}
catch (Exception e)
{
    failures.Add("PBT PMC gear template resolution");
    Console.Error.WriteLine(e);
}
return failures.Count == 0 ? 0 : 1;
