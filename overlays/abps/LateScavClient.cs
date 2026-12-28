using System;
using System.Collections.Generic;
using System.Reflection;
using System.Text.Json;
using System.Text.Json.Serialization;
using EFT;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using SPTushonka.Common.Http;

namespace BotPlacementSystemClient.Patches;

// The client can calculate session time from a cached map, before consuming
// the local/start response. Use the same server-selected plan here.
internal static class LateScavClient
{
    private static bool _isScav;
    private static RaidPlan _plan;
    private static int _scheduled;
    private static readonly MethodInfo ProfileMethod =
        AccessTools.Method(typeof(TarkovApplication), "GetProfileForLocalGame");

    private sealed class RaidPlan
    {
        [JsonPropertyName("enabled")] public bool Enabled { get; set; }
        [JsonPropertyName("minutes")] public int Minutes { get; set; }
        [JsonPropertyName("pmcs")] public int Pmcs { get; set; }
    }

    internal static void Install()
    {
        try
        {
            var harmony = new Harmony("com.acidphantasm.botplacementsystem.latescav.v3");
            var create = AccessTools.Method(typeof(TarkovApplication), "LocalGameCreate");
            var timer = AccessTools.Method(typeof(TarkovApplication), "LocalGameSessionTime", new[] { typeof(int) });
            if (create == null || timer == null || ProfileMethod == null)
                throw new MissingMethodException("Local game create/time/profile API missing");
            harmony.Patch(create, prefix: new HarmonyMethod(typeof(LateScavClient), nameof(BeginRaid)));
            harmony.Patch(timer, postfix: new HarmonyMethod(typeof(LateScavClient), nameof(ApplyTime)));
            Plugin.LogSource.LogInfo("[ABPS raid v3] Client time and side hooks installed");
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError("[ABPS raid v3] Client hook install failed: " + ex);
        }
    }

    private static bool IsScav(TarkovApplication app)
    {
        var profile = ProfileMethod?.Invoke(app, null) as Profile;
        return profile?.Info?.Side == EPlayerSide.Savage;
    }

    private static void BeginRaid(TarkovApplication __instance)
    {
        _plan = null;
        _scheduled = 0;
        _isScav = false;
        try
        {
            _isScav = IsScav(__instance);
            Plugin.LogSource.LogInfo($"[ABPS raid v3] Client local game: scav={_isScav}");
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError("[ABPS raid v3] Cannot resolve raid side: " + ex);
        }
    }

    private static void ApplyTime(TarkovApplication __instance, int __0, ref Il2CppSystem.TimeSpan __result)
    {
        try
        {
            _isScav = IsScav(__instance);
            if (!_isScav || __0 < 2) return;

            LoadPlan(__0);

            // Do not guess if the matching server DLL is missing or the server
            // explicitly disabled late raids. Report that instead.
            if (_plan == null || !_plan.Enabled || _plan.Minutes <= 0)
            {
                Plugin.LogSource.LogWarning("[ABPS raid v3] No enabled raid plan received; leaving client time unchanged");
                return;
            }

            __result = Il2CppSystem.TimeSpan.FromMinutes(_plan.Minutes);
            Plugin.LogSource.LogInfo($"[ABPS raid v3] Client timer applied: {_plan.Minutes} minutes, PMC cap={_plan.Pmcs}");
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError("[ABPS raid v3] Timer hook failed: " + ex);
        }
    }

    private static void LoadPlan(int minutes)
    {
        if (_plan?.Enabled == true || (_plan != null && minutes == 0)) return;
        try
        {
            var request = JsonSerializer.Serialize(new { minutes, location = "" });
            var response = RequestHandler.PostJson("/botplacementsystem/raid/plan", request);
            _plan = JsonSerializer.Deserialize<RaidPlan>(response);
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError("[ABPS raid v3] Server plan request failed: " + ex);
        }
    }

    // Invoked before the game's boss wave scheduler processes the cached map.
    // Count escorts as PMCs and keep all non-PMC bosses.
    internal static void LimitWaves(ref Il2CppReferenceArray<BossLocationSpawn> waves)
    {
        if (!_isScav || waves == null) return;
        if (_plan == null) LoadPlan(0);
        if (_plan == null || !_plan.Enabled) return;

        try
        {
            var kept = new List<BossLocationSpawn>();
            var total = 0;
            var cap = Math.Max(0, _plan.Pmcs);
            foreach (var wave in waves)
            {
                if (wave.BossType != WildSpawnType.pmcBEAR && wave.BossType != WildSpawnType.pmcUSEC)
                {
                    kept.Add(wave);
                    continue;
                }
                var count = 1 + Math.Max(0, wave.EscortCount);
                if (total + count > cap) continue;
                kept.Add(wave);
                total += count;
            }
            var limited = new Il2CppReferenceArray<BossLocationSpawn>(kept.Count);
            for (var i = 0; i < kept.Count; i++) limited[i] = kept[i];
            waves = limited;
            Plugin.LogSource.LogInfo($"[ABPS raid v3] Client wave list applied: {total}/{cap} planned PMCs");
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError("[ABPS raid v3] Client wave filter failed: " + ex);
        }
    }

    // Additional guard for the ABPS spawn path, even if a cached wave survives
    // the scheduler filter. Count groups as a whole; never add replacements.
    internal static bool AllowPmcSpawn(int count)
    {
        if (!_isScav || _plan == null || !_plan.Enabled) return true;
        if (_scheduled + count > Math.Max(0, _plan.Pmcs))
        {
            Plugin.LogSource.LogInfo("[ABPS raid v3] Suppressed excess PMC wave");
            return false;
        }
        _scheduled += count;
        return true;
    }
}
