# Check a recorded Windows screen-reader test

Use this local tool to confirm that a short WAV recording contains intelligible speech. It uses the Windows Desktop speech recognizer and reads only the named WAV file. It does not record from the microphone, send audio over the network, or certify accessibility.

## Run it

Use Windows PowerShell 5.1 and an installed desktop speech recognizer. Save a short WAV clip from the test session; 16 kHz mono PCM works well. The script accepts WAV files up to 4 MiB.

```powershell
powershell.exe -NoProfile -File tools/testing/Read-AccessibilityAudio.ps1 -Wave .\synthetic-reader.wav -Culture en-US
```

Use the SHA-256 to identify the input. Check the phrases and per-phrase confidence values against the screenshot and screen reader's own history. Have a person listen if a timing conflict or critical result remains ambiguous. The recognizer can mishear even clear speech. Never mark physical input, spoken timing, or actual output as passed from a transcript alone.

## Synthetic example

In an empty folder, Windows PowerShell can create a synthetic test clip without recording a microphone:

```powershell
Add-Type -AssemblyName System.Speech
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $s.SetOutputToWaveFile((Join-Path $PWD 'synthetic-reader.wav'))
    $s.Speak('Search actions. One item done. Copied to the clipboard.')
} finally {
    $s.Dispose()
}
```

The Windows smoke test returned a matching SHA-256 and three speech segments for this clip; it did not transcribe every word correctly.

