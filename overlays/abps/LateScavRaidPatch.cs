using System.Reflection;
using System.Collections.Concurrent;
using System.Text.Json.Serialization;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Utils;
using BotPlacementSystemServer.Controllers;
using BotPlacementSystemServer.Globals;
using BotPlacementSystemServer.Models;
using HarmonyLib;
using SPTarkov.Common.Models.Logging;
using SPTarkov.DI.Annotations;
using SPTarkov.Reflection.Patching;
using SPTarkov.Server.Core.Models.Eft.Common;
using SPTarkov.Server.Core.Models.Eft.Match;
using SPTarkov.Server.Core.Services.InRaid;
using SPTarkov.Server.Core.Services.Profile;
using SPTarkov.Server.Core.Models.Spt.Tables;

namespace BotPlacementSystemServer.Patches;

// SPT 5 returns a raid-local LocationBase clone. Adjust only that clone,
// after the original asynchronous server method finishes.
[Injectable]
public class LateScavRaidPatch : AbstractPatch
{
    private static readonly ConcurrentDictionary<string, RaidPlan> Plans = new();

    public sealed record RaidPlan(
        [property: JsonPropertyName("enabled")] bool Enabled,
        [property: JsonPropertyName("minutes")] int Minutes,
        [property: JsonPropertyName("pmcs")] int Pmcs);

    public sealed record RaidPlanRequest : IRequestData
    {
        [JsonPropertyName("minutes")] public int Minutes { get; set; }
        [JsonPropertyName("location")] public string? Location { get; set; }
    }

    public static void ClearPlan(string session) => Plans.TryRemove(session, out _);

    public static RaidPlan GetOrCreatePlan(MongoId sessionId, double fullMinutes, string? location, int mapMaxPlayers = 0)
    {
        var config = ModConfig.Config.LateScavRaid;
        var session = sessionId.ToString();
        if (!config.Enable) return new RaidPlan(false, 0, 0);
        if (Plans.TryGetValue(session, out var existing)) return existing;
        // The client may ask before local/start; the pre-raid configuration
        // already stores the selected map in SPT's per-profile activity data.
        if (string.IsNullOrWhiteSpace(location))
            location = _activity.GetProfileActivityRaidData(sessionId).RaidConfiguration?.Location;
        if (string.IsNullOrWhiteSpace(location))
            return new RaidPlan(false, 0, 0); // wait for the real map, never guess capacity

        var map = _locations.GetLocation(location)?.Base;
        location = (map?.Id ?? location).ToLowerInvariant();
        if (!ModConfig.Config.ScavConfig.StartingScavs.MaxBotSpawns.TryGetValue(location, out _))
            return new RaidPlan(false, 0, 0);
        if (fullMinutes < 2 || !double.IsFinite(fullMinutes))
            return new RaidPlan(false, 0, 0);
        // Prefer authoritative full map duration (not a possibly shortened client timer).
        var pve = Convert.ToDouble(map?.EscapeTimeLimitPVE);
        var normal = Convert.ToDouble(map?.EscapeTimeLimit);
        if (pve >= 2) fullMinutes = pve;
        else if (normal >= 2) fullMinutes = normal;
        var pmcConfig = ModConfig.Config.PmcConfig;
        var configuredMax = pmcConfig.StartingPMCs.MapLimits[location].Max;
        var capacity = mapMaxPlayers > 0 ? mapMaxPlayers : map?.MaxPlayers ?? 0;
        if (capacity <= 0) capacity = Math.Max(0, configuredMax);
        if (!pmcConfig.StartingPMCs.Enable || (location == "labyrinth" && configuredMax == 0))
            capacity = 0;
        return Plans.GetOrAdd(session, _ =>
        {
            var minutes = RemainingMinutes(fullMinutes, config, Random.Shared.NextDouble());
            var fraction = minutes / fullMinutes;
            var count = RemainingPmcCount(config, capacity, fraction, Random.Shared);
            _logger.Info($"[ABPS population v5] {location}: capacity={capacity}, remaining={minutes}/{fullMinutes} ({fraction:P0}), probability={SurvivorProbability(fraction):P1}, PMC survivors={count}");
            return new RaidPlan(true, minutes, count);
        });
    }

    private static PmcSpawns _pmcs = null!;
    private static ScavSpawns _scavs = null!;
    private static ISptLogger<LateScavRaidPatch> _logger = null!;
    private static LocationTable _locations = null!;
    private static ProfileActivityService _activity = null!;

    public LateScavRaidPatch(PmcSpawns pmcs, ScavSpawns scavs, ISptLogger<LateScavRaidPatch> logger, LocationTable locations, ProfileActivityService activity)
    {
        _pmcs = pmcs;
        _scavs = scavs;
        _logger = logger;
        _locations = locations;
        _activity = activity;
    }

    protected override MethodBase GetTargetMethod() =>
        AccessTools.Method(typeof(LocationLifecycleService), "StartLocalRaidAsync");

    [PatchPostfix]
    public static void Postfix(MongoId __0, StartLocalRaidRequestData __1, ref Task<StartLocalRaidResponseData> __result)
    {
        _logger.Info($"[ABPS raid v3] Server start: side={__1.PlayerSide}, map={__1.Location}, lateEnabled={ModConfig.Config.LateScavRaid.Enable}");
        if (IsScav(__1.PlayerSide) && ModConfig.Config.LateScavRaid.Enable)
            __result = AdjustAsync(__result, __1.Location, __0);
    }

    public static bool IsScav(string? side) =>
        string.Equals(side, "savage", StringComparison.OrdinalIgnoreCase) ||
        string.Equals(side, "scav", StringComparison.OrdinalIgnoreCase);

    public static int RemainingMinutes(double fullMinutes, LateScavRaidConfig config, double roll)
    {
        if (!double.IsFinite(fullMinutes) || fullMinutes < 2) return 0;
        var min = double.IsFinite(config.MinRemainingFraction) ? Math.Clamp(config.MinRemainingFraction, .05, .95) : .18;
        var max = double.IsFinite(config.MaxRemainingFraction) ? Math.Clamp(config.MaxRemainingFraction, min, .95) : .40;
        // Two draws are unnecessary: a squared uniform draw biases toward later entries.
        var fraction = min + (max - min) * Math.Pow(Math.Clamp(roll, 0, 1), 2);
        return Math.Clamp((int)Math.Round(fullMinutes * fraction), 1, (int)Math.Ceiling(fullMinutes) - 1);
    }

    // Tuned game-balance heuristic, not measured online survival statistics.
    // 18% remaining -> 4% chance per original PMC; 40% -> 20.5%.
    public static double SurvivorProbability(double remainingFraction) =>
        double.IsFinite(remainingFraction)
            ? Math.Clamp(0.04 + 0.75 * (remainingFraction - 0.18), 0.01, 0.35)
            : 0.01;

    public static int SurvivorCap(LateScavRaidConfig config, int capacity)
    {
        capacity = Math.Max(0, capacity);
        var fraction = double.IsFinite(config.SurvivorCapFraction)
            ? Math.Clamp(config.SurvivorCapFraction, 0, 1) : 0.25;
        return Math.Min(Math.Clamp(config.MaxRemainingPmcs, 0, 20),
            Math.Min(capacity, (int)Math.Ceiling(capacity * fraction)));
    }

    public static int RemainingPmcCount(LateScavRaidConfig config, int capacity, double remainingFraction, Random random)
    {
        var max = SurvivorCap(config, capacity);
        var min = Math.Clamp(config.MinRemainingPmcs, 0, max);
        var probability = SurvivorProbability(remainingFraction);
        var count = 0;
        // Independent rolls give natural variation but stay bounded by map size.
        for (var i = 0; i < Math.Max(0, capacity) && count < max; i++)
            if (random.NextDouble() < probability) count++;
        return Math.Clamp(count, min, max);
    }

    private static bool IsPmc(BossLocationSpawn wave) =>
        string.Equals(wave.BossName, "pmcUSEC", StringComparison.OrdinalIgnoreCase) ||
        string.Equals(wave.BossName, "pmcBEAR", StringComparison.OrdinalIgnoreCase);

    private static async Task<StartLocalRaidResponseData> AdjustAsync(Task<StartLocalRaidResponseData> original, string? requestedLocation, MongoId session)
    {
        var result = await original.ConfigureAwait(false);
        var map = result.LocationLoot;
        if (map is null || string.IsNullOrWhiteSpace(requestedLocation)) return result;

        var location = requestedLocation.ToLowerInvariant();
        // Restrict changes to maps supported by ABPS, not hideout/tutorial/unknown maps.
        if (!ModConfig.Config.ScavConfig.StartingScavs.MaxBotSpawns.TryGetValue(location, out _))
            return result;

        var pveTime = Convert.ToDouble(map.EscapeTimeLimitPVE);
        var fullMinutes = pveTime > 0 ? pveTime : Convert.ToDouble(map.EscapeTimeLimit);
        var plan = GetOrCreatePlan(session, fullMinutes, location, map.MaxPlayers);
        var remaining = plan.Minutes;
        if (remaining <= 0) return result;
        var remainingSeconds = remaining * 60;
        var elapsedSeconds = Math.Max(0, fullMinutes * 60 - remainingSeconds);

        var count = plan.Pmcs;

        // Build replacement lists first. Keep other bosses; shift their absolute
        // raid times to the new timeline, preserving -1 and trigger-based entries.
        var replacement = (map.BossLocationSpawn ?? [])
            .Where(wave => !IsPmc(wave))
            .Select(wave => wave with
            {
                Time = wave.Time is > 0 ? Math.Max(1, wave.Time.Value - elapsedSeconds) : wave.Time
            }).ToList();
        if (count > 0)
            replacement.AddRange(_pmcs.GenerateScavRaidRemainingPmcs(location, remainingSeconds, count));

        var scavConfig = ModConfig.Config.ScavConfig;
        var scavsAllowed = (location != "laboratory" || scavConfig.Waves.AllowScavsOnLaboratory) &&
                           (location != "labyrinth" || scavConfig.Waves.AllowScavsOnLabyrinth);
        var scavWaves = scavsAllowed ? _scavs.GetLateStartMapData(location, remainingSeconds) : new List<Wave>();

        map.BossLocationSpawn = replacement;
        map.Waves = scavWaves;
        map.EscapeTimeLimit = remaining;
        map.EscapeTimeLimitPVE = remaining;
        map.EscapeTimeLimitCoop = remaining;

        // A short raid still needs a usable non-wave scav spawn window.
        if (scavsAllowed && scavConfig.Waves.Enable)
        {
            map.BotStart = Math.Min(15, remainingSeconds / 8);
            map.BotStop = Math.Max(map.BotStart + 1, remainingSeconds - Math.Min(120, remainingSeconds / 4));
        }
        _logger.Info($"[ABPS] Late scav raid: {location}, {remaining}/{fullMinutes} minutes, {count} planned PMC survivors, no PMC reinforcement waves.");
        return result;
    }
}
