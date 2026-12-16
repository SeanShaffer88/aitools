using System;
using System.IO;
using System.Linq;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Text;
using System.Threading;

static class SpeechReadback
{
    const long MaxBytes = 16L * 1024 * 1024;
    const string Fixture = "Open a new folder";

    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--help")
        {
            Console.WriteLine("SpeechReadback.EXE <test-audio.wav> | --self-test");
            return 0;
        }
        if (args.Length != 1) return 2;
        if (Environment.OSVersion.Platform != PlatformID.Win32NT || !Environment.Is64BitProcess) return 2;
        try
        {
            var recognizer = SpeechRecognitionEngine.InstalledRecognizers()
                .FirstOrDefault(x => x.Culture.Name == "en-US");
            if (recognizer == null) throw new InvalidOperationException("A local en-US recognizer is required.");
            Console.WriteLine("Recognizer: " + recognizer.Description);
            if (args[0] == "--self-test")
            {
                using (var audio = new MemoryStream())
                using (var voice = new SpeechSynthesizer())
                using (var silence = SilentWave())
                {
                    voice.SetOutputToWaveStream(audio);
                    voice.Speak(Fixture);
                    voice.SetOutputToNull();
                    audio.Position = 0;
                    string recognized = Recognize(recognizer.Id, audio);
                    if (recognized.IndexOf(Fixture, StringComparison.OrdinalIgnoreCase) < 0)
                        throw new InvalidOperationException("Known synthetic phrase was not recognized.");
                    if (Recognize(recognizer.Id, silence).Length != 0)
                        throw new InvalidOperationException("Silent control produced a transcript.");
                    Console.WriteLine("PASS: known phrase recognized; silence produced no phrase.");
                    return 0;
                }
            }
            if (!string.Equals(Path.GetExtension(args[0]), ".wav", StringComparison.OrdinalIgnoreCase))
                return 2;
            using (var input = new FileStream(args[0], FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (input.Length < 44 || input.Length > MaxBytes) return 2;
                if (Recognize(recognizer.Id, input).Length == 0)
                    Console.WriteLine("No phrase recognized. This is not a speech check pass.");
            }
            return 0;
        }
        catch (Exception e)
        {
            Console.Error.WriteLine("Readback could not finish: " + e.Message);
            return 1;
        }
    }

    static string Recognize(string id, Stream audio)
    {
        using (var engine = new SpeechRecognitionEngine(id))
        using (var done = new ManualResetEventSlim(false))
        {
            var words = new StringBuilder();
            engine.LoadGrammar(new DictationGrammar());
            engine.SetInputToWaveStream(audio);
            Exception error = null;
            engine.SpeechRecognized += delegate(object sender, SpeechRecognizedEventArgs e)
            {
                Console.WriteLine("{0:F2} {1}", e.Result.Confidence, e.Result.Text);
                words.AppendLine(e.Result.Text);
            };
            engine.RecognizeCompleted += delegate(object sender, RecognizeCompletedEventArgs e)
            {
                error = e.Error;
                done.Set();
            };
            engine.RecognizeAsync(RecognizeMode.Multiple);
            if (!done.Wait(TimeSpan.FromSeconds(45)))
            {
                engine.RecognizeAsyncCancel();
                if (!done.Wait(TimeSpan.FromSeconds(3)))
                    Environment.Exit(1);
                throw new TimeoutException("Recognition exceeded 45 seconds.");
            }
            if (error != null) throw error;
            return words.ToString();
        }
    }

    static MemoryStream SilentWave()
    {
        var wave = new MemoryStream();
        var data = new byte[32000]; // one second, mono PCM16 at 16 kHz
        using (var w = new BinaryWriter(wave, Encoding.ASCII, true))
        {
            w.Write(Encoding.ASCII.GetBytes("RIFF"));
            w.Write(36 + data.Length);
            w.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
            w.Write(16);
            w.Write((ushort)1);
            w.Write((ushort)1);
            w.Write(16000);
            w.Write(32000);
            w.Write((ushort)2);
            w.Write((ushort)16);
            w.Write(Encoding.ASCII.GetBytes("data"));
            w.Write(data.Length);
            w.Write(data);
        }
        wave.Position = 0;
        return wave;
    }
}
