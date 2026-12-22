// The window of the patch program (layout and colours: window.xaml). C# 5, WPF of the .NET Framework 4.x.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace EnglishPatch
{
    public sealed class Screen
    {
        const string Hint = "The copy is only read and never changed. No game files are included.";
        readonly Window w;
        readonly Patch[] patches;
        readonly TextBox source, target;
        readonly Button open, folder, go;
        readonly TextBlock found, status;
        readonly List<RadioButton> forms = new List<RadioButton>();
        readonly DispatcherTimer pause = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        Loaded copy;
        string looking, result;                                                 // copy that is being read; finished image
        bool busy, leave;                                                       // leave: the window closes as soon as reading has stopped

        T Get<T>(string name) where T : class { return (T)w.FindName(name); }
        static Brush Ink(string c) { return (Brush)new BrushConverter().ConvertFromString(c); }
        static readonly Brush Quiet = Ink("#D9FFFFFF"), Good = Ink("#9CF2D0"), Bad = Ink("#FFB3B8");

        public Screen(Patch[] all)
        {
            patches = all;
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("window")) w = (Window)XamlReader.Load(s);
            Facts f = all[0].Facts;
            int cut = f.title.IndexOf(": ", StringComparison.Ordinal);
            w.Title = f.title + " - English Edition " + f.version;
            Get<TextBlock>("bar").Text = "Unofficial English edition " + f.version + " for PlayStation";
            Get<TextBlock>("title").Text = cut > 0 ? f.title.Substring(0, cut) : f.title;
            Get<TextBlock>("sub").Text = cut > 0 ? f.title.Substring(cut + 2) : "English Edition";
            source = Get<TextBox>("source"); target = Get<TextBox>("target");
            open = Get<Button>("open"); folder = Get<Button>("folder"); go = Get<Button>("go");
            found = Get<TextBlock>("found"); status = Get<TextBlock>("status");
            foreach (string[] x in Images.FormsFor(all.Select(p => p.Facts)))
            {
                StackPanel text = new StackPanel();
                text.Children.Add(new TextBlock { Text = x[1], FontWeight = FontWeights.SemiBold });
                text.Children.Add(new TextBlock { Text = x[2], FontSize = 12, Foreground = Quiet, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 2, 0, 0) });
                RadioButton r = new RadioButton { Content = text, Tag = x[0], IsChecked = x[0] == "cue", Margin = new Thickness(5, 0, 5, 0), Style = (Style)w.Resources["Card"] };
                AutomationProperties.SetName(r, x[1]);
                AutomationProperties.SetHelpText(r, x[2]);
                forms.Add(r);
                Get<Panel>("forms").Children.Add(r);
            }
            Start();
            Get<Button>("small").Click += (s, e) => w.WindowState = WindowState.Minimized;
            Get<Button>("close").Click += (s, e) => w.Close();
            open.Click += (s, e) =>
            {
                Microsoft.Win32.OpenFileDialog d = new Microsoft.Win32.OpenFileDialog { Filter = Work.Filter, Title = "Copy of the game" };
                if (d.ShowDialog(w) == true) Choose(d.FileName);
            };
            folder.Click += (s, e) =>
            {
                string x = FolderDialog.Ask(new WindowInteropHelper(w).Handle, "Folder in which the new folder is created");
                if (x != null) target.Text = Free(x);
            };
            w.PreviewDragOver += (s, e) => { e.Effects = e.Data.GetDataPresent(DataFormats.FileDrop) && !busy && result == null ? DragDropEffects.Copy : DragDropEffects.None; e.Handled = true; };
            w.PreviewDrop += (s, e) => { string[] x = e.Data.GetData(DataFormats.FileDrop) as string[]; if (x != null && x.Length > 0 && !busy && result == null) Choose(Archive.Pick(x)); e.Handled = true; };
            source.TextChanged += (s, e) => { copy = null; pause.Stop(); pause.Start(); Picture(null); Tell("", Quiet); Ready(); };
            target.TextChanged += (s, e) => Ready();
            pause.Tick += (s, e) => { pause.Stop(); Look(); };
            go.Click += (s, e) => Go();
            w.Closing += (s, e) =>
            {
                if (!busy) return;
                e.Cancel = true;                                                // reading is stopped first, so that nothing stays in the temporary folder; writing is not
                if (looking != null) { leave = true; Archive.Stop(); }
                Say(looking != null ? "Stopping..." : "Please wait until the image is finished.", Quiet);
            };
        }

        string Name() { return System.IO.Path.GetFileNameWithoutExtension((copy == null ? patches[0] : copy.patch).Facts.cue_name); }

        /// <summary>A new folder in this one; if the usual name is taken (an earlier version), the name with the number of the version.</summary>
        string Free(string near)
        {
            string x = System.IO.Path.Combine(near, Name());
            try { if (System.IO.Directory.Exists(x) && System.IO.Directory.EnumerateFileSystemEntries(x).Any()) x += " " + patches[0].Facts.version; } catch (Exception) { }
            return x;
        }

        void Start()
        {
            Tell("Accepted: " + string.Join(" or ", patches.Select(x => Edition(x.Facts))) + ". The file can also be dropped here.", Quiet);
            Say(Hint, Quiet);
            Ready();
        }

        static string Edition(Facts f) { return string.IsNullOrEmpty(f.edition) ? f.serial : f.edition + " (" + f.serial + ")"; }

        void Say(string text, Brush c) { status.Text = text; status.Foreground = c; }
        void Tell(string text, Brush c) { found.Text = text; found.Foreground = c; }
        void Bar(double x)
        {
            Get<Rectangle>("track").Visibility = x > 0 ? Visibility.Visible : Visibility.Hidden;
            Get<RectangleGeometry>("shown").Rect = new Rect(0, 0, 832 * Math.Max(0, Math.Min(1, x)), 4);
        }

        void Ready()
        {
            go.IsEnabled = result != null || !busy && copy != null && target.Text.Trim() != "";
            if (!busy && result == null && copy != null) Say(go.IsEnabled ? Hint : "Name the new folder for the English image.", Quiet);
        }

        public void Choose(string path)
        {
            source.Text = path;
            source.CaretIndex = path.Length;
            pause.Stop();
            Look();
        }

        /// <summary>Proposes a folder beside the one of the copy.</summary>
        void Propose(string path)
        {
            if (target.Text != "") return;
            string near = System.IO.Path.GetDirectoryName(System.IO.Path.GetFullPath(path));
            target.Text = Free(System.IO.Path.GetDirectoryName(near) ?? near);
        }

        static string Clean(string t) { return t.Trim().Trim('"'); }

        /// <summary>Reads and checks the copy as soon as it is named.</summary>
        void Look()
        {
            string path = Clean(source.Text);
            if (result != null || path == "") { if (path == "") Start(); return; }
            if (looking != null) return;                                        // the timer comes back when the present copy is read
            try { Propose(path); }
            catch (System.IO.PathTooLongException) { Tell("The path of this file is too long. Copy the file to a folder with a shorter path.", Bad); return; }
            catch (Exception) { }                                               // reading gives the message
            looking = path;
            busy = true;
            Ready();
            Tell("Reading and checking the copy...", Quiet);
            Run(say => Work.Load(patches, path, say), e =>
            {
                looking = null;
                busy = false;
                Bar(0);
                if (leave) { w.Close(); return; }
                Say(Hint, Quiet);
                if (Clean(source.Text) != path) { pause.Start(); return; }
                if (e.Error != null) Tell(Reason(e.Error, "The copy could not be read: "), Bad);
                else
                {
                    string old = target.Text, first = old == "" ? "" : System.IO.Path.GetDirectoryName(old) ?? "";
                    bool own = old != "" && old == Free(first);                 // still the proposal
                    copy = (Loaded)e.Result;
                    Tell("Recognised: " + Edition(copy.patch.Facts) + ". The copy is correct.", Good);
                    if (own) target.Text = Free(first);
                    Picture(copy);
                }
                Ready();
            });
        }

        static string Reason(Exception e, string start) { return e is Problem ? e.Message : start + e.Message; }

        void Run(Func<Action<double, string>, object> work, Action<RunWorkerCompletedEventArgs> then)
        {
            BackgroundWorker b = new BackgroundWorker { WorkerReportsProgress = true };
            b.DoWork += (s, e) => e.Result = work((x, t) => b.ReportProgress((int)(x * 1000), t));
            b.ProgressChanged += (s, e) => { Bar(e.ProgressPercentage / 1000.0); if (e.UserState != null) Say((string)e.UserState, Quiet); };
            b.RunWorkerCompleted += (s, e) => then(e);
            b.RunWorkerAsync();
        }

        void Go()
        {
            if (result != null) { Process.Start("explorer.exe", "/select,\"" + result + "\""); return; }
            string to = Clean(target.Text), form = (string)forms.First(x => x.IsChecked == true).Tag;
            if (!(to.Length > 3 && (to[1] == ':' && (to[2] == '\\' || to[2] == '/') || to.StartsWith("\\\\"))))
            {
                Say("Enter the new folder with its drive, for example C:\\Games\\English.", Bad);
                return;
            }
            try { Work.Check(to, copy.patch.Size); }                            // the copy stays ready when only the folder is wrong
            catch (Exception x) { Say(Reason(x, "The new folder cannot be used: "), Bad); return; }
            Loaded now = copy;
            copy = null;                                                        // the copy in memory becomes English
            busy = true;
            Enable(false);
            Run(say => Work.Finish(now, to, form, say), e =>
            {
                busy = false;
                if (e.Error != null)
                {
                    Enable(true);
                    Bar(0);
                    Say(Reason(e.Error, "The image could not be created: "), Bad);
                    string text = status.Text;
                    Again(text);
                    return;
                }
                Done((string)e.Result);
            });
        }

        /// <summary>After a mistake the copy is read again, and the message stays.</summary>
        void Again(string text)
        {
            string path = Clean(source.Text);
            looking = path;
            busy = true;
            Ready();
            Tell("Reading the copy again...", Quiet);
            Run(say => Work.Load(patches, path, (x, t) => { }), e =>
            {
                looking = null;
                busy = false;
                if (leave) { w.Close(); return; }
                if (e.Error == null && Clean(source.Text) == path)
                {
                    copy = (Loaded)e.Result;
                    Tell("Recognised: " + Edition(copy.patch.Facts) + ". The copy is correct.", Good);
                }
                else pause.Start();
                Ready();
                Say(text, Bad);
            });
        }

        void Enable(bool on)
        {
            foreach (Control c in new Control[] { source, target, open, folder }.Concat(forms)) c.IsEnabled = on;
            Ready();
        }

        void Done(string file)
        {
            result = file;
            Enable(false);
            Bar(1);
            go.Content = "_Open folder";
            go.IsEnabled = true;
            go.Focus();
            Say("The English image is ready. Open this file in an emulator:\n" + System.IO.Path.GetFileName(file), Good);
        }

        /// <summary>A picture of the game, taken from the player's own copy; the program itself contains none.</summary>
        void Picture(Loaded from)
        {
            Border frame = Get<Border>("frame");
            Image art = Get<Image>("art");
            frame.Visibility = Visibility.Collapsed;
            Fade(art, 0);
            int[] c = from == null ? null : from.patch.Facts.cover;
            if (c == null || c.Length != 6) return;
            try
            {
                byte[] b = new byte[c[1]];
                for (int i = 0; i < b.Length; i++) b[i] = from.disc[(c[0] + i / 2048) * Images.Raw + 24 + i % 2048];
                int deep = b[4] & 7, at = 8, colours = 0;
                if (BitConverter.ToInt32(b, 0) != 16 || deep > 1 || (b[4] & 8) == 0) return;                             // a TIM picture with 16 or 256 colours
                colours = at + 12;
                at += BitConverter.ToInt32(b, at);
                int wide = BitConverter.ToUInt16(b, at + 8) * 2;
                byte[] o = new byte[c[4] * c[5] * 4];
                for (int y = 0; y < c[5]; y++)
                    for (int x = 0; x < c[4]; x++)
                    {
                        int px = c[2] + x, p = at + 12 + (c[3] + y) * wide, v = deep == 1 ? b[p + px] : b[p + px / 2] >> px % 2 * 4 & 15, k = BitConverter.ToUInt16(b, colours + v * 2), q = (y * c[4] + x) * 4;
                        for (int n = 0; n < 3; n++) { int z = k >> 10 - 5 * n & 31; o[q + n] = (byte)(z << 3 | z >> 2); }
                        o[q + 3] = 255;
                    }
                BitmapSource picture = BitmapSource.Create(c[4], c[5], 96, 96, PixelFormats.Bgra32, null, o, c[4] * 4);
                Border cover = Get<Border>("cover");
                cover.Width = Math.Min(140, Math.Round(cover.Height * c[4] / c[5]));
                cover.Background = new ImageBrush(picture) { Stretch = Stretch.UniformToFill };
                RenderOptions.SetBitmapScalingMode(cover, BitmapScalingMode.HighQuality);
                frame.Visibility = Visibility.Visible;
                art.Source = new TransformedBitmap(picture, new ScaleTransform(24.0 / c[4], 24.0 / c[4]));                // only its colours, as light behind the glass
                RenderOptions.SetBitmapScalingMode(art, BitmapScalingMode.HighQuality);
                Fade(art, 0.16);
            }
            catch (Exception) { }                                               // only decoration
        }

        void Fade(UIElement x, double to)
        {
            if (!w.IsVisible || !SystemParameters.ClientAreaAnimation) { x.BeginAnimation(UIElement.OpacityProperty, null); x.Opacity = to; return; }
            x.BeginAnimation(UIElement.OpacityProperty, new System.Windows.Media.Animation.DoubleAnimation(to, TimeSpan.FromMilliseconds(500)));
        }

        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int what, ref int value, int size);

        /// <summary>For tests: at = distance from the left edge of the screen (a negative one keeps the window outside), test = size of the screen, "1024,560".</summary>
        public void Run(string dropped, int at, string test)
        {
            Rect area = test == null ? SystemParameters.WorkArea : Rect.Parse("0,0," + test);        // small or strongly scaled screens: the whole window becomes smaller
            double fit = Math.Min(1, Math.Min(area.Width / w.Width, area.Height / w.Height));
            w.Width *= fit;
            w.Height *= fit;
            w.WindowStartupLocation = WindowStartupLocation.Manual;
            w.Left = area.Left + (area.Width - w.Width) / 2;
            w.Top = area.Top + (area.Height - w.Height) / 2;
            w.SourceInitialized += (s, e) =>
            {
                int round = 2, dark = 1;
                IntPtr h = new WindowInteropHelper(w).Handle;
                try { DwmSetWindowAttribute(h, 33, ref round, 4); DwmSetWindowAttribute(h, 20, ref dark, 4); } catch (Exception) { }     // round corners of Windows 11
            };
            if (at != 0) { w.Left = at; w.Top = 0; w.ShowActivated = false; w.ShowInTaskbar = false; }
            else w.Loaded += (s, e) => open.Focus();
            if (dropped != null) w.Loaded += (s, e) => Choose(dropped);
            new Application().Run(w);
        }

        /// <summary>For the documentation and tests: the window as a picture, without showing it.</summary>
        public void Save(string file, string state, string path)
        {
            string name = System.IO.Path.GetFileNameWithoutExtension(patches[0].Facts.cue_name);
            if (state != "start")
            {
                Facts f = patches[0].Facts;
                source.Text = "D:\\Games\\Original\\" + f.serial + ".cue";
                target.Text = "D:\\Games\\" + name;
                pause.Stop();
                if (state == "error") Tell("Track 1 of this copy differs from the known disc (" + f.serial + "). Nothing was written.", Bad);
                else
                {
                    if (path != null) { copy = Work.Load(patches, path, (x, t) => { }); f = copy.patch.Facts; Picture(copy); }
                    Tell("Recognised: " + Edition(f) + ". The copy is correct.", Good);
                    go.IsEnabled = true;
                    if (state == "working") { Enable(false); go.IsEnabled = false; Bar(0.62); Say("Writing the English disc image...", Quiet); }
                    if (state == "finished") Done("D:\\Games\\" + name + "\\" + name + ".cue");
                }
            }
            if (state != "working" && state != "finished") Say(Hint, Quiet);
            FrameworkElement root = Get<FrameworkElement>("root");
            Size size = new Size(root.Width, root.Height);
            root.Measure(size);
            root.Arrange(new Rect(size));
            root.UpdateLayout();
            w.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, new Action(() => { }));
            RenderTargetBitmap b = new RenderTargetBitmap((int)w.Width * 2, (int)w.Height * 2, 192, 192, PixelFormats.Pbgra32);
            b.Render(root);
            PngBitmapEncoder png = new PngBitmapEncoder();
            png.Frames.Add(BitmapFrame.Create(b));
            using (FileStream s = File.Create(file)) png.Save(s);
        }
    }

    /// <summary>The present folder dialog of Windows (IFileOpenDialog); .NET 4 itself only has the old tree.</summary>
    static class FolderDialog
    {
        [ComImport, Guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")] class Dialog { }

        [ComImport, Guid("42F85136-DB7E-439C-85F1-E4075D135FC8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IFileDialog
        {
            [PreserveSig] int Show(IntPtr owner);
            void SetFileTypes(); void SetFileTypeIndex(); void GetFileTypeIndex(); void Advise(); void Unadvise();
            void SetOptions(uint options);
            void GetOptions(out uint options);
            void SetDefaultFolder(); void SetFolder(); void GetFolder(); void GetCurrentSelection(); void SetFileName(); void GetFileName();
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
            void SetOkButtonLabel(); void SetFileNameLabel();
            void GetResult(out IShellItem item);
        }

        [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellItem
        {
            void BindToHandler(); void GetParent();
            void GetDisplayName(uint form, [MarshalAs(UnmanagedType.LPWStr)] out string name);
        }

        public static string Ask(IntPtr owner, string title)
        {
            IFileDialog d = (IFileDialog)new Dialog();
            uint o;
            d.GetOptions(out o);
            d.SetOptions(o | 0x20 | 0x40);                                      // folders of the file system only
            d.SetTitle(title);
            if (d.Show(owner) != 0) return null;
            IShellItem item;
            d.GetResult(out item);
            string name;
            item.GetDisplayName(0x80058000, out name);
            return name;
        }
    }
}
