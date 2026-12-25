using Avalonia;
using Avalonia.Input;
using Reyfen.Timbratune.Features.Import;
using Reyfen.Timbratune.Features.TakeActions;
using Reyfen.Timbratune.Features.PitchMatch;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Headless;
using Avalonia.Media.Imaging;
using Avalonia.VisualTree;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.App;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Shell;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shared.State;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Features.TakeLibrary;
using Reyfen.Timbratune.Features.Read;
using Reyfen.Timbratune.Controls;

// Never open a hardware microphone, touch a production folder or put a window on the desktop.
internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        var wav = Environment.GetEnvironmentVariable(FileReplayRecorder.EnvVar);
        var root = Environment.GetEnvironmentVariable(DataPaths.DataDirEnvVar);
        if (!File.Exists(wav) || string.IsNullOrEmpty(root) || Directory.Exists(root))
            throw new ArgumentException("Supply TIMBRATUNE_FAKE_MIC and a new TIMBRATUNE_DATA_DIR.");
        Directory.CreateDirectory(root);
        var services = new ServiceCollection();
        services.AddTimbratune();
        services.AddSingleton(new DataPaths(Path.Combine(root,"data")));
        services.AddSingleton<IPlatformInfo>(new PlatformInfo());
        services.AddSingleton<IAudioRecorder>(new FileReplayRecorder(wav));
#if PRACTICE_NATIVE
        services.AddSingleton<IAnalysisEngine>(_ => new Reyfen.Timbratune.Desktop.WindowsAnalysis());
#endif
        var output = new NoPlayer();
        services.AddSingleton<IAudioPlayer>(output);
        var permission = new TestPermission();
        services.AddSingleton<IPermissions>(permission);
        var share = new InspectShare();
        services.AddSingleton<IFileSharer>(share);
        using var provider = services.BuildServiceProvider();
        var store = provider.GetRequiredService<RecordingStore>();
#if PRACTICE_NATIVE
        if (!provider.GetRequiredService<IAnalysisEngine>().IsAvailable) throw new Exception("Test host verification failed");
#endif
        var result = provider.GetRequiredService<IAnalysisEngine>().AnalyzeAsync(wav).GetAwaiter().GetResult();
        if (args.Contains("pitchstats"))
            CompareTrace(provider, args.Where(a=>a.EndsWith(".wav",StringComparison.OrdinalIgnoreCase)).DefaultIfEmpty(wav));
        var originalSpeech = result.Detail.Speech;
        foreach (var name in new[] { "After the rain", "A small favor", "The early train", "A name " + new string('w',67), "Morning", "Reading", "Relaxed", "A small favor", "👱‍♀️ Sally Brown from ‘You’re A Good Man, Charlie Brown’ " + new string('w',40) })
        {
            var take = result.Metrics;
            take.Label = name;
            take.Weight = new Weight { Score = 3.12, Estimator = "fixture" };
            // One legacy take has no speech summary. Another has no compatible weight.
            result.Detail.Speech = name=="After the rain" ? null : originalSpeech ?? new SpeechSummary();
            if (name=="Morning") { take.Weight = null; result.Detail.Speech = null; }
            if (result.Detail.Speech != null)
            {
                foreach (var (key,v) in new[] { ("size",17.2), ("pitch",156.4), ("pitch_sd",9.28), ("perceived_weight",3.12) })
                    result.Detail.Speech.Ranges[key] = new Quartiles(v-.5,v,v+.25,100);
            }
            store.Add(take,result.Detail,wav,result.Series);
        }
        var app = AppBuilder.Configure(() => new TimbratuneApp(provider))
            .UseSkia().UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false })
            .WithInterFont().LogToTrace();
        int exit = 1;
        var life = new ClassicDesktopStyleApplicationLifetime();
        app.SetupWithLifetime(life);
        var window = life.MainWindow!;
        window.ShowActivated = window.ShowInTaskbar = false;
        window.MinWidth = window.MinHeight = 250;
        window.Width = 402; window.Height = 726;
        window.Opened += async (_, _) =>
        {
            try
            {
                var vm = provider.GetRequiredService<ShellViewModel>();
                if (args.Contains("menus"))
                {
                    var mic = vm.Record.Microphone;
                    mic.Options.Add(new(null,"System default"));
                    mic.Options.Add(new("USB","USB microphone with a very long device name"));
                    mic.Selected = mic.Options[0];
                    mic.IsVisible = true;
                    foreach (var (w,h) in new[]{(393, 770), (1152,648), (320,560), (844,335)})
                    foreach (var dark in new[]{true,false})
                    {
                        Application.Current!.RequestedThemeVariant = dark ? Avalonia.Styling.ThemeVariant.Dark : Avalonia.Styling.ThemeVariant.Light;
                        var prefix = $"{w}-{(dark?"dark":"light")}";
                        var host = new Window { Width=w,Height=h,ShowActivated=false,ShowInTaskbar=false };
                        host.Show();
                        int menus = 0;
                        foreach (var page in new Control[] {
                            new SettingsView {DataContext=vm},
                            new TakeCardsView {DataContext=vm.Library},
                            new ReviewView {DataContext=new Review(vm.Overlays,"Share","Choose format",true,_=>Task.CompletedTask)},
                            new Reyfen.Timbratune.Features.LiveMonitor.LiveWindowPickerView {DataContext=vm.LiveMonitor}
                        })
                        {
                            host.Content=page;
                            await Task.Delay(150);
                            foreach(var box in page.GetVisualDescendants().OfType<ComboBox>().Where(b=>b.IsEffectivelyVisible).ToArray())
                            {
                                string name=Avalonia.Automation.AutomationProperties.GetName(box)!.Replace(" ","-");
                                box.BringIntoView();
                                await Task.Delay(40);
                                box.IsDropDownOpen=true;
                                await Task.Delay(130);
                                var rows=box.GetRealizedContainers().OfType<ComboBoxItem>().ToArray();
                                if(rows.Length==0)throw new Exception("No menu items for "+name);
                                var menu=rows[0].GetVisualAncestors().OfType<Border>().First(b=>b.Name=="PopupBorder");
                                menus++;
                                if (!box.Classes.Contains("compact") && Math.Abs(menu.Bounds.Width-box.Bounds.Width)>1)
                                    throw new Exception($"Popup width differs for {name}");
                                using var png=new RenderTargetBitmap(new PixelSize((int)menu.Bounds.Width,(int)menu.Bounds.Height));
                                png.Render(menu);png.Save(Path.Combine(root,prefix+"-"+name+".png"),new PngBitmapEncoderOptions());
                                Console.WriteLine($"{prefix} {name} field={box.Bounds.Size} popup={menu.Bounds.Size} count={rows.Length}/{box.ItemCount}");
                                foreach(var row in rows)
                                {
                                    foreach(var text in row.GetVisualDescendants().OfType<TextBlock>().Where(b=>b.IsEffectivelyVisible))
                                    {
                                        var y=text.TranslatePoint(new Point(0,text.Bounds.Height/2),row)!.Value.Y-row.Bounds.Height/2;
                                        if (Math.Abs(y)>1 || text.Bounds.Height>text.TextLayout.Height+1.5)
                                            throw new Exception($"Uncentered {name} item {text.Text}");
                                        if (row.IsSelected && (text.Foreground is not Avalonia.Media.ISolidColorBrush ink ||
                                            ink.Color != Avalonia.Media.Color.Parse("#140C1D")))
                                            throw new Exception($"Selected row contrast for {name}");
                                        Console.WriteLine($"  {text.Text} center={y:F1} selected={row.IsSelected} color={text.Foreground} size={text.Bounds.Size}");
                                    }
                                }
                                box.IsDropDownOpen=false;
                                await Task.Delay(30);
                            }
                        }
                        if (menus != 6) throw new Exception($"Expected six dropdowns, found {menus}");
                        host.Close();
                    }
                    exit=0;
                    return;
                }

                async Task Shot(string name, int ms = 130)
                {
                    await Task.Delay(ms);
                    var rootView = (Visual)window.Content!;
                    using var image = new RenderTargetBitmap(new PixelSize((int)rootView.Bounds.Width,(int)rootView.Bounds.Height));
                    image.Render(rootView);
                    image.Save(Path.Combine(root,name + ".png"), new PngBitmapEncoderOptions());
                    Console.WriteLine($"{name} {rootView.Bounds}");
                }
                async Task ClickAll(bool? expected)
                {
                    var all = window.GetVisualDescendants().OfType<AllCheckBox>().Single(c=>c.IsEffectivelyVisible);
                    if (all.IsChecked != expected) throw new Exception("Unexpected All checkbox state");
                    var position = all.TranslatePoint(new Point(18,19),window)!.Value;
                    window.MouseDown(position,MouseButton.Left);
                    window.MouseUp(position,MouseButton.Left);
                    await Task.Delay(100);
                }
                await Task.Delay(350);
                foreach (var (width,height) in new[] { (402,726), (1152,648), (320,560), (360,740), (430,850), (844,390), (1337,670), (1550,860) })
                {
                    window.Width = width; window.Height = height;
                    foreach (var dark in new[] { false, true })
                    {
                        Application.Current!.RequestedThemeVariant = dark ? Avalonia.Styling.ThemeVariant.Dark : Avalonia.Styling.ThemeVariant.Light;
                        var n = $"{width}-{(dark ? "dark" : "bright")}-";
                        await Shot(n+"analysis");
                        var view = window.GetVisualDescendants().OfType<ShellView>().First();
                        var picker = view.GetVisualDescendants().OfType<TakeSwitcherView>().First();
                        if (picker.Bounds.Height > 56) throw new Exception($"Switcher exceeds two lanes {picker.Bounds}");
                        vm.Overlays.Push(new SettingsPage());
                        await Shot(n+"settings");
                        vm.Library.Open();
                        for (int i=0;i<3;i++)
                        {
                            vm.Library.Density = i;
                            await Shot(n+"saved"+i,200);
                            var headings = window.GetVisualDescendants().OfType<TextBlock>()
                                .Where(t => t.Name=="TakeHeading" && t.IsEffectivelyVisible && t.Bounds.Width>0).ToArray();
                            if (headings.Length==0 || headings.Any(t=>t.Bounds.Height!=24 || t.TextLayout.TextLines.Count!=1))
                                throw new Exception("Wrapped or missing heading " + n + i);
                            if (window.GetVisualDescendants().OfType<AllCheckBox>().Any(c=>c.IsEffectivelyVisible))
                                throw new Exception("All appeared before selection");
                        }
                        vm.Library.Density = 0;
                        vm.Library.Toggle(9);
                        vm.Library.Toggle(8);
                        await Shot(n+"select");
                        vm.Library.DeleteCommand.Execute(null);
                        await Shot(n+"delete");
                        vm.Navigation.Back(); vm.Navigation.Back(); vm.Navigation.Back(); vm.Navigation.Back();
                        vm.Navigation.Visit(Destination.Pitch);
                        await Shot(n+"pitch",350);
                        if (height >= 850)
                        {
                            var plot = view.GetVisualDescendants().OfType<PitchTrace>().Single();
                            var keyboard = view.GetVisualDescendants().OfType<Grid>().Single(c => c.Name == "KeyboardPane");
                            var plotBottom = plot.TranslatePoint(new Point(0,plot.Bounds.Height), window)!.Value.Y;
                            var gap = keyboard.TranslatePoint(default, window)!.Value.Y - plotBottom;
                            if (plot.Bounds.Height <= 222 || gap < 0 || gap > 6)
                                throw new Exception($"Plot failed to fill space {plot.Bounds} gap {gap}");
                        }
                        if (width == 844 && height == 390)
                        {
                            var trace = view.GetVisualDescendants().OfType<PitchTrace>().Single();
                            var keys = view.GetVisualDescendants().OfType<Grid>().Single(c => c.Name == "Pads");
                            var graphOrigin = trace.TranslatePoint(default, window)!.Value;
                            var keysOrigin = keys.TranslatePoint(default, window)!.Value;
                            if (graphOrigin.X + trace.Bounds.Width > keysOrigin.X || keysOrigin.Y < 0 ||
                                keysOrigin.Y + keys.Bounds.Height > window.Bounds.Height - 64)
                                throw new Exception("Landscape keyboard or graph out of view");
                        }
                        vm.Pitch.RangeCommand.Execute(null);
                        await Shot(n+"ranges");
                        vm.Navigation.Back();
                        vm.Navigation.Visit(Destination.Read);
                        await Shot(n+"read");
                        vm.Reader.Sizing = true;
                        await Shot(n+"size");
                        vm.Reader.Sizing = false;
                        vm.Reader.TextsCommand.Execute(null);
                        await Shot(n+"texts");
                        vm.Navigation.Back();
                        vm.Reader.EditCommand.Execute(null);
                        await Shot(n+"edit");
                        vm.Navigation.Back();
                        vm.Navigation.Visit(Destination.Analysis);
                    }
                    if (args.Contains("quick")) break;
                }
                if (args.Contains("widths"))
                {
                    foreach (var w in new[] {623,624,844,919,920,1152,1550,402})
                    {
                        window.Width=w;
                        window.Height=w==844 ? 390 : 648;
                        vm.ThemeIndex=2;
                        await Shot("header-"+w,220);
                        var controls = window.GetVisualDescendants().OfType<Control>().ToList();
                        var name = controls.Single(c=>c.Name=="NameField");
                        var record = controls.Single(c=>c.Name=="RecordTake");
                        var import = controls.OfType<Button>().Single(c=>Avalonia.Automation.AutomationProperties.GetName(c)=="Import");
                        var inline = name.TranslatePoint(default,window)!.Value.Y==record.TranslatePoint(default,window)!.Value.Y;
                        Console.WriteLine($"w{w} inline {inline} name {name.Bounds} record {record.Bounds} import {import.Bounds}");
                        if (new[] {name,record,import}.Any(c=>c.Bounds.Height!=34) || name.Bounds.Width>(inline ? 412 : 560) ||
                            inline != (w>=624) || Math.Abs(record.Bounds.Width-2*import.Bounds.Width)>1)
                            throw new Exception("Recording panel layout " + w);
                    }
                }
                if (args.Contains("exercise"))
                {
                    window.Width=320; window.Height=560;
                    vm.ThemeIndex = 2;
                    vm.Overlays.Push(new SettingsPage());
                    await Shot("small-settings");
                    var picker = window.GetVisualDescendants().OfType<ComboBox>().Single(b =>
                        Avalonia.Automation.AutomationProperties.GetName(b) == "Pitch match tone");
                    var toneSettings = provider.GetRequiredService<Reyfen.Timbratune.Core.Storage.Settings.ISettings>();
                    if (picker.SelectedIndex != 0 || picker.ItemCount != 4 ||
                        toneSettings.Get(PitchMatchViewModel.ToneKey) != (int)ReferenceTone.Wooo ||
                        !picker.Items.OfType<ComboBoxItem>().Select(item => item.Content?.ToString())
                            .SequenceEqual(new[] { "Wooo vowel", "Ahhh vowel", "Blended buzz", "Bright buzz" }))
                        throw new Exception("Tone order or default");
                    var expectedTones = new[] { ReferenceTone.Wooo, ReferenceTone.Ah, ReferenceTone.BlendedBuzz, ReferenceTone.BrightBuzz };
                    foreach (var choice in new[] { 1, 2, 3, 0 })
                    {
                        picker.SelectedIndex = choice;
                        await Task.Delay(60);
                        if (vm.Pitch.ToneIndex != choice || toneSettings.Get(PitchMatchViewModel.ToneKey) != (int)expectedTones[choice])
                            throw new Exception("Tone preference");
                    }
                    Console.WriteLine("Passed tone selector default and all device settings");
                    var menu = window.GetVisualDescendants().OfType<ComboBox>().Single(b =>
                        Avalonia.Automation.AutomationProperties.GetName(b) == "Theme");
                    menu.Focus();
                    menu.IsDropDownOpen = true;
                    await Task.Delay(140);
                    if (!menu.IsDropDownOpen || menu.SelectedIndex != 2) throw new Exception("Open theme selector");
                    window.KeyPressQwerty(PhysicalKey.Escape, RawInputModifiers.None);
                    window.KeyReleaseQwerty(PhysicalKey.Escape, RawInputModifiers.None);
                    await Task.Delay(100);
                    if (menu.IsDropDownOpen || vm.Overlays.Top is not SettingsPage || vm.ThemeIndex != 2)
                        throw new Exception("Escape should only close the theme selector");
                    Console.WriteLine("Passed theme popup Escape");
                    window.Width=1152; window.Height=648;
                    vm.Library.Open();
                    // The resized library may need several frames to realize the card.
                    for (int attempt=0; attempt<50; attempt++)
                    {
                        await Task.Delay(60);
                        if (window.GetVisualDescendants().OfType<SavedCard>().Any(c =>
                            c.DataContext is TakeCardViewModel { Id: 8 } && c.Bounds.Width>0)) break;
                    }
                    var current = vm.Library.ActiveId;
                    var inactive = window.GetVisualDescendants().OfType<SavedCard>()
                        .First(c=>((TakeCardViewModel)c.DataContext!).Id==8);
                    var wave = inactive.GetVisualDescendants().OfType<WaveformView>().Single();
                    var audioCard = (TakeCardViewModel)inactive.DataContext!;
                    Point SeekPoint(double fraction, double y) =>
                        wave.TranslatePoint(new Point(fraction*wave.Bounds.Width,y),window)!.Value;
                    void CheckSeek(double fraction, bool playing)
                    {
                        if (vm.Overlays.Top!=vm.Library || vm.Library.ActiveId!=current || vm.Library.Selecting ||
                            output.CurrentPath!=audioCard.AudioPath || output.IsPlaying!=playing ||
                            Math.Abs(output.Position.TotalSeconds-10*fraction)>.06)
                            throw new Exception($"Waveform seek at {fraction} opened the take or missed, position {output.Position}");
                    }
                    // Hit the empty space above and below the bars on an inactive take.
                    foreach (var (fraction,y) in new[]{(.01,2),(.51,42),(.995,1),(.26,22)})
                    {
                        var hit=SeekPoint(fraction,y);
                        window.MouseDown(hit,MouseButton.Left);
                        window.MouseUp(hit,MouseButton.Left);
                        CheckSeek(fraction,true);
                    }
                    audioCard.PlayPauseCommand.Execute(null);
                    window.MouseDown(SeekPoint(.22,3),MouseButton.Left);
                    window.MouseMove(SeekPoint(.82,41));
                    window.MouseUp(SeekPoint(.82,41),MouseButton.Left);
                    CheckSeek(.82,false);
                    var gutter = SeekPoint(0,20) - new Vector(3,0);
                    window.MouseDown(gutter,MouseButton.Left);
                    window.MouseUp(gutter,MouseButton.Left);
                    CheckSeek(.82,false);
                    await Shot("seek-paused");
                    Console.WriteLine("Passed waveform edges, bar gaps, paused drag and player gutter");
                    window.Width=320; window.Height=560;
                    await Shot("small-full");
                    var first = window.GetVisualDescendants().OfType<SavedCard>().First(c => ((TakeCardViewModel)c.DataContext!).Id==9);
                    var body = first.GetVisualDescendants().OfType<MeasurementGrid>().Single();
                    var point = body.TranslatePoint(new Point(42,40),window)!.Value;
                    window.MouseDown(point, MouseButton.Left);
                    window.MouseMove(point + new Vector(15,2));
                    await Task.Delay(540);
                    window.MouseUp(point + new Vector(15,2), MouseButton.Left);
                    if (vm.Library.Selecting || vm.Overlays.Top != vm.Library) throw new Exception("Drag selected or opened a card");
                    window.MouseDown(point, MouseButton.Left);
                    await Task.Delay(550);
                    window.MouseUp(point, MouseButton.Left);
                    await Shot("small-selected");
                    if (!vm.Library.Items.First().Checked || body.TranslatePoint(new Point(42,40),window)!=point)
                        throw new Exception("Hold or stationary geometry failed");
                    await ClickAll(null);
                    await Shot("all-takes");
                    if (vm.Library.Items.Count(c=>c.Checked)!=9 || body.TranslatePoint(new Point(42,40),window)!=point)
                        throw new Exception("Select all must include offscreen takes and keep card position");
                    await ClickAll(true);
                    if (vm.Library.Selecting || vm.Library.Items.Any(c=>c.Checked)) throw new Exception("Clear all takes");
                    vm.Library.Toggle(9);
                    vm.Library.Density = 1;
                    vm.Library.Density = 2;
                    await Shot("small-mini");
                    vm.Library.Toggle(8);
                    if (vm.Library.Items.Count(c=>c.Checked)!=2) throw new Exception("Selection lost after density change");
                    foreach(int mode in new[]{0,1})
                    {
                        vm.Library.ShareCommand.Execute(null);
                        var review=(Review)vm.Overlays.Top!;
                        review.Format = mode;
                        await Shot("share"+mode);
                        await review.ConfirmCommand.ExecuteAsync(null);
                        if (review.Error!=null || share.Exported.Count!=2 ||
                            share.Exported.Any(f=>!f.EndsWith(mode==0?".wav":".tmbr")))
                            throw new Exception("Batch export " + review.Error);
                    }
                    if (share.Archive == null) throw new Exception("Archive not produced");
                    var imported = await provider.GetRequiredService<ImportManager>().ImportPickedAsync(
                        new PickedFile("roundtrip.tmbr",()=>Task.FromResult<Stream>(new MemoryStream(share.Archive))),new Progress<double>());
                    if (imported.Id<=9 || string.IsNullOrEmpty(imported.Label)) throw new Exception("Archive did not round-trip");
                    await provider.GetRequiredService<ITakeCatalog>().ReloadAsync();
                    await provider.GetRequiredService<ITakeBatch>().DeleteAsync([imported.Id]);
                    vm.Library.DeleteCommand.Execute(null);
                    vm.Navigation.Back();
                    if (vm.Library.Items.Count!=9 || !vm.Library.Selecting) throw new Exception("Cancel changed selection");
                    vm.Navigation.Back();
                    vm.Library.Density=0;
                    var card=vm.Library.Items.First();
                    card.PlayPauseCommand.Execute(null);
                    card.SeekCommand.Execute(.6);
                    card.PlayPauseCommand.Execute(null);
                    card.SeekCommand.Execute(.3);
                    if (output.IsPlaying || Math.Abs(output.Position.TotalSeconds-3)>.02) throw new Exception("Paused seek");
                    vm.Library.Items[1].SeekCommand.Execute(.5);
                    if (!output.IsPlaying || output.CurrentPath==card.AudioPath) throw new Exception("Switch playback");
                    vm.Library.Density=1;
                    if (output.IsPlaying) throw new Exception("Invisible player");
                    vm.Library.Density=0;
                    card.StartRenameCommand.Execute(null);
                    var edit=(TakeDialogViewModel)vm.Overlays.Top!;
                    edit.RenameText = "  Midnight sky  ";
                    await edit.ConfirmRenameCommand.ExecuteAsync(null);
                    if (vm.Library.Items.First().Label!="Midnight sky") throw new Exception("Rename");
                    vm.Library.Tap(vm.Library.Items.Last());
                    await Shot("oldest",280);
                    if (vm.Library.ActiveId!=1 || vm.Overlays.IsOpen) throw new Exception("Open oldest");
                    var legacy = vm.Library.Items.Last();
                    legacy.Show(true);
                    await Task.Delay(280);
                    var analysis = vm.Details.Active!.PrimaryStats.Select(c=>c.Value).ToArray();
                    if (!analysis.SequenceEqual(legacy.Readings))
                        throw new Exception($"Saved vs Analysis {string.Join(",",legacy.Readings)} vs {string.Join(",",analysis)}");
                    legacy.Show(false);
                    permission.Granted = false;
                    vm.Navigation.Visit(Destination.Pitch);
                    await Task.Delay(150);
                    if (vm.Pitch.Status!="Microphone access denied") throw new Exception("Missing permission error");
                    vm.Navigation.Visit(Destination.Read);
                    await vm.Reader.CaptureCommand.ExecuteAsync(null);
                    if (vm.IsLive || vm.Reader.Saved!=null || vm.Library.Items.Count!=9) throw new Exception("Denied save");
                    vm.Record.RetryCommand.Execute(null);
                    permission.Granted = true;
                    vm.Navigation.Visit(Destination.Pitch);
                    await Shot("small-pitch",850);
                    var key = window.GetVisualDescendants().OfType<Button>().Single(b=>b.Tag is 55);
                    var note = key.TranslatePoint(new Point(10,10),window)!.Value;
                    window.MouseDown(note,MouseButton.Left);
                    // Wait for the analysis clock to advance past the pre-hold speech.
                    double beforeHold = vm.Pitch.Time;
                    for (int attempt=0; attempt<30 && vm.Pitch.Time < beforeHold+.2; attempt++)
                        await Task.Delay(50);
                    await Shot("held",260);
                    if (output.LastTone != ReferenceTone.Wooo) throw new Exception("Default reference tone");
                    if (!vm.Pitch.Held || vm.Pitch.Detected!="G3" || Math.Abs(output.Reference-196)>.1 ||
                        vm.Pitch.Trace.Any(p=>p.T > vm.Pitch.Time-.12 && double.IsFinite(p.Value))) throw new Exception("Reference excluded");
                    window.MouseUp(note,MouseButton.Left);
                    await Shot("voice",1300);
                    if (vm.Pitch.Held || output.Reference!=0 || !vm.Pitch.Trace.Any(p=>double.IsFinite(p.Value))) throw new Exception("Pitch resumption");
                    foreach(var layout in PitchMatchViewModel.Layouts)
                    {
                        vm.Pitch.RangeCommand.Execute(null);
                        vm.Pitch.Choose(layout);
                        await Shot("pads-"+layout.Low,90);
                        if (vm.Pitch.Target<layout.Low || vm.Pitch.Target>layout.High) throw new Exception("Target");
                    }
                    foreach (var tone in new[] { ReferenceTone.Ah, ReferenceTone.BlendedBuzz, ReferenceTone.BrightBuzz, ReferenceTone.Wooo })
                    {
                        vm.Pitch.ToneIndex = Array.IndexOf(expectedTones, tone);
                        vm.Pitch.ToneIndex = -1;
                        vm.Pitch.Hold(52);
                        await Task.Delay(150);
                        if (output.LastTone != tone) throw new Exception("Reference tone selection");
                        vm.Pitch.Release();
                    }
                    vm.Pitch.Hold(52);
                    vm.Navigation.Visit(Destination.Read);
                    await Task.Delay(130);
                    if (output.Reference!=0 || vm.Pitch.Active || vm.Library.Items.Count!=9) throw new Exception("Exit pitch");
                    var reader = vm.Reader;
                    var original=reader.Current!;
                    reader.EditCommand.Execute(null);
                    var editor=(EditorViewModel)vm.Overlays.Top!;
                    editor.Title = " ";
                    await editor.SaveCommand.ExecuteAsync(null);
                    if (editor.Error==null || reader.Current!=original) throw new Exception("Empty title");
                    editor.Title="Words 🌷";
                    editor.Body=string.Join("\n\n",Enumerable.Repeat("Été & 風 · still reading aloud.",25));
                    await editor.SaveCommand.ExecuteAsync(null);
                    await reader.LoadAsync();
                    if (reader.Personal.Count!=1 || reader.Current?.Title!=editor.Title || !reader.Presets.Contains(original))
                        throw new Exception("Save a copy");
                    var readingScroll = window.GetVisualDescendants().OfType<ScrollViewer>().Single(v=>v.Name=="Scroll" && v.IsEffectivelyVisible);
                    await Task.Delay(140);
                    readingScroll.Offset=new Vector(0,325);
                    await Task.Delay(120);
                    reader.Sizing = true;
                    await Task.Delay(150);
                    var slider = window.GetVisualDescendants().OfType<Slider>().Single(c=>c.Name=="Scale");
                    var largest = slider.TranslatePoint(new Point(slider.Bounds.Width-5,22),window)!.Value;
                    window.MouseDown(largest,MouseButton.Left);
                    window.MouseUp(largest,MouseButton.Left);
                    await Task.Delay(120);
                    if (reader.Step!=6) throw new Exception("Slider missed endpoint " + reader.Step);
                    reader.Sizing = false;
                    await Shot("large-type");
                    if (readingScroll.Offset.Y < 150) throw new Exception("Lost reading anchor");
                    reader.Step=2;
                    // Files saved before presets were protected can contain a list of hidden IDs.
                    var manager = provider.GetRequiredService<ReadingManager>();
                    var legacyBook = await manager.LoadAsync();
                    await manager.SaveAsync(legacyBook with { Hidden = [original.Id] });
                    await reader.LoadAsync();
                    if (!reader.Presets.Contains(original) || reader.Personal.Count!=1)
                        throw new Exception("Legacy preset visibility");
                    await reader.SaveAsync(null,"Second text","One more passage.");
                    reader.TextsCommand.Execute(null);
                    var texts=(TextLibraryViewModel)vm.Overlays.Top!;
                    texts.Toggle(original);
                    await reader.DeleteAsync([original.Id]);
                    if (texts.Selecting || !reader.Presets.Contains(original)) throw new Exception("Preset protection");
                    texts.Toggle(reader.Current!);
                    await Shot("text-multi");
                    await ClickAll(null);
                    await Shot("all-texts");
                    if (reader.Personal.Count!=2 || !reader.Personal.All(t=>texts.Contains(t.Id)) ||
                        reader.Presets.Any(t=>texts.Contains(t.Id))) throw new Exception("Only personal texts can be selected");
                    await ClickAll(true);
                    if (texts.Selecting) throw new Exception("Clear all texts");
                    texts.Toggle(reader.Current!);
                    await Task.Delay(100);
                    await ClickAll(null);
                    texts.DeleteCommand.Execute(null);
                    await ((Review)vm.Overlays.Top!).ConfirmCommand.ExecuteAsync(null);
                    if (reader.Personal.Count!=0 || !reader.Presets.Contains(original) || reader.Presets.Count!=3 ||
                        vm.Library.Items.Count!=9) throw new Exception("Delete personal texts only");
                    Console.WriteLine("Passed select/clear all, offscreen takes and protected presets");
                    vm.Navigation.Visit(Destination.Analysis);
                    vm.Library.Open();
                    vm.Library.Toggle(1);
                    vm.Library.Toggle(2);
                    vm.Library.DeleteCommand.Execute(null);
                    await ((Review)vm.Overlays.Top!).ConfirmCommand.ExecuteAsync(null);
                    if (vm.Library.Items.Count!=7 || vm.Library.ActiveId!=9) throw new Exception("Delete and fallback");
                    vm.Navigation.Visit(Destination.Analysis);
                    var settings = provider.GetRequiredService<Reyfen.Timbratune.Core.Storage.Settings.ISettings>();
                    vm.ThemeIndex = 0;
                    vm.ThemeIndex = 2;
                    vm.ToggleThemeCommand.Execute(null);
                    if (vm.ThemeIndex!=1 || settings.Get(ShellSettings.Theme)!="dark") throw new Exception("Theme not synchronized");
                    vm.ThemeIndex=2;
                    window.FontSize=21;
                    await Shot("text-150");
                    window.FontSize=14;
                    Console.WriteLine("Passed gestures, playback, export, delete, rename, pitch input, reading and preset protection");
                }
                if (args.Contains("audio"))
                {
                    window.Width=402; window.Height=726;
                    vm.Navigation.Visit(Destination.Read);
                    foreach (var theme in new[]{1,2})
                    foreach(var page in new[]{Destination.Read,Destination.Analysis})
                    {
                        vm.ThemeIndex=theme;
                        var prefix=theme==1 ? "dark-" : "bright-";
                        vm.Navigation.Visit(page);
                        int before = vm.Library.Items.Count;
                        if (page == Destination.Read) await vm.Reader.CaptureCommand.ExecuteAsync(null);
                        else await vm.Record.StartCommand.ExecuteAsync(null);
                        if (!vm.IsLive) throw new Exception(vm.Record.ErrorDetail);
                        vm.Navigation.Visit(Destination.Pitch);
                        if (!vm.Navigation.Locked || vm.Navigation.Page!=page || vm.Pitch.Active) throw new Exception("Concurrent navigation");
                        if (page == Destination.Read)
                        {
                            await Task.Delay(1450);
                            var measured = new bool[4];
                            for(int frame=0;frame<43;frame++)
                            {
                                await Task.Delay(100);
                                for(int i=0;i<4;i++) measured[i] |= vm.Reader.Meters[i].Current.HasValue;
                                if (vm.Reader.Meters.All(m=>m.Current!=null && m.Q1!=null)) break;
                            }
                            Console.WriteLine("Live meters received " + string.Join(", ", measured));
#if PRACTICE_NATIVE
                            if (measured.Any(x=>!x)) throw new Exception("Expected all four readings from native speech");
#endif
                        }
                        else
                        {
                            foreach(var option in vm.LiveMonitor.WindowOptions)
                            {
                                vm.LiveMonitor.LiveWindow=option;
                                await Task.Delay(590);
                            }
                        }
                        await Shot(prefix+$"{page}-live",10);
                        window.Width=1152; window.Height=648;
                        await Shot(prefix+$"{page}-live-wide",300);
                        window.Width=402; window.Height=726;
                        var save = vm.Record.StopCommand.ExecuteAsync(null);
                        await vm.Record.StopCommand.ExecuteAsync(null);
                        await save;
                        if (vm.IsLive || vm.Library.Items.Count != before+1 || vm.Navigation.Page!=page) throw new Exception("Save failed " + vm.Record.ErrorDetail);
                        if (page == Destination.Read)
                        {
                            await Shot(prefix+"save-before",600);
                            if (vm.Navigation.Unseen != null) throw new Exception("Early dot");
                            await Shot(prefix+"save-during",850);
                            if (vm.Navigation.Unseen != vm.Library.ActiveId) throw new Exception("Missing cue");
                            await Shot(prefix+"save-after",2000);
                        }
                    }
                }
                if (args.Contains("scroll"))
                {
                    window.Width=1152; window.Height=648;
                    vm.Navigation.Visit(Destination.Analysis);
                    vm.Library.Open();
                    vm.Library.Density = 0;
                    await Task.Delay(350);
                    var list = window.GetVisualDescendants().OfType<TakeCardsView>().Single();
                    var viewport = list.GetVisualDescendants().OfType<ScrollViewer>().Single(c=>c.Name=="Viewport");
                    var thumb = viewport.GetVisualDescendants().OfType<Border>().First(c=>c.Name=="Grip" && c.Bounds.Height>0 && c.IsEffectivelyVisible);
                    var center = thumb.TranslatePoint(new Point(thumb.Bounds.Width/2,thumb.Bounds.Height/2),window)!.Value;
                    window.MouseMove(center);
                    await Shot("scroll-hover",220);
                    window.MouseDown(center,MouseButton.Left);
                    window.MouseMove(center+new Vector(0,50));
                    window.MouseUp(center+new Vector(0,50),MouseButton.Left);
                    await Shot("scroll-drag",160);
                    double moved=viewport.Offset.Y;
                    if (moved<5) throw new Exception($"Thumb did not move {thumb.Bounds} {center}");
                    var track=viewport.TranslatePoint(new Point(viewport.Bounds.Width-6,viewport.Bounds.Height-14),window)!.Value;
                    window.MouseMove(track);
                    window.MouseDown(track,MouseButton.Left);
                    window.MouseUp(track,MouseButton.Left);
                    await Task.Delay(220);
                    if (viewport.Offset.Y<=moved) throw new Exception($"Track click failed {moved} {viewport.Offset}");
                    var down = viewport.Offset.Y;
                    var up = viewport.TranslatePoint(new Point(viewport.Bounds.Width-6,14),window)!.Value;
                    window.MouseMove(up);
                    window.MouseDown(up,MouseButton.Left);
                    window.MouseUp(up,MouseButton.Left);
                    await Task.Delay(180);
                    if (viewport.Offset.Y>=down) throw new Exception("Track page up failed");
                    Console.WriteLine("Passed thumb drag and paging in both directions");
                    vm.Navigation.Back();
                }
                if (args.Contains("split"))
                {
                    window.Width=1152; window.Height=648;
                    vm.Navigation.Visit(Destination.Read);
                    await Task.Delay(150);
                    var active = provider.GetRequiredService<IActiveTakeService>();
                    var catalog = provider.GetRequiredService<ITakeCatalog>();
                    var batch = provider.GetRequiredService<ITakeBatch>();
                    var reader = vm.Reader;
                    if (!reader.Split || reader.Presets.Count()!=3) throw new Exception("Wide Read or presets");
                    var presets = reader.Presets.ToArray();
                    await reader.SelectAsync(presets[1]);
                    await Shot("split-idle");
                    window.Width=919;
                    await Task.Delay(190);
                    if (reader.Split) throw new Exception("Read should be compact at 919");
                    window.Width=920;
                    await Task.Delay(190);
                    if (!reader.Split) throw new Exception("Read should split at 920");
                    window.Width=1152;
                    await reader.SaveAsync(null,"🐦 The original","First line…\n\nSecond line.");
                    var original=reader.Current!;
                    await reader.CaptureCommand.ExecuteAsync(null);
                    await Shot("split-live",2800);
                    var analysis = window.GetVisualDescendants().OfType<ScrollViewer>().Single(v => v.Name == "Analysis");
                    if (!analysis.IsEffectivelyVisible || analysis.Bounds.X <= 0 ||
                        !analysis.GetVisualDescendants().OfType<Reyfen.Timbratune.Features.LiveMonitor.LiveTimelinesView>().Any(c=>c.IsEffectivelyVisible))
                        throw new Exception("Missing full live graphs");
                    if (!reader.Split || !reader.Live || reader.ShowMeters || vm.LiveMonitor.Reading)
                        throw new Exception("Expected full charts only");
                    await vm.Record.StopCommand.ExecuteAsync(null);
                    await Shot("split-saved",1560);
                    if (window.GetVisualDescendants().OfType<Border>().Any(b=>b.Name=="Dot" && b.IsEffectivelyVisible))
                        throw new Exception("Unread dot visible on split screen");
                    if (reader.Live || vm.Navigation.Unseen!=null || vm.Navigation.Page!=Destination.Read ||
                        vm.AdvanceFeedback(1500,false).Highlight>0) throw new Exception("Split triggered a navigation cue");
                    var saved=active.Active!;
                    if (saved.Reading?.Title!=original.Title || saved.Reading.Text!=original.Body) throw new Exception("Lost text on save");
                    await reader.SaveAsync(original,"🐦 Revised text","Completely different");
                    await batch.ShareAsync([saved.Id],true);
                    var bytes=share.Archive ?? throw new Exception("Missing share");
                    var export=TakeArchive.Read(new MemoryStream(bytes));
                    if (export.Take.Reading!=saved.Reading) throw new Exception("Wrong archived text");
                    vm.Navigation.Visit(Destination.Analysis);
                    var restored=await provider.GetRequiredService<ImportManager>().ImportPickedAsync(
                        new PickedFile("reading.tmbr",()=>Task.FromResult<Stream>(new MemoryStream(bytes))),new Progress<double>());
                    await catalog.ReloadAsync();
                    active.Select(restored.Id);
                    vm.Navigation.Visit(Destination.Read);
                    if (reader.Current?.Body!=original.Body || reader.Current.Title!=original.Title || reader.Personal.Contains(original))
                        throw new Exception("Read should open the archive without changing local texts");
                    reader.TextsCommand.Execute(null);
                    await Shot("snapshot-texts");
                    var library = (TextLibraryViewModel)vm.Overlays.Top!;
                    library.Toggle(reader.Recorded!);
                    if (library.Selecting) throw new Exception("Archived reading selected for deletion");
                    library.Toggle(reader.Personal.First());
                    library.AllSelected = true;
                    library.DeleteCommand.Execute(null);
                    await ((Review)vm.Overlays.Top!).ConfirmCommand.ExecuteAsync(null);
                    if (reader.Current?.Body!=original.Body || reader.Personal.Count!=0 || reader.Recorded!=reader.Current)
                        throw new Exception("Personal text deletion disturbed the active recording");
                    await library.PickAsync(presets[2]);
                    await catalog.ReloadAsync();
                    if (reader.Current!=presets[2]) throw new Exception("Manual text choice lost");
                    await Shot("sally");
                    window.Width=402; window.Height=726;
                    await Task.Delay(190);
                    if (vm.Navigation.Unseen!=null || reader.Split || reader.Current!=presets[2]) throw new Exception("Stale cue on resize");
                    vm.Navigation.Visit(Destination.Analysis);
                    vm.Navigation.Visit(Destination.Read);
                    if (reader.Current?.Body!=original.Body) throw new Exception("Read should reopen archived passage");
                    Console.WriteLine("Passed split view, quiet save, edited text, archive import and selection");
                }
                if (args.Contains("switcher"))
                {
                    vm.Navigation.Visit(Destination.Analysis);
                    var catalog = provider.GetRequiredService<ITakeCatalog>();
                    var active = provider.GetRequiredService<IActiveTakeService>();
                    var oldest = vm.Library.Items.Last();
                    await Task.Run(() =>
                    {
                        for (int i=0; i<24; i++)
                        {
                            result.Metrics.Label = i switch
                            {
                                20 => "🌈 The Rainbow Passage",
                                19 => "👱‍♀️ Sally Brown from ‘You’re A Good Man, Charlie Brown’",
                                18 => "🦢 Comma gets a cure",
                                _ => "Untitled take"
                            };
                            store.Add(result.Metrics,result.Detail,wav,result.Series);
                        }
                    });
                    await catalog.ReloadAsync();
                    active.Select(oldest.Id);
                    foreach (var w in new[] { 1214, 320, 844, 1920, 402, 1214 })
                    {
                        window.Width=w; window.Height=670;
                        await Shot($"recent-{w}",200);
                        var bar=window.GetVisualDescendants().OfType<TakeSwitcherView>().Single(v=>v.IsEffectivelyVisible);
                        var buttons=bar.GetVisualDescendants().OfType<Button>().Where(b=>b.IsEffectivelyVisible).ToArray();
                        var chips=buttons.OfType<HoldButton>().ToArray();
                        if (bar.Bounds.Height>56 || buttons.Last().Name!="Saved" ||
                            chips.Select(b=>Avalonia.Automation.AutomationProperties.GetName(b)).Distinct().Count()!=chips.Length ||
                            !chips.Any(b=>Avalonia.Automation.AutomationProperties.GetName(b)==oldest.PickerText) ||
                            (w>=1214 && chips.Length<12))
                            throw new Exception($"Switcher {w} displayed {chips.Length} takes, height {bar.Bounds.Height}");
                        Console.WriteLine($"Switcher {w} shows {chips.Length} names including the oldest active take");
                    }
                    active.Select(vm.Library.Items.First().Id);
                    await Shot("recent-newest",200);
                }
                if (args.Contains("empty"))
                {
                    vm.ThemeIndex=2;
                    vm.Navigation.Visit(Destination.Analysis);
                    vm.Library.Open();
                    var ids = vm.Library.Items.Select(c=>c.Id).ToArray();
                    await provider.GetRequiredService<ITakeBatch>().DeleteAsync(ids.Skip(1).ToArray());
                    await Shot("one-take");
                    if (vm.Library.Items.Count!=1) throw new Exception("Single take");
                    var remaining=vm.Library.Items.Single();
                    var missing=remaining.AudioPath!;
                    if (!Path.GetFullPath(missing).StartsWith(Path.GetFullPath(root)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                        throw new Exception("Fixture audio outside test store");
                    File.Move(missing,missing+".offline");
                    await provider.GetRequiredService<ITakeCatalog>().ReloadAsync();
                    await Shot("missing-audio");
                    if (vm.Library.Items.Single().HasAudio) throw new Exception("Missing recording enabled");
                    vm.Library.Toggle(remaining.Id);
                    vm.Library.ShareCommand.Execute(null);
                    var missingReview=(Review)vm.Overlays.Top!;
                    await missingReview.ConfirmCommand.ExecuteAsync(null);
                    if (missingReview.Error==null || !vm.Library.Selecting) throw new Exception("Missing audio selection");
                    vm.Navigation.Back();
                    vm.Library.DeleteCommand.Execute(null);
                    await ((Review)vm.Overlays.Top!).ConfirmCommand.ExecuteAsync(null);
                    await Shot("empty-library");
                    vm.Navigation.Visit(Destination.Analysis);
                    await Shot("empty-analysis");
                    if (vm.Library.Items.Count!=0 || vm.Details.HasActive) throw new Exception("Expected empty catalog");
                }
                exit=0;
            }
            catch(Exception e) { Console.Error.WriteLine(e); }
            finally { life.Shutdown(exit); }
        };
        life.Start([]);
        return exit;
    }

    private static void CompareTrace(IServiceProvider services, IEnumerable<string> inputs)
    {
        var open = services.GetRequiredService<Func<int, ILivePitchSession>>();
        var engine = services.GetRequiredService<IAnalysisEngine>();
#if PRACTICE_NATIVE
        if (engine is not IPitchPreview preview) throw new Exception("Missing pitch-only session");
        using (var probe = preview.StartPitch(44100))
        {
            probe.AppendCaptured(new float[44100]);
            var check = probe.Update(full:true);
            if (check.Contour == null || check.Result != null ||
                check.Series.Registry.Metrics.Any(m=>check.Series[m.Id].Count!=0))
                throw new Exception("Pitch preview returned unrelated recording metrics");
        }
        Console.WriteLine("Dedicated pitch session returned a contour without recording metrics");
#endif
        int files=0, frames=0, points=0, revisions=0, errors=0, pauses=0;
        foreach (var file in inputs)
        {
            using var stream = File.OpenRead(file);
            var sound = Reyfen.Timbratune.Acoustics.WavDecoder.Decode(stream);
            var samples = sound.ToMono().Select(x=>(float)x).ToArray();
            int rate = (int)Math.Round(sound.SamplingFrequency);
            using var match = open(rate);
            using var record = engine.StartLive(rate);
            var old = new Dictionary<double,double>();
            var silence = new float[rate];
            int nextFull=0;
            void Feed(float[] audio)
            {
                for (int i=0; i<audio.Length; i+=rate/10)
                {
                    var block = audio.AsSpan(i,Math.Min(rate/10,audio.Length-i));
                    record.AppendCaptured(block);
                    match.Append(block);
                    bool full=record.SampleCount>=nextFull;
                    if (full) nextFull=record.SampleCount+rate;
                    var snap = record.Update(full: full);
                    var expected = Reyfen.Timbratune.Features.LiveMonitor.LiveTimelinesViewModel.Compute(
                        snap with { Elapsed = snap.Elapsed - snap.SegmentStart }, []).PitchLine;
                    var actual = match.Update();
                    frames++;
                    var line = new Dictionary<double,double>();
                    foreach (var pt in actual.Line)
                    {
                        if (!double.IsFinite(pt.Value)) continue;
                        line[Math.Round(pt.T,5)] = pt.Value;
                    }
                    // Preserve ordered endpoints, including two distinct estimates whose
                    // timestamps round to the same grid cell. Compare gap markers too.
                    var seam = snap.SegmentStart == 0 ? 0 : snap.SegmentStart + .7;
                    var visible = actual.Line.Where(p=>p.T>=seam).ToArray();
                    int index=0;
                    foreach (var pt in expected)
                    {
                        double time = pt.T + snap.SegmentStart;
                        if (time < seam) continue;
                        if (index >= visible.Length) throw new Exception("Missing pitch point");
                        var drawn=visible[index++];
                        if (Math.Abs(drawn.T-time)>1e-8 || double.IsFinite(drawn.Value)!=double.IsFinite(pt.Value) ||
                            Math.Abs(drawn.Value-pt.Value)>.01)
                        {
                            if (++errors <= 6) Console.WriteLine($"Difference at {time} elapsed {snap.Elapsed} origin {snap.SegmentStart}, expected {pt.Value}, match {drawn}");
                        }
                        if (double.IsFinite(pt.Value)) points++;
                    }
                    if (index!=visible.Length) throw new Exception("Unexpected pitch point");
                    foreach (var (time,value) in line)
                        if (old.TryGetValue(time,out var before) && Math.Abs(before-value)>.1) revisions++;
                    old=line;
                }
            }
            Feed(samples);
            Feed(silence);
            if (old.Keys.Any(t=>t>record.SampleCount/(double)rate-.6)) throw new Exception("Plotted silence");
            var restart=record.SampleCount/(double)rate;
            Feed(samples.Take(rate*3).ToArray());
            if (!old.Keys.Any(t=>t>restart)) throw new Exception("Did not resume after silence");
            pauses++;
            files++;
        }
        Console.WriteLine($"Pitch parity {files} files, {frames} refreshes, {points} comparisons, {errors} deviations, {revisions} earlier values revised, {pauses} restarts.");
        if (points==0 || revisions==0 || errors>0) throw new Exception("Pitch contour parity failed");
    }

    private sealed class TestPermission : IPermissions
    {
        public bool Granted { get; set; } = true;
        public Task<bool> RequestMicrophoneAsync() => Task.FromResult(Granted);
    }

    private sealed class InspectShare : IFileSharer
    {
        public byte[]? Archive { get; private set; }
        public List<string> Exported { get; } = [];
        public Task ShareAsync(string title,string fileName,string mimeType,Func<Stream,Task> write) => throw new NotSupportedException();
        public async Task ShareManyAsync(string title,string mimeType,IReadOnlyList<ShareFile> files)
        {
            Exported.Clear();
            foreach(var file in files)
            {
                using var buffer = new MemoryStream();
                await file.Write(buffer);
                if (buffer.Length<128 || Exported.Contains(file.Name)) throw new Exception("Missing or repeated attachment");
                if (file.Name.EndsWith(".tmbr")) Archive = buffer.ToArray();
                Exported.Add(file.Name);
            }
        }
    }

    private sealed class NoPlayer : IAudioPlayer, IReferencePlayer
    {
        public double Reference { get; private set; }
        public ReferenceTone? LastTone { get; private set; }
        public void StartReference(double frequency, ReferenceTone tone, CancellationToken held)
        {
            LastTone = tone;
            Reference = frequency;
        }
        public void ReleaseReference() => Reference=0;
        public void EndPractice() => Reference=0;
        public string? CurrentPath { get; private set; }
        public bool IsPlaying { get; private set; }
        public TimeSpan Position { get; private set; }
        public TimeSpan Duration => TimeSpan.FromSeconds(10);
        public float Volume { get; set; } = 1;
        public event EventHandler? PlaybackEnded { add { } remove { } }
        public void Play(string path) { CurrentPath=path; IsPlaying=true; }
        public void Pause() => IsPlaying=false;
        public void Resume() => IsPlaying=true;
        public void Stop() { IsPlaying=false; CurrentPath=null; Position=TimeSpan.Zero; }
        public void Seek(TimeSpan position) => Position=position;
        public void Dispose() { }
    }

}
