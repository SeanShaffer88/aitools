using System;
using System.Windows.Forms;

internal static class ListStartupFixture
{
    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        using (var window = new Form())
        using (var list = new ListView())
        using (var load = new Timer())
        {
            window.Text = "Synthetic native list";
            window.ClientSize = new System.Drawing.Size(560, 440);
            list.Dock = DockStyle.Fill;
            list.View = View.Details;
            list.Columns.Add("Item", 420);
            window.Controls.Add(list);
#if SLOW
            load.Interval = 700;
#else
            load.Interval = 60;
#endif
            load.Tick += delegate
            {
                load.Stop();
                list.BeginUpdate();
                try
                {
                    for (int i = 1; i <= 250; i++)
                        list.Items.Add("Synthetic item " + i.ToString("000"));
                }
                finally { list.EndUpdate(); }
            };
            window.Shown += delegate { load.Start(); };
            Application.Run(window);
        }
    }
}
