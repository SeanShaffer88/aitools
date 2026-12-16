# Offline Windows speech readback

Use this harness to transcribe short **synthetic test recordings** with the
local Windows recognizer. It reads a WAV file and prints candidate text and
confidence to stdout. It uses no microphone, network calls, audio playback,
or app control. Only run it on recordings you are allowed to inspect. The
transcript can contain any words in the recording; keep private test output
out of public logs.

## Build and try

Use Windows 11 x64 with .NET Framework 4, a local English (United States)
desktop recognizer, and, for the self-test, a local English synthesis voice.

~~~powershell
$dll = Get-ChildItem "$env:WINDIR\Microsoft.NET\assembly\GAC_MSIL\System.Speech" -Recurse -Filter System.Speech.dll |
    Select-Object -First 1 -ExpandProperty FullName
$source = (Resolve-Path .\harnesses\windows\speech-readback\SpeechReadback.cs).Path
$out = Join-Path ([IO.Path]::GetTempPath()) "SpeechReadback.exe"
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 "/out:$out" "/r:$dll" $source
if ($LASTEXITCODE -eq 0) { & $out --self-test }
~~~

The self-test creates a synthetic phrase in memory and requires recognition
of "Open a new folder". It then feeds a silent WAV and requires no recognized
phrase. Synthesized speech proves the readback path; it does not prove Narrator.

To inspect an existing test recording without competing input audio, convert
it to a short 16 kHz mono PCM WAV:

~~~powershell
ffmpeg -n -i .\guest-test.webm -t 20 -ar 16000 -ac 1 -c:a pcm_s16le .\guest-test.wav
& $out .\guest-test.wav
~~~

Exit 0 means readback completed, not that the transcript matched an
expectation. Exit 1 means initialization, decode, recognition, self-test,
or timeout failure. Exit 2 means bad arguments or an out-of-range input.
The harness caps inputs at 16 MiB and waits at most 45 seconds for each
recognition call. Use an external timeout for unattended runs.

## Verification limits

Keep the input audio, expected phrase, visible focus and originating app
separate in the evidence. A transcript can mishear a word or miss speech.
Prove that the real screen reader generated the recording with a known
positive control in the same bench. Compare the transcript and onset with
the requested action; distinguish unintelligible from silent. Do not file
a passing accessibility or release check solely because a WAV exists or
because the synthetic self-test passed.
