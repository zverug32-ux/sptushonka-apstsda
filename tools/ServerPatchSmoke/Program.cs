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
    var inventoryPatch = assembly.GetType("ProgressiveBotSystem.Patches.GenerateInventoryPatch")
        ?? throw new Exception("APBS inventory patch type missing");
    var levelPatch = assembly.GetType("ProgressiveBotSystem.Patches.GenerateBotLevel")
        ?? throw new Exception("APBS level patch type missing");

    Type StaticServiceType(Type owner, string name)
    {
        var field = owner.GetField(name, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)
            ?? throw new Exception($"APBS service field {owner.Name}.{name} missing");
        if (!field.IsStatic) throw new Exception($"APBS service field {name} is not static");
        return field.FieldType;
    }

    var generatorType = StaticServiceType(inventoryPatch, "_customBotInventoryGenerator");
    var equipmentHelperType = StaticServiceType(inventoryPatch, "_botEquipmentHelper");
    var lootGeneratorType = StaticServiceType(inventoryPatch, "_customBotLootGenerator");
    var tierHelperType = StaticServiceType(levelPatch, "_tierHelper");

    var chancesType = assembly.GetType("ProgressiveBotSystem.Models.ApbsChances")
        ?? throw new Exception("APBS ApbsChances model missing");
    var generationType = assembly.GetType("ProgressiveBotSystem.Models.ApbsGeneration")
        ?? throw new Exception("APBS ApbsGeneration model missing");
    var questType = assembly.GetType("ProgressiveBotSystem.Models.QuestData")
        ?? throw new Exception("APBS QuestData model missing");

    MethodInfo Method(Type owner, string name, int parameterCount) =>
        owner.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)
            .SingleOrDefault(m => m.Name == name && m.GetParameters().Length == parameterCount)
        ?? throw new Exception($"APBS method {owner.Name}.{name}/{parameterCount} missing");

    string[] Parameters(MethodInfo method) => method.GetParameters().Select(p => p.ParameterType.Name).ToArray();
    void Expect(MethodInfo method, params string[] expected)
    {
        if (!Parameters(method).SequenceEqual(expected))
            throw new Exception($"APBS {method.DeclaringType?.Name}.{method.Name} contract changed: {string.Join(", ", Parameters(method))}");
    }

    var equipment = Method(generatorType, "GenerateAndAddEquipmentToBot", 8);
    Expect(equipment, "MongoId", "MongoId", "BotTypeInventory", "ApbsChances", "BotBaseInventory", "BotGenerationDetails", "Int32", "QuestData");
    var weapons = Method(generatorType, "GenerateAndAddWeaponsToBot", 9);
    Expect(weapons, "MongoId", "BotTypeInventory", "ApbsChances", "MongoId", "BotBaseInventory", "BotGenerationDetails", "ApbsGeneration", "Int32", "QuestData");
    var loot = Method(lootGeneratorType, "GenerateLoot", 7);
    Expect(loot, "MongoId", "MongoId", "BotType", "BotGenerationDetails", "BotBaseInventory", "Int32", "Int32");

    var chances = equipmentHelperType.GetMethod(
        "GetChancesByBotRole",
        BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic,
        null,
        new[] { typeof(string), typeof(int) },
        null
    ) ?? throw new Exception("APBS GetChancesByBotRole(string, int) missing");
    if (chances.ReturnType != chancesType) throw new Exception("APBS chance helper return type changed");
    var tier = tierHelperType.GetMethod(
        "GetTierByLevel",
        BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic,
        null,
        new[] { typeof(int) },
        null
    ) ?? throw new Exception("APBS GetTierByLevel(int) missing");
    if (tier.ReturnType != typeof(int)) throw new Exception("APBS tier helper return type changed");
    if (equipment.GetParameters()[7].ParameterType != questType || weapons.GetParameters()[8].ParameterType != questType)
        throw new Exception("APBS QuestData parameter type changed");
    if (chancesType.GetProperty("Generation")?.PropertyType != generationType)
        throw new Exception("APBS ApbsChances.Generation type changed");
    var contextType = typeof(PBT.Server.PopulationStore).Assembly.GetType("PBT.Server.ApbsGenerationContext")
        ?? throw new Exception("PBT APBS generation context adapter missing");
    var installContext = contextType.GetMethod("Install", BindingFlags.Static | BindingFlags.NonPublic)
        ?? throw new Exception("PBT APBS generation context installer missing");
    installContext.Invoke(null, [assembly, new Harmony("port.smoke.pbt.apbs.context")]);

    Console.WriteLine("PASS PBT APBS gear bridge contract: inventory, weapons, loot, chances, tier and raid-context services");
}
catch (Exception e)
{
    failures.Add("PBT APBS gear bridge contract");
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

try
{
    var patchType = typeof(BotPlacementSystemServer.Patches.ScavRaidTimingPatch);
    var instance = RuntimeHelpers.GetUninitializedObject(patchType);
    var resolver = patchType.GetMethod(
        "GetTargetMethod",
        BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.DeclaredOnly
    ) ?? throw new Exception("ABPS ScavRaidTimingPatch target resolver missing");
    var target = (MethodBase?)resolver.Invoke(instance, null)
        ?? throw new Exception("ABPS ScavRaidTimingPatch target method missing");
    if (
        target.DeclaringType?.FullName != "SPTarkov.Server.Core.Services.InRaid.LocationLifecycleService"
        || target.Name != "StartLocalRaidAsync"
    )
        throw new Exception($"Unexpected ABPS Scav timing target: {target.DeclaringType?.FullName}.{target.Name}");

    var postfix = patchType.GetMethod(
        "Postfix",
        BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly
    ) ?? throw new Exception("ABPS ScavRaidTimingPatch.Postfix missing");
    var parameters = postfix.GetParameters();
    if (
        parameters.Length != 2
        || parameters[0].ParameterType != typeof(SPTarkov.Server.Core.Models.Eft.Match.StartLocalRaidRequestData)
        || !parameters[1].ParameterType.IsByRef
        || parameters[1].ParameterType.GetElementType() != typeof(Task<SPTarkov.Server.Core.Models.Eft.Match.StartLocalRaidResponseData>)
    )
        throw new Exception("ABPS ScavRaidTimingPatch postfix signature changed.");

    var harmony = new Harmony("port.smoke.abps.scav-raid-timing");
    harmony.Patch(target, postfix: new HarmonyMethod(postfix));
    Console.WriteLine("PASS ABPS Scav raid timing patch: LocationLifecycleService.StartLocalRaidAsync postfix registered");
}
catch (Exception e)
{
    failures.Add("ABPS Scav raid timing patch");
    Console.Error.WriteLine(e);
}

return failures.Count == 0 && count > 0 ? 0 : 1;
