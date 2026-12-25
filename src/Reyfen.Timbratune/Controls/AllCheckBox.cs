using Avalonia.Controls;

namespace Reyfen.Timbratune.Controls;

/// <summary>A mixed library selection expands to all items on the next click or Space.</summary>
public sealed class AllCheckBox : CheckBox
{
    protected override Type StyleKeyOverride => typeof(CheckBox);
    protected override void Toggle() => SetCurrentValue(IsCheckedProperty, IsChecked != true);
}
