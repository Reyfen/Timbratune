using System.Text.Json;
using Reyfen.Timbratune.Services;

namespace Reyfen.Timbratune.Features.Read;

public sealed class ReadingManager(PassageStore store)
{
    public static IReadOnlyList<Passage> Presets { get; } = LoadPresets();

    private static Passage[] LoadPresets()
    {
        using var source = typeof(ReadingManager).Assembly.GetManifestResourceStream("Timbratune.Presets.json")!;
        return JsonSerializer.Deserialize(source, ReadingJson.Default.PassageArray)!;
    }

    public Task<Book> LoadAsync() => store.LoadAsync();
    public Task SaveAsync(Book next) => store.SaveAsync(next);
}
