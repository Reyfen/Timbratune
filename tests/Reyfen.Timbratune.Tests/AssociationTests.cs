using System.Text.Json.Nodes;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Desktop;
using Reyfen.Timbratune.Shell;

namespace Reyfen.Timbratune.Tests;

public sealed class AssociationTests
{
    private sealed class Documents : ISettingsStore
    {
        private readonly Dictionary<string, JsonObject> _files = [];
        public JsonObject? Load(string name) => _files.GetValueOrDefault(name)?.DeepClone().AsObject();
        public void Save(string name, JsonObject document) => _files[name] = document.DeepClone().AsObject();
        internal SettingsService Open() => new(this, [AssociationChoice.Answer, PortableAssociation.Owned]);
    }

    private sealed class FakeStore(bool linux) : IAssociationStore
    {
        public string Exe = "/opt/Timbratune";
        public IEnumerable<AssociationEntry> Entries =>
            linux ? PortableAssociation.LinuxEntries(Exe) : PortableAssociation.WindowsEntries(Exe);
        public readonly Dictionary<string, string> Values = [];
        public readonly List<AssociationEntry> Changes = [];
        public string? Read(AssociationEntry entry) => Values.GetValueOrDefault(entry.Id);
        public void Write(AssociationEntry entry)
        {
            Changes.Add(entry);
            Values[entry.Id] = entry.Value;
        }
        public void Remove(AssociationEntry entry)
        {
            Changes.Add(entry);
            Values.Remove(entry.Id);
        }
    }

    [Fact]
    public void OnlyNormalPublishedLaunchCanAsk()
    {
        Assert.True(PortableAssociation.Eligible(true, [], null, null));
        Assert.False(PortableAssociation.Eligible(false, [], null, null));
        Assert.False(PortableAssociation.Eligible(true, ["--import"], null, null));
        Assert.False(PortableAssociation.Eligible(true, ["take.tmbr"], null, null));
        Assert.False(PortableAssociation.Eligible(true, [], "temp", null));
        Assert.False(PortableAssociation.Eligible(true, [], null, "fake.wav"));
        using var settings = new Documents().Open();
        var hidden = new AssociationChoice(settings, null);
        Assert.False(hidden.Available);
        Assert.False(hidden.Asking);
        Assert.Equal("ask", settings.Get(AssociationChoice.Answer));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void NoWritesBeforeYesAndNotNowSurvivesRestart(bool linux)
    {
        var documents = new Documents();
        var store = new FakeStore(linux);
        using (var settings = documents.Open())
        {
            var prompt = new AssociationChoice(settings, new PortableAssociation(settings, store));
            Assert.True(prompt.Asking);
            Assert.Empty(store.Changes);
            prompt.NotNowCommand.Execute(null);
            Assert.False(prompt.Asking);
            Assert.Empty(store.Changes);
        }
        using var next = documents.Open();
        var choice = new AssociationChoice(next, new PortableAssociation(next, store));
        Assert.False(choice.Asking);
        Assert.False(choice.Enabled);
        Assert.Empty(store.Changes);
        choice.YesCommand.Execute(null);
        Assert.True(choice.Enabled);
        Assert.Equal(store.Entries.Count(), store.Changes.Count);
        Assert.DoesNotContain(store.Changes, e => e.Key.Contains("UserChoice"));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void RefreshOnlyOwnPathAndRemoveOnlyUnchangedEntries(bool linux)
    {
        var documents = new Documents();
        var store = new FakeStore(linux);
        var existing = store.Entries.First(e => !e.UsesPath);
        store.Values[existing.Id] = "another app";
        using (var settings = documents.Open())
        {
            var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
            choice.YesCommand.Execute(null);
            Assert.False(choice.Asking);
            Assert.DoesNotContain(existing, store.Changes);
        }
        store.Changes.Clear();
        store.Exe += " moved";
        using (var settings = documents.Open())
        {
            var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
            Assert.True(choice.Enabled);
            Assert.False(choice.Asking);
            Assert.Equal(store.Entries.Where(e => e.UsesPath), store.Changes);
            Assert.All(store.Changes, e => Assert.Contains(store.Exe, store.Values[e.Id]));
            choice.TurnOffCommand.Execute(null);
            Assert.Equal(existing.Id, Assert.Single(store.Values).Key);
        }
        store.Changes.Clear();
        using var later = documents.Open();
        var off = new AssociationChoice(later, new PortableAssociation(later, store));
        Assert.False(off.Asking);
        Assert.False(off.Enabled);
        Assert.Empty(store.Changes);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void YesTakesOverAnEarlierCopysEntriesAndTurnOffRemovesThem(bool linux)
    {
        var store = new FakeStore(linux) { Exe = "/opt/Old" };
        foreach (var entry in store.Entries) store.Values[entry.Id] = entry.Value;
        store.Exe = "/opt/New";
        using var settings = new Documents().Open();
        var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
        Assert.Empty(store.Changes);
        choice.YesCommand.Execute(null);
        Assert.Equal(store.Entries.Where(e => e.UsesPath), store.Changes);
        Assert.All(store.Entries, e => Assert.Equal(e.Value, store.Values[e.Id]));
        choice.TurnOffCommand.Execute(null);
        Assert.Empty(store.Values);
    }

    [Fact]
    public void YesKeepsAHandMadeLinuxLauncherWithOurFileName()
    {
        var store = new FakeStore(linux: true);
        var launcher = store.Entries.Single(e => e.UsesPath);
        var mine = launcher.Value.Replace("NoDisplay=true\n", "Icon=voice\n");
        store.Values[launcher.Id] = mine;
        using var settings = new Documents().Open();
        var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
        choice.YesCommand.Execute(null);
        choice.TurnOffCommand.Execute(null);
        Assert.Equal(mine, Assert.Single(store.Values).Value);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void YesNeverTouchesAForeignValue(bool linux)
    {
        var store = new FakeStore(linux);
        foreach (var entry in store.Entries) store.Values[entry.Id] = PortableAssociation.Foreign;
        using var settings = new Documents().Open();
        var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
        choice.YesCommand.Execute(null);
        choice.TurnOffCommand.Execute(null);
        Assert.Empty(store.Changes);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void NeverRestoreDeletedEntriesOrOverwriteAnotherChoice(bool linux)
    {
        var store = new FakeStore(linux);
        var documents = new Documents();
        using (var settings = documents.Open())
            new AssociationChoice(settings, new PortableAssociation(settings, store)).YesCommand.Execute(null);
        var changed = store.Entries.Last(e => e.UsesPath);
        store.Values[changed.Id] = "changed";
        store.Values.Remove(store.Entries.First(e => !e.UsesPath).Id);
        store.Changes.Clear();
        using var next = documents.Open();
        var choice = new AssociationChoice(next, new PortableAssociation(next, store));
        Assert.Empty(store.Changes);
        choice.TurnOffCommand.Execute(null);
        Assert.Equal("changed", Assert.Single(store.Values).Value);
    }
}
