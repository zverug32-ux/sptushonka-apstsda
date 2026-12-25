using System.Reflection;
using BotCallsigns;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;

var resolver = typeof(EditBotNames).GetMethod("ResolveBotType", BindingFlags.Static | BindingFlags.NonPublic)
    ?? throw new Exception("Bot Callsigns resolver missing");

var current = new Dictionary<string, BotType?>
{
    ["pmcusec"] = new() { FirstNames = ["USEC_TEST"] },
    ["pmcbear"] = new() { FirstNames = ["BEAR_TEST"] }
};
var usec = (BotType?)resolver.Invoke(null, [current, new[] { "pmcusec", "usec" }]);
var bear = (BotType?)resolver.Invoke(null, [current, new[] { "pmcbear", "bear" }]);
if (usec?.FirstNames.Single() != "USEC_TEST" || bear?.FirstNames.Single() != "BEAR_TEST")
    throw new Exception("Bot Callsigns failed to resolve SPT 5.0 PMC type keys.");

var legacy = new Dictionary<string, BotType?>
{
    ["usec"] = new() { FirstNames = ["LEGACY_USEC"] },
    ["bear"] = new() { FirstNames = ["LEGACY_BEAR"] }
};
var legacyUsec = (BotType?)resolver.Invoke(null, [legacy, new[] { "pmcusec", "usec" }]);
var legacyBear = (BotType?)resolver.Invoke(null, [legacy, new[] { "pmcbear", "bear" }]);
if (legacyUsec?.FirstNames.Single() != "LEGACY_USEC" || legacyBear?.FirstNames.Single() != "LEGACY_BEAR")
    throw new Exception("Bot Callsigns legacy fallback failed.");

Console.WriteLine("PASS Bot Callsigns: pmcusec/pmcbear targets and legacy fallbacks");
