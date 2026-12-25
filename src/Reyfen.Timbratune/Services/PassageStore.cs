using System.Text.Json;
using System.Text.Json.Serialization;
using Reyfen.Timbratune.Core.Storage;

namespace Reyfen.Timbratune.Services;

public sealed record Passage(string Id, string Title, string Body);
public sealed record Book(Passage[] Personal, string[] Hidden, string? Active);
[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase)]
[JsonSerializable(typeof(Book))]
[JsonSerializable(typeof(Passage[]))]
internal sealed partial class ReadingJson : JsonSerializerContext;

/// <summary>Persists texts as a single atomic document independent of device preferences.</summary>
public sealed class PassageStore(IDataStore data)
{
    private const string Name = "reading/passages.json";
    public Task<Book> LoadAsync() => Task.Run(() =>
    {
        if (!data.Exists(Name)) return new Book([], [], null);
        using var stream = data.OpenRead(Name);
        var book = JsonSerializer.Deserialize(stream, ReadingJson.Default.Book);
        if (book?.Personal == null || book.Hidden == null || book.Personal.Any(t =>
                t == null || string.IsNullOrWhiteSpace(t.Id) || t.Title == null || t.Body == null))
            throw new InvalidDataException("Unable to read the saved texts.");
        return book;
    });
    public Task SaveAsync(Book next) => Task.Run(() =>
        data.Write(Name, s => JsonSerializer.Serialize(s, next, ReadingJson.Default.Book)));
}
