using System.ComponentModel;
using System.Runtime.CompilerServices;

namespace AvaloniaApp.ViewModels;

public sealed class MainViewModel : INotifyPropertyChanged
{
    private string _status = "Avalonia 11 on Windows 11 x64";
    public string Status
    {
        get => _status;
        set { _status = value; OnPropertyChanged(); }
    }

    public event PropertyChangedEventHandler? PropertyChanged;
    private void OnPropertyChanged([CallerMemberName] string? name = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
}
