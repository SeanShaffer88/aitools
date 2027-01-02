[CmdletBinding()]
param([Parameter(Mandatory)][string]$Wave,[string]$Culture='en-US',[ValidateRange(1,64)][int]$MaxPhrases=24)
$ErrorActionPreference='Stop'
$source=Get-Item -LiteralPath $Wave
if($source.PSIsContainer -or $source.Extension -ine '.wav' -or $source.Length -lt 44 -or $source.Length -gt 4MB){throw 'Use a local WAV clip no larger than 4 MiB.'}
Add-Type -AssemblyName System.Speech
$choice=[System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()|Where-Object {$_.Culture.Name -eq $Culture}|Select-Object -First 1
if(!$choice){throw "No installed offline speech recognizer for $Culture."}
$engine=[System.Speech.Recognition.SpeechRecognitionEngine]::new($choice)
try {
 $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
 $engine.SetInputToWaveFile($source.FullName)
 $limit=[DateTime]::UtcNow.AddSeconds(120)
 $phrases=@(for($i=0;$i -lt $MaxPhrases -and [DateTime]::UtcNow -lt $limit;$i++){
  try {$result=$engine.Recognize([TimeSpan]::FromSeconds(5))}
  catch {
   if($_.Exception.InnerException -is [InvalidOperationException] -and $engine.AudioState -eq [System.Speech.Recognition.AudioState]::Stopped){break}
   throw
  }
  if(!$result){break}
  [ordered]@{text=$result.Text;confidence=[Math]::Round($result.Confidence,3)}
 })
 [ordered]@{culture=$Culture;inputSha256=(Get-FileHash -LiteralPath $source.FullName -Algorithm SHA256).Hash.ToLowerInvariant();phrases=$phrases;limits='Transcript aid only. A human must interpret or confirm what was actually audible.'}|ConvertTo-Json -Depth 4
} finally {$engine.Dispose()}

