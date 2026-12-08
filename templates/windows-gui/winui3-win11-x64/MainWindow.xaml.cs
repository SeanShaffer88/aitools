using Microsoft.UI.Xaml;

namespace WinUiApp;

public sealed partial class MainWindow : Window
{
    private int _clicks;

    public MainWindow()
    {
        InitializeComponent();
    }

    private void OnActionClick(object sender, RoutedEventArgs e)
    {
        _clicks++;
        StatusText.Text = $"Clicked {_clicks} time(s)";
    }
}
