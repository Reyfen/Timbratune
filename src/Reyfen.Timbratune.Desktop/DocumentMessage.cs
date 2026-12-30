using System.Text;

namespace Reyfen.Timbratune.Desktop;

internal static class DocumentMessage
{
    // Reject invalid byte counts before allocating or reading the payload.
    public static async Task<string?> ReadPathAsync(Stream source, CancellationToken token)
    {
        var size = new byte[sizeof(int)];
        await source.ReadExactlyAsync(size, token);
        int length = BitConverter.ToInt32(size);
        if (length is <= 0 or > 131072) return null;
        var bytes = new byte[length];
        await source.ReadExactlyAsync(bytes, token);
        return Encoding.UTF8.GetString(bytes);
    }
}
