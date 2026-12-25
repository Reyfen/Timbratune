using Avalonia.Controls;

namespace Reyfen.Timbratune.Controls;

public partial class ReviewView : UserControl
{
    public ReviewView()
    {
        InitializeComponent();
        Loaded += (_, _) => Cancel.Focus();
    }
}
