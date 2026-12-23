using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Diagnostics;

namespace Reyfen.Timbratune.Core.Tests;

public sealed class CommunityEngineTests
{
    [Fact]
    public void CommunityEngineNeedsNoCredentialsOrSetup()
    {
        IAnalysisEngine engine = new AcousticsAnalysisEngine();
        var log = new Log();
        Assert.True(engine.Initialize(log));
        Assert.True(engine.IsAvailable);
        Assert.Null(engine.UnavailableReason);
        var entry = Assert.Single(log.Entries);
        Assert.Equal(AppLogLevel.Info, entry.Level);
        Assert.Contains("0.3.2", entry.Message);
        Assert.Contains("no initialization", entry.Message);
    }

    private sealed class Log : IAppLog
    {
        public List<(AppLogLevel Level, string Message)> Entries { get; } = [];
        public bool IsEnabled(AppLogLevel level) => true;
        public void Write(AppLogLevel level, string area, string message, Exception? error = null)
            => Entries.Add((level, message));
    }
}
