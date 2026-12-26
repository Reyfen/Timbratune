using System.Reflection;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Tests;

public sealed class AppInfoTests
{
    [Fact]
    public void FooterIncludesTheBuildRevisionWithoutChangingTheProductVersion()
    {
        var product = Version.Parse(Core.Storage.TakeArchive.AppVersion);
        var file = Version.Parse(typeof(AppInfo).Assembly.GetCustomAttribute<AssemblyFileVersionAttribute>()!.Version);
        var expected = product.Revision < 0 && file.Revision > 0 && file.ToString(3) == product.ToString() ? file : product;

        Assert.Equal(product.ToString(), AppInfo.Version);
        Assert.Equal($"v{expected}", AppInfo.VersionText);
        Assert.Contains(AppInfo.VersionText, AppInfo.CreditsText);
    }
}
