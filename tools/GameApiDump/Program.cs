using System.Collections.Immutable;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;

if (args.Length == 4 && args[0] == "--check-reference")
{
    var assemblyPath = args[1];
    var referenceName = args[2];
    var expectedVersion = Version.Parse(args[3]);
    using var assemblyPe = new PEReader(File.OpenRead(assemblyPath));
    if (!assemblyPe.HasMetadata)
        throw new InvalidOperationException($"No managed metadata in {assemblyPath}.");
    var assemblyMetadata = assemblyPe.GetMetadataReader();
    var referenceHandle = assemblyMetadata.AssemblyReferences.FirstOrDefault(handle =>
        assemblyMetadata.GetString(assemblyMetadata.GetAssemblyReference(handle).Name) == referenceName);
    if (referenceHandle.IsNil)
        throw new InvalidOperationException($"{Path.GetFileName(assemblyPath)} does not reference {referenceName}.");
    var actualVersion = assemblyMetadata.GetAssemblyReference(referenceHandle).Version;
    Console.WriteLine($"REF {Path.GetFileName(assemblyPath)} -> {referenceName} {actualVersion}");
    if (actualVersion != expectedVersion)
        throw new InvalidOperationException($"Expected {referenceName} {expectedVersion}, found {actualVersion}.");
    return;
}

using var assets = JsonDocument.Parse(File.ReadAllText(args[0]));
var root = assets.RootElement;
var folders = root.GetProperty("packageFolders").EnumerateObject().Select(x => x.Name).ToArray();
var libs = root.GetProperty("libraries");
var files = new HashSet<string>();
foreach (var target in root.GetProperty("targets").EnumerateObject())
foreach (var lib in target.Value.EnumerateObject())
{
    if (!libs.TryGetProperty(lib.Name, out var info) || !info.TryGetProperty("path", out var path) || !lib.Value.TryGetProperty("compile", out var compile)) continue;
    foreach (var asset in compile.EnumerateObject())
    {
        if (!asset.Name.EndsWith(".dll", StringComparison.OrdinalIgnoreCase)) continue;
        var file = folders.Select(f => Path.Combine(f, path.GetString()!, asset.Name)).FirstOrDefault(File.Exists);
        if (file != null) files.Add(file);
    }
}
foreach (var file in files)
{
    try
    {
        using var pe = new PEReader(File.OpenRead(file));
        if (!pe.HasMetadata) continue;
        var md = pe.GetMetadataReader();
        if (Path.GetFileName(file).Equals("Assembly-CSharp.dll", StringComparison.OrdinalIgnoreCase))
        {
            foreach (var reference in md.AssemblyReferences)
            {
                var assemblyReference = md.GetAssemblyReference(reference);
                if (md.GetString(assemblyReference.Name) == "Newtonsoft.Json")
                    Console.WriteLine("REF Assembly-CSharp -> Newtonsoft.Json " + assemblyReference.Version);
            }
        }
        if (Path.GetFileName(file).Equals("Newtonsoft.Json.dll", StringComparison.OrdinalIgnoreCase))
            Console.WriteLine("ASSEMBLY Newtonsoft.Json " + md.GetAssemblyDefinition().Version + " [" + file + "]");
        var diagnosticTypes = new HashSet<string>(StringComparer.Ordinal)
        {
            "SessionResultExitStatus",
            "HideoutScreenOverlay",
            "HideoutScreenRear",
            "HideoutPlayerOwner",
            "BotHostilityService",
            "HostilityEvaluationResult",
            "DefaultUIButton",
            "BotGroupInnerHostilityData",
            "PlayerHostilityData",
            "BotHostilityData",
            "BotHostilityStatus",
            "BotGroupHostility",
            "OtherPlayerProfileScreen",
            "OverallStatsPanel",
            "ReportPanel",
            "ExitStatusScreenController",
            "CheckDeadTargetHostilityRule",
            "TarkovApplication",
            "TaskCompletionSource`1",
            "LocalGame",
            "ReportButton",
            "ComplementaryButton",
            "DefaultUiButtonNewStyle",
            "MenuScreen"
        };
        foreach (var h in md.TypeDefinitions)
        {
            var t = md.GetTypeDefinition(h);
            var name = md.GetString(t.Name);
            bool diagnosticType = diagnosticTypes.Contains(name);
            var parent = t.GetDeclaringType();
            var parentName = parent.IsNil ? "" : md.GetString(md.GetTypeDefinition(parent).Name);
            var ns = md.GetString(t.Namespace);
            bool pbtApi = ns == "EFT" && name is "Player" or "GameWorld" or "ClientBackendSession";
            foreach (var globalMethodHandle in t.GetMethods())
            {
                var globalMethod = md.GetMethodDefinition(globalMethodHandle);
                var globalName = md.GetString(globalMethod.Name);
                if (globalName != "vmethod_1") continue;
                try
                {
                    var globalSignature = globalMethod.DecodeSignature(new SignatureNames(), null);
                    Console.WriteLine($"GLOBAL API {ns}.{name}::{globalName} returns {globalSignature.ReturnType}({string.Join(", ", globalSignature.ParameterTypes)})");
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"GLOBAL API {ns}.{name}::{globalName} signature error: {ex.Message}");
                }
            }
            if (!(diagnosticType || name is "BotBossSpawn" or "BotSpawner" or "NonWavesSpawnScenario" or "Effects" or "EffectsCommutator" or "AbstractGame" or "GameTimer" or "BaseLocalGame`1" or "BotSpawnBossAndGroupParams" or "BotsGroup" or "IBotCreator" or "ICameraManager" or "BotCreationData" or "BotSpawnParams" or "BotOwner" or "UnparsedData" || parentName is "BotBossSpawn" or "BotSpawner" || pbtApi)) continue;
            Console.WriteLine($"API {Path.GetFileName(file)}: {md.GetString(t.Namespace)}.{parentName}{(parentName.Length > 0 ? "+" : "")}{name}");
            foreach (var f in t.GetFields())
            {
                var fieldName = md.GetString(md.GetFieldDefinition(f).Name);
                if (!diagnosticType && name == "Player" && !fieldName.Contains("Aggressor", StringComparison.OrdinalIgnoreCase)) continue;
                Console.WriteLine("  F " + fieldName);
            }
            foreach (var mh in t.GetMethods())
            {
                var m = md.GetMethodDefinition(mh);
                var mn = md.GetString(m.Name);
                if (diagnosticType && name == "TarkovApplication"
                    && !mn.Contains("LocalGame", StringComparison.OrdinalIgnoreCase)
                    && !mn.Contains("Match", StringComparison.OrdinalIgnoreCase)
                    && !mn.Contains("Game", StringComparison.OrdinalIgnoreCase)) continue;
                if (diagnosticType && name == "TaskCompletionSource`1"
                    && !mn.Contains("Task", StringComparison.OrdinalIgnoreCase)
                    && !mn.Contains("Result", StringComparison.OrdinalIgnoreCase)
                    && !mn.Contains("Exception", StringComparison.OrdinalIgnoreCase)
                    && !mn.StartsWith(".ctor", StringComparison.Ordinal)) continue;
                if (diagnosticType && name == "LocalGame" && mn != "vmethod_1") continue;
                if (diagnosticType && name == "TaskCompletionSource`1"
                    && ns != "Il2CppSystem.Threading.Tasks") continue;
                if (!diagnosticType && name == "Player" && mn != "OnBeenKilledByAggressor") continue;
                if (!diagnosticType && name == "GameWorld" && mn is not ("OnGameStarted" or "RegisterPlayer" or "UnregisterPlayer" or "Dispose")) continue;
                if (!diagnosticType && name == "ClientBackendSession" && mn != "GetOtherPlayerProfile") continue;
                if (!diagnosticType && mn.StartsWith("get_") && (name is "BotOwner" or "BotCreationData")) continue;
                try
                {
                    var sig = m.DecodeSignature(new SignatureNames(), null);
                    var parameters = m.GetParameters().Select(x => md.GetParameter(x)).Where(x => x.SequenceNumber > 0).OrderBy(x => x.SequenceNumber).ToArray();
                    var ps = sig.ParameterTypes.Select((x, i) => x + (i < parameters.Length ? " " + md.GetString(parameters[i].Name) : ""));
                    var methodKind = (m.Attributes & System.Reflection.MethodAttributes.Static) != 0 ? "static " : "instance ";
                    Console.WriteLine("  M " + methodKind + sig.ReturnType + " " + mn + "(" + string.Join(", ", ps) + ")");
                }
                catch { Console.WriteLine("  M " + mn); }
            }
        }
    }
    catch (Exception e) { Console.WriteLine($"Metadata inspection skipped {file}: {e.Message}"); }
}

sealed class SignatureNames : ISignatureTypeProvider<string, object?>
{
    public string GetArrayType(string e, ArrayShape s) => e + "[" + new string(',', s.Rank - 1) + "]";
    public string GetByReferenceType(string e) => e + "&";
    public string GetFunctionPointerType(MethodSignature<string> s) => "fnptr";
    public string GetGenericInstantiation(string g, ImmutableArray<string> a) => g + "<" + string.Join(",", a) + ">";
    public string GetGenericMethodParameter(object? c, int i) => "!!" + i;
    public string GetGenericTypeParameter(object? c, int i) => "!" + i;
    public string GetModifiedType(string m, string u, bool required) => u;
    public string GetPinnedType(string e) => e;
    public string GetPointerType(string e) => e + "*";
    public string GetPrimitiveType(PrimitiveTypeCode t) => t.ToString();
    public string GetSZArrayType(string e) => e + "[]";
    public string GetTypeFromDefinition(MetadataReader r, TypeDefinitionHandle h, byte k) { var t = r.GetTypeDefinition(h); return r.GetString(t.Namespace) + "." + r.GetString(t.Name); }
    public string GetTypeFromReference(MetadataReader r, TypeReferenceHandle h, byte k) { var t = r.GetTypeReference(h); return r.GetString(t.Namespace) + "." + r.GetString(t.Name); }
    public string GetTypeFromSpecification(MetadataReader r, object? c, TypeSpecificationHandle h, byte k) => r.GetTypeSpecification(h).DecodeSignature(this, c);
}
