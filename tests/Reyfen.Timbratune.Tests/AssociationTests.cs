using System.Text.Json.Nodes;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Desktop;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shell;

namespace Reyfen.Timbratune.Tests;

public sealed class AssociationTests
{
    private sealed class Documents : ISettingsStore
    {
        private readonly Dictionary<string, JsonObject> _files = [];
        public JsonObject? Load(string name) => _files.GetValueOrDefault(name)?.DeepClone().AsObject();
        public void Save(string name, JsonObject document) => _files[name] = document.DeepClone().AsObject();
        internal SettingsService Open() => new(this, [AssociationChoice.Answer, AssociationChoice.Imports, PortableAssociation.Owned]);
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
        Assert.Equal(AssociationQuestion.None, hidden.CountImport());
        Assert.Equal("ask", settings.Get(AssociationChoice.Answer));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void AsksOnTheFirstThirdAndTenthImportAcrossRestarts(bool linux)
    {
        var documents = new Documents();
        var store = new FakeStore(linux);
        var asked = new List<(int, AssociationQuestion)>();
        for (var press = 1; press <= 15; press++)
        {
            using var settings = documents.Open();
            var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
            var question = choice.CountImport();
            if (question != AssociationQuestion.None) asked.Add((press, question));
        }
        Assert.Equal([(1, AssociationQuestion.Ask), (3, AssociationQuestion.Ask), (10, AssociationQuestion.Last)], asked);
        Assert.Empty(store.Changes);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void AnAnswerStopsTheQuestion(bool yes)
    {
        var documents = new Documents();
        var store = new FakeStore(linux: false);
        using (var settings = documents.Open())
        {
            var choice = new AssociationChoice(settings, new PortableAssociation(settings, store));
            Assert.Equal(AssociationQuestion.Ask, choice.CountImport());
            (yes ? choice.YesCommand : choice.NeverCommand).Execute(null);
        }
        using var next = documents.Open();
        var later = new AssociationChoice(next, new PortableAssociation(next, store));
        Assert.Equal(yes, later.Enabled);
        for (var press = 2; press <= 12; press++) Assert.Equal(AssociationQuestion.None, later.CountImport());
        Assert.Equal(yes, store.Values.Count > 0);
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
