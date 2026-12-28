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
            var count = LateScavRaidPatch.RemainingPmcCount(config, random);
            if (count < 0 || count > 2) throw new Exception("PMC count exceeds cap");
            seen.Add(count);
        }
    }
    if (!seen.SetEquals(new[] { 0, 1, 2 }) || times.Count < 2)
        throw new Exception("Scav raid randomization not observed");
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
return failures.Count == 0 ? 0 : 1;
