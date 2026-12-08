using Spectre.Console;

var table = new Table().AddColumn("Target").AddColumn("Arch");
table.AddRow("Windows 11", "x64");
AnsiConsole.Write(table);
