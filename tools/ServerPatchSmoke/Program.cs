using System.Reflection;
using System.Runtime.CompilerServices;
using HarmonyLib;
using SPTarkov.Reflection.Patching;

// Register actual APBS patches against the restored SPT server assemblies.
// Do not invoke gameplay methods: these need an initialized server and database.
// Optional CommonLib integration cannot be tested without CommonLib installed.
var assembly = typeof(ProgressiveBotSystem.Patches.GenerateBotLevel).Assembly;
var failures = new List<string>();
var count = 0;
foreach (var type in assembly.GetTypes().Where(t => !t.IsAbstract && typeof(AbstractPatch).IsAssignableFrom(t)).OrderBy(t => t.FullName))
{
    if (type.Name == "CommonLibItemRegistrationPatch")
    {
        Console.WriteLine("SKIP optional CommonLib integration");
        continue;
    }
    try
    {
        // Target resolution for these patches uses static AccessTools lookups.
        var instance = RuntimeHelpers.GetUninitializedObject(type);
        var resolver = type.GetMethod("GetTargetMethod", BindingFlags.Instance | BindingFlags.NonPublic)
            ?? throw new InvalidOperationException("No target resolver");
        var target = (MethodBase?)resolver.Invoke(instance, null) ?? throw new InvalidOperationException("Target method missing");
        var harmony = new Harmony("port.smoke." + type.Name);
        var methods = type.GetMethods(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
        foreach (var method in methods)
        {
            var attrs = method.GetCustomAttributesData().Select(a => a.AttributeType.Name).ToHashSet();
            var patch = new HarmonyMethod(method);
            if (attrs.Contains("PatchPrefixAttribute")) harmony.Patch(target, prefix: patch);
            if (attrs.Contains("PatchPostfixAttribute")) harmony.Patch(target, postfix: patch);
            if (attrs.Contains("PatchFinalizerAttribute")) harmony.Patch(target, finalizer: patch);
            if (attrs.Contains("PatchTranspilerAttribute")) harmony.Patch(target, transpiler: patch);
            if (attrs.Contains("PatchIlManipulatorAttribute")) harmony.Patch(target, ilmanipulator: patch);
        }
        count++;
        Console.WriteLine($"PASS {type.Name} -> {target.DeclaringType?.FullName}.{target.Name}");
    }
    catch (Exception e)
    {
        failures.Add(type.Name);
        Console.Error.WriteLine($"FAIL {type.Name}: {e}");
    }
}
Console.WriteLine($"APBS Harmony smoke: {count} passed, {failures.Count} failed.");

try
{
    var apbsLevelPatch = assembly.GetType("ProgressiveBotSystem.Patches.GenerateBotLevel")
        ?? throw new Exception("APBS GenerateBotLevel patch type missing");
    var prefix = apbsLevelPatch.GetMethod("Prefix", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)
        ?? throw new Exception("APBS GenerateBotLevel.Prefix missing");
    if (prefix.GetParameters().Length != 3)
        throw new Exception($"Expected SPT 5.0 APBS Prefix with 3 parameters, found {prefix.GetParameters().Length}.");

    // The smoke harness registers patch methods without constructing the DI graph.
    // Supply an uninitialized TierHelper so the adapter can validate its reflected method contract.
    var tierField = AccessTools.Field(apbsLevelPatch, "_tierHelper")
        ?? throw new Exception("APBS _tierHelper field missing");
    var previousTierHelper = tierField.GetValue(null);
    tierField.SetValue(null, RuntimeHelpers.GetUninitializedObject(tierField.FieldType));
    try
    {
        var bridgeType = typeof(PBT.Server.PopulationStore).Assembly.GetType("PBT.Server.ApbsIntegration")
            ?? throw new Exception("PBT APBS integration adapter missing");
        var install = bridgeType.GetMethod("Install", BindingFlags.Static | BindingFlags.NonPublic)
            ?? throw new Exception("PBT APBS integration installer missing");
        install.Invoke(null, [new Harmony("port.smoke.pbt.apbs"), assembly]);
    }
    finally
    {
        tierField.SetValue(null, previousTierHelper);
    }

    Console.WriteLine("PASS PBT APBS career bridge contract: SPT 5.0 three-parameter Prefix");
}
catch (TargetInvocationException e)
{
    failures.Add("PBT APBS career bridge contract");
    Console.Error.WriteLine(e.InnerException ?? e);
}
catch (Exception e)
{
    failures.Add("PBT APBS career bridge contract");
    Console.Error.WriteLine(e);
}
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

return failures.Count == 0 && count > 0 ? 0 : 1;
