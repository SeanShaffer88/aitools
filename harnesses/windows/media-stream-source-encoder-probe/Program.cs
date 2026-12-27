using System.Runtime.InteropServices.WindowsRuntime;
using System.Security.Cryptography;
using System.Text.Json;
using Windows.Media.Core;
using Windows.Media.MediaProperties;
using Windows.Media.Transcoding;

// Standalone synthetic media-type probe. No app, desktop, camera, audio,
// filesystem input, GPU capture APIs, or machine configuration changes.
internal static class Program
{
    private sealed record TestCase(string Name, int Width, int Height, int Fps, int Seconds, uint Bitrate);
    private static readonly TestCase[] Cases =
    {
        new("320x220-10fps", 320, 220, 10, 2, 1_000_000),
        new("640x360-15fps", 640, 360, 15, 3, 1_000_000),
        new("640x360-10fps", 640, 360, 10, 3, 1_000_000),
        new("320x224-10fps", 320, 224, 10, 2, 1_000_000)
    };

    public static async Task<int> Main(string[] args)
    {
        if (args.Length != 3 || args[0] is not ("hw" or "sw") ||
            Cases.SingleOrDefault(c => c.Name == args[1]) is not { } test)
        {
            Console.Error.WriteLine("Usage: MediaStreamSourceEncoderProbe <hw|sw> <320x220-10fps|640x360-15fps|640x360-10fps|320x224-10fps> <existing-empty-output-directory>");
            return 2;
        }
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 19041)) return 2;
        string directory = Path.GetFullPath(args[2]);
        if (!Directory.Exists(directory) || Directory.EnumerateFileSystemEntries(directory).Any() ||
            (File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0)
        {
            Console.Error.WriteLine("Choose a newly created, empty, non-reparse scratch directory.");
            return 2;
        }
        bool hw = args[0] == "hw";
        string staging = Path.Combine(directory, "synthetic.partial.mp4");
        string final = Path.Combine(directory, "synthetic.mp4");
        int total = checked(test.Fps * test.Seconds);
        int requests = 0, supplied = 0;
        string phase = "input-type";
        Exception? feedFailure = null;
        string? failureReason = null;
        uint? hresult = null;
        var gate = new object();
        using var budget = new CancellationTokenSource(TimeSpan.FromSeconds(30));
        try
        {
            // Match the application pixel path: packed top-down BGRA8,
            // explicit positive MF_MT_DEFAULT_STRIDE, H.264 MP4 video only.
            var input = VideoEncodingProperties.CreateUncompressed(MediaEncodingSubtypes.Bgra8, (uint)test.Width, (uint)test.Height);
            input.Properties[new Guid("644b4e48-1e02-4516-b0eb-c01ca9d49ac6")] = checked((uint)test.Width * 4);
            input.FrameRate.Numerator = (uint)test.Fps;
            input.FrameRate.Denominator = 1;
            phase = "output-type";
            var output = VideoEncodingProperties.CreateH264();
            output.Width = (uint)test.Width;
            output.Height = (uint)test.Height;
            output.FrameRate.Numerator = (uint)test.Fps;
            output.FrameRate.Denominator = 1;
            output.Bitrate = test.Bitrate;
            phase = "stream-descriptor";
            var source = new MediaStreamSource(new VideoStreamDescriptor(input)) { BufferTime = TimeSpan.Zero };
            void Supply(MediaStreamSource sender, MediaStreamSourceSampleRequestedEventArgs e)
            {
                lock (gate)
                {
                    requests++;
                    try
                    {
                        if (supplied == total || feedFailure is not null)
                        {
                            e.Request.Sample = null;
                            return;
                        }
                        // New immutable bytes per request. No buffer reuse or
                        // dependency on display frame delivery/timing.
                        byte[] pixels = MakeFrame(test, supplied);
                        long start = supplied * TimeSpan.TicksPerSecond / test.Fps;
                        long end = (supplied + 1) * TimeSpan.TicksPerSecond / test.Fps;
                        var sample = MediaStreamSample.CreateFromBuffer(pixels.AsBuffer(), TimeSpan.FromTicks(start));
                        sample.Duration = TimeSpan.FromTicks(end - start);
                        e.Request.Sample = sample;
                        supplied++;
                    }
                    catch (Exception ex)
                    {
                        feedFailure = ex;
                        try { e.Request.Sample = null; } catch { /* Report the original feed failure. */ }
                    }
                }
            }
            source.SampleRequested += Supply;
            try
            {
                phase = "encoding-profile";
                var profile = MediaEncodingProfile.CreateMp4(VideoEncodingQuality.HD1080p);
                profile.Video = output;
                profile.Audio = null;
                phase = "transcoder-construction";
                var transcoder = new MediaTranscoder { HardwareAccelerationEnabled = hw };
                phase = "output-staging";
                using (var stream = new FileStream(staging, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None))
                using (var random = stream.AsRandomAccessStream())
                {
                    phase = "prepare-transcode";
                    var prep = await transcoder.PrepareMediaStreamSourceTranscodeAsync(source, random, profile).AsTask(budget.Token);
                    phase = "can-transcode";
                    if (!prep.CanTranscode)
                    {
                        failureReason = prep.FailureReason.ToString();
                        throw new InvalidOperationException("Transcode was rejected.");
                    }
                    phase = "transcode";
                    await prep.TranscodeAsync().AsTask(budget.Token);
                }
                phase = "verify-feed";
                lock (gate)
                {
                    if (feedFailure is not null) throw feedFailure;
                    if (supplied != total) throw new InvalidOperationException("Expected samples were not supplied.");
                }
                phase = "verify-output";
                if (new FileInfo(staging).Length == 0) throw new InvalidDataException("Empty output.");
                phase = "publish-synthetic-output";
                File.Move(staging, final, overwrite: false);
                phase = "completed";
            }
            finally { source.SampleRequested -= Supply; }
        }
        catch (Exception ex)
        {
            hresult = unchecked((uint)ex.HResult);
            failureReason ??= ex.GetType().Name;
        }
        // Do not inspect or publish arbitrary inputs. This output is synthetic.
        // Keep a failed owned partial file for explicit examination, never rename it.
        bool complete = phase == "completed";
        string? sha = null;
        long bytes = 0;
        if (complete)
        {
            using var file = File.OpenRead(final);
            bytes = file.Length;
            sha = Convert.ToHexString(SHA256.HashData(file));
        }
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            test.Name, test.Width, test.Height, test.Fps, test.Seconds, test.Bitrate,
            Input = "BGRA8", Output = "H264", Stride = test.Width * 4,
            HardwareRequested = hw, Audio = false, Phase = phase,
            HResult = hresult is null ? null : $"0x{hresult:X8}", Failure = failureReason,
            Requests = requests, Supplied = supplied, Expected = total,
            Complete = complete, Bytes = bytes, Sha256 = sha,
            PartialExists = File.Exists(staging), NeedsIndependentDecode = complete
        }, new JsonSerializerOptions { WriteIndented = true }));
        return complete ? 0 : 1;
    }

    private static byte[] MakeFrame(TestCase test, int index)
    {
        byte[] bytes = new byte[checked(test.Width * test.Height * 4)];
        for (int y = 0; y < test.Height; y++)
        for (int x = 0; x < test.Width; x++)
        {
            // Same asymmetric RGB quadrants as the reviewed orientation card.
            (byte r, byte g, byte b) = (y < test.Height / 2, x < test.Width / 2) switch
            {
                (true, true) => ((byte)32, (byte)76, (byte)146),
                (true, false) => ((byte)174, (byte)40, (byte)48),
                (false, true) => ((byte)150, (byte)114, (byte)0),
                _ => ((byte)18, (byte)101, (byte)61)
            };
            // Marker alternates every frame without ever reading a real screen.
            if (Math.Abs(x - test.Width / 2) < 8 && Math.Abs(y - test.Height / 2) < 8)
                r = g = b = (byte)(index % 2 == 0 ? 240 : 16);
            int i = (y * test.Width + x) * 4;
            bytes[i] = b; bytes[i + 1] = g; bytes[i + 2] = r; bytes[i + 3] = 255;
        }
        return bytes;
    }
}
