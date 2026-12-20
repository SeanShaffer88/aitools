[CmdletBinding()]
param([ValidateRange(2,5000)][int]$Rows=1000)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing @"
using System;
using System.Collections;
using System.Drawing;
using System.Windows.Forms;
public sealed class ListSortDemo : Form {
 private readonly ListView list = new ListView();
 private bool ascending=true;
 public ListSortDemo(int rows){
  Text="Synthetic list-sort demo, PID "+System.Diagnostics.Process.GetCurrentProcess().Id;
  ClientSize=new Size(680,450);
  StartPosition=FormStartPosition.CenterScreen;
  list.View=View.Details;list.Dock=DockStyle.Fill;list.FullRowSelect=true;
  list.Columns.Add("Synthetic label",500);
  list.BeginUpdate();
  for(int n=1;n<=rows;n++)list.Items.Add("Test row "+n.ToString("D5"));
  list.EndUpdate();Controls.Add(list);
  list.ColumnClick += delegate {ascending=!ascending;list.ListViewItemSorter=new CompareRows(ascending);list.Sort();};
 }
 private class CompareRows : IComparer {
  private readonly bool ascending;
  public CompareRows(bool ascending){this.ascending=ascending;}
  public int Compare(object a,object b){
   int v=StringComparer.Ordinal.Compare(((ListViewItem)a).Text,((ListViewItem)b).Text);
   return ascending?v:-v;
  }
 }
}
"@
[System.Windows.Forms.Application]::EnableVisualStyles()
$form=New-Object ListSortDemo -ArgumentList $Rows
[System.Windows.Forms.Application]::Run($form)
