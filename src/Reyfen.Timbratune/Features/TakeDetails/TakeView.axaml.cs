using Avalonia;
using Avalonia.Controls;

namespace Reyfen.Timbratune.Features.TakeDetails;

public partial class TakeView : UserControl
{
    public static readonly StyledProperty<object?> PlayerProperty =
        AvaloniaProperty.Register<TakeView, object?>(nameof(Player));

    public object? Player
    {
        get => GetValue(PlayerProperty);
        set => SetValue(PlayerProperty, value);
    }

    public TakeView() => InitializeComponent();
}
