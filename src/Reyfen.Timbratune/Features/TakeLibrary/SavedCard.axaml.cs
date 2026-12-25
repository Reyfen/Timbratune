using Avalonia;
using Avalonia.Controls;
using Avalonia.Automation;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Features.TakeLibrary;

public partial class SavedCard : UserControl
{
    private TakeCardViewModel? _card;
    public SavedCard()
    {
        InitializeComponent();
        Loaded += (_, _) => Connect(DataContext as TakeCardViewModel);
        Unloaded += (_, _) => Connect(null);
        Hit.Held += () => { if (_card != null) _card.Library?.Toggle(_card.Id); };
        Hit.Click += (_, _) => { if (_card != null) _card.Library?.Tap(_card); };
        SizeChanged += (_, _) => Align();
    }
    private void Connect(TakeCardViewModel? card)
    {
        if (_card != null) { _card.Show(false); _card.PropertyChanged -= Announce; }
        _card = card;
        if (card == null) return;
        Align();
        card.PropertyChanged += Announce;
        card.Show(true);
    }
    private void Announce(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (_card == null || e.PropertyName is not ("Readings" or "Checked")) return;
        var parts = _card.Readings.Select((v,i) => PracticeMetrics.Names[i] + " " +
            (v.HasValue ? PracticeMetrics.Labels[i][PracticeMetrics.Zone(i, v.Value)] + " " +
                Core.Domain.Zones.Fmt(v, " " + PracticeMetrics.Units[i]) : "No data"));
        AutomationProperties.SetHelpText(Hit, (_card.Checked ? "Selected. " : "") + string.Join(", ", parts));
    }
    private void Align()
    {
        var inset = Bounds.Width * 16 / 405;
        var clock = (_card?.Duration.Length ?? 4) > 5 ? 74 : 47;
        Top.Margin = new Thickness(inset, 0);
        Top.ColumnDefinitions[1].Width = new GridLength(clock + 44);
        Tools.Margin = new Thickness(0, 6, inset, 0);
        Pencil.Margin = new Thickness(0, 0, clock, 0);
        Player.Margin = new Thickness(Math.Max(0, inset - 6), 3, inset, 0);
    }
}
