using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;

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
        foreach (var h in md.TypeDefinitions)
        {
            var t = md.GetTypeDefinition(h);
            var name = md.GetString(t.Name);
            var parent = t.GetDeclaringType();
            var parentName = parent.IsNil ? "" : md.GetString(md.GetTypeDefinition(parent).Name);
            if (!(name is "BotBossSpawn" or "BotSpawner" or "NonWavesSpawnScenario" or "Effects" or "EffectsCommutator" or "AbstractGame" or "GameTimer" or "BaseLocalGame`1" || parentName is "BotBossSpawn" or "BotSpawner")) continue;
            Console.WriteLine($"API {Path.GetFileName(file)}: {md.GetString(t.Namespace)}.{parentName}{(parentName.Length > 0 ? "+" : "")}{name}");
            foreach (var f in t.GetFields()) Console.WriteLine("  F " + md.GetString(md.GetFieldDefinition(f).Name));
            foreach (var m in t.GetMethods()) Console.WriteLine("  M " + md.GetString(md.GetMethodDefinition(m).Name));
        }
    }
    catch (Exception e) { Console.WriteLine($"Metadata inspection skipped {file}: {e.Message}"); }
}
