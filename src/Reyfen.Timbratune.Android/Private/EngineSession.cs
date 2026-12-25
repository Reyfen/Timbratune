using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Json;

namespace Reyfen.Timbratune.WindowsEngine;

/// <summary>One session per take. Append can run on a capture thread. One consumer owns updates and finalization.</summary>
public sealed unsafe class EngineSession : SafeHandleZeroOrMinusOneIsInvalid, ILiveAnalysis
{
    const string Library = "libTimbratuneEngine.so";
    static readonly Lazy<bool> Authorization = new(() =>
    {
        var ctx = global::Android.App.Application.Context;
        int verified = VerifyAndroid(global::Java.Interop.JniEnvironment.EnvironmentPointer,ctx.Handle);
        GC.KeepAlive(ctx);
        return verified == 1 && Verify() == 1;
    });

    [DllImport(Library, EntryPoint = "tt_android_verify_host")]
    static extern int VerifyAndroid(nint env,nint context);

    public static bool VerifyHostExecutable() => Authorization.Value;

    [DllImport(Library, EntryPoint = "tt_verify_host_executable")]
    static extern int Verify();
    [DllImport(Library, EntryPoint = "tt_v1_open")]
    static extern nint Open(int rate);
    [DllImport(Library, EntryPoint = "tt_v1_open_pitch")]
    static extern nint OpenPitch(int rate);
    [DllImport(Library, EntryPoint = "tt_v1_close")]
    static extern void CloseNative(nint session);
    [DllImport(Library, EntryPoint = "tt_v1_append")]
    static extern int Append(EngineSession session, float* audio, int count);
    [DllImport(Library, EntryPoint = "tt_v1_align")]
    static extern int Align(EngineSession session, int count);
    [DllImport(Library, EntryPoint = "tt_v1_update")]
    static extern int Frame(EngineSession session, int flags, int length, delegate* unmanaged<nint,byte*,int,int> receive, nint context);
    [DllImport(Library, EntryPoint = "tt_v1_analyze")]
    static extern int Analyze(EngineSession session, char* path, double floor, int legacy, delegate* unmanaged<nint,byte*,int,int> receive,
        delegate* unmanaged<nint,double,void> report, nint context);
    [DllImport(Library, EntryPoint = "tt_v1_cancel")]
    static extern void Cancel(EngineSession session);

    public EngineSession(int sampleRate = 0, bool pitchOnly = false) : base(true)
    {
        if (!VerifyHostExecutable()) throw new UnauthorizedAccessException("This engine requires a signed Timbratune Android app.");
        if (pitchOnly)
        {
            try { SetHandle(OpenPitch(sampleRate)); }
            catch (EntryPointNotFoundException) { SetHandle(Open(sampleRate)); }
        }
        else SetHandle(Open(sampleRate));
        if (IsInvalid) throw new InvalidOperationException("Cannot create engine session.");
    }
    protected override bool ReleaseHandle() { CloseNative(handle); return true; }
    int samples;
    public int SampleCount => Volatile.Read(ref samples);
    public void AppendCaptured(ReadOnlySpan<float> block)
    {
        fixed (float* data = block)
        {
            int n = Append(this, data, block.Length);
            if (n < 0) throw new IOException("Live analysis could not accept this block.");
            Volatile.Write(ref samples, n);
        }
    }
    public int AlignedLength(int count)
    {
        int n = Align(this, count);
        return n is >= 0 && n <= count ? n : count;
    }

    sealed class Call(bool live, IProgress<double>? report = null)
    {
        public readonly bool Live = live;
        public readonly IProgress<double>? Progress = report;
        public Exception? Error;
        public AnalysisResult? Result;
        public LiveSnapshot? Snapshot;
    }
    [UnmanagedCallersOnly]
    static void Progress(nint context, double value)
    {
        var call = (Call)GCHandle.FromIntPtr(context).Target!;
        try { call.Progress?.Report(value); }
        catch (Exception ex) { call.Error = ex; }
    }
    [UnmanagedCallersOnly]
    static int Receive(nint context, byte* bytes, int length)
    {
        var call = (Call)GCHandle.FromIntPtr(context).Target!;
        try
        {
            if (length < 0) throw new InvalidOperationException(Encoding.UTF8.GetString(bytes, -length));
            var span = new ReadOnlySpan<byte>(bytes, length);
            if (call.Live) call.Snapshot = ReadFrame(span);
            else call.Result = InteropJson.ReadResult(span);
            return 0;
        }
        catch (Exception ex) { call.Error = ex; return -1; }
    }
    static T Take<T>(ref ReadOnlySpan<byte> data) where T:unmanaged
    {
        var item = MemoryMarshal.Read<T>(data);
        data = data[sizeof(T)..];
        return item;
    }
    static LiveSnapshot ReadFrame(ReadOnlySpan<byte> bytes)
    {
        double elapsed = Take<double>(ref bytes), origin = Take<double>(ref bytes);
        double pitch = Take<double>(ref bytes), peak = Take<double>(ref bytes);
        bool final = Take<byte>(ref bytes) != 0, unavailable = Take<byte>(ref bytes) != 0;
        var registry = MetricRegistry.Default;
        int n = Take<int>(ref bytes);
        if (n != registry.Metrics.Count) throw new InvalidDataException("Incompatible metric registry.");
        var lines = new IReadOnlyList<TimedValue>[n];
        for (int i = 0; i < n; i++)
        {
            int size = checked(Take<int>(ref bytes) * sizeof(TimedValue));
            lines[i] = MemoryMarshal.Cast<byte, TimedValue>(bytes[..size]).ToArray();
            bytes = bytes[size..];
        }
        var result = Take<byte>(ref bytes) != 0 ? InteropJson.ReadResult(bytes) : null;
        return new LiveSnapshot(elapsed, result, new LiveSeries(registry, lines), final)
        {
            Contour = result?.Detail ?? (bytes.IsEmpty ? null : InteropJson.ReadDetail(bytes)),
            WindowPitchHz = double.IsNaN(pitch) ? null : pitch, PeakDbfs = peak,
            SegmentStart = origin, WeightUnavailable = unavailable
        };
    }

    public LiveSnapshot Update(bool final = false, int? length = null, bool full = true)
    {
        var call = new Call(true);
        var pin = GCHandle.Alloc(call);
        try
        {
            int status = Frame(this, (final ? 1 : 0) | (full ? 2 : 0), length ?? -1, &Receive, GCHandle.ToIntPtr(pin));
            if (call.Error != null) throw call.Error;
            return status == 0 && call.Snapshot != null ? call.Snapshot : throw new InvalidDataException("Missing live response.");
        }
        finally { pin.Free(); }
    }

    public AnalysisResult AnalyzeFile(string path, double floor = 130, bool legacy = false, CancellationToken token = default,
        IProgress<double>? progress = null)
    {
        token.ThrowIfCancellationRequested();
        var call = new Call(false, progress);
        using var reg = token.Register(static state => Cancel((EngineSession)state!), this);
        var pin = GCHandle.Alloc(call);
        try
        {
            fixed (char* file = path)
            {
                int status = Analyze(this, file, floor, legacy ? 1 : 0, &Receive, &Progress, GCHandle.ToIntPtr(pin));
                if (status == -2) throw new OperationCanceledException(token);
                if (call.Error != null) throw call.Error;
                return status == 0 && call.Result != null ? call.Result : throw new InvalidDataException("Missing saved response.");
            }
        }
        finally { pin.Free(); }
    }
}
