// Applies an English patch (tools/ps1/patch.py) to the player's own copy of a PlayStation disc. C# 5, .NET Framework 4.x.
// The program is the same for every game: title, tracks and checksums come from the embedded patch. It never changes the copy, uses no
// network and needs no administrator rights. The method is described in tools/ps1/apply.py, the same program in Python.
//   patcher.exe                                        window
//   patcher.exe /source <cue, bin or img> /out <new folder>    without a window; exit code 0 = finished, message on the console
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle(EnglishPatch.App.Title)]
[assembly: AssemblyProduct(EnglishPatch.App.Title)]
[assembly: AssemblyVersion(EnglishPatch.App.Version)]
[assembly: AssemblyFileVersion(EnglishPatch.App.Version)]

namespace EnglishPatch
{
    public sealed class Problem : Exception { public Problem(string text) : base(text) { } }

    public sealed class Track { public string name, sha1, result; public long size; }

    public sealed class Facts { public string title, version, serial, cue_name, cue; public Track[] tracks; }

    /// <summary>The patch file and what it does; see tools/ps1/apply.py.</summary>
    public sealed class Patch
    {
        const int Raw = 2352;
        public readonly Facts Facts;
        readonly byte[] numbers, letters, frames;
        int at, letter, frame;

        public Patch(Stream s)
        {
            byte[] b;
            using (MemoryStream m = new MemoryStream()) { s.CopyTo(m); b = m.ToArray(); }
            const string magic = "PS1PATCH1\n";
            if (Encoding.ASCII.GetString(b, 0, magic.Length) != magic) throw new Problem("The patch inside this program is damaged.");
            int end = Array.IndexOf(b, (byte)10, magic.Length);
            Facts = new JavaScriptSerializer().Deserialize<Facts>(Encoding.ASCII.GetString(b, magic.Length, end - magic.Length));
            int p = end + 1;
            numbers = Part(b, ref p); letters = Part(b, ref p); frames = Part(b, ref p);
        }

        static byte[] Part(byte[] b, ref int p)
        {
            int n = BitConverter.ToInt32(b, p);
            using (DeflateStream d = new DeflateStream(new MemoryStream(b, p + 4, n), CompressionMode.Decompress))
            using (MemoryStream m = new MemoryStream())
            {
                d.CopyTo(m);
                p += 4 + n;
                return m.ToArray();
            }
        }

        long Next()
        {
            long v = 0;
            for (int s = 0; ; s += 7)
            {
                byte x = numbers[at++];
                v |= (long)(x & 127) << s;
                if (x < 128) return v;
            }
        }

        byte[] Copies(byte[] source, List<byte> more)
        {
            MemoryStream o = new MemoryStream();
            long count = Next(), src = 0;
            for (long i = 0; i < count; i++)
            {
                int fresh = (int)Next(), size = (int)Next();
                long jump = Next();
                o.Write(letters, letter, fresh);
                letter += fresh;
                src += (jump >> 1) ^ -(jump & 1);
                if (src >= source.Length) o.Write(more.GetRange((int)(src - source.Length), size).ToArray(), 0, size);
                else o.Write(source, (int)src, size);
                src += size;
            }
            return o.ToArray();
        }

        static byte[] Unpack(byte[] b, int p)
        {
            byte[] o = new byte[BitConverter.ToInt32(b, p)];
            int q = p + 4, n = 0;
            while (n < o.Length)
            {
                int c = b[q];
                if (c < 0x80) { Buffer.BlockCopy(b, q + 1, o, n, c + 1); q += c + 2; n += c + 1; }
                else
                {
                    int w = c << 8 | b[q + 1], d = (w >> 4) & 0x7FF;
                    q += 2;
                    for (int k = (w & 15) + 3; k > 0; k--, n++) o[n] = o[n - d];
                }
            }
            return o;
        }

        void Fill(byte[] data, List<byte> o)
        {
            o.AddRange(BitConverter.GetBytes(data.Length));
            int i = 0;
            while (i < data.Length)
            {
                byte c = frames[frame++];
                o.Add(c);
                if (c < 0x80) { for (int k = 0; k <= c; k++) o.Add(data[i++]); }
                else { byte e = frames[frame++]; o.Add(e); i += (e & 15) + 3; }
            }
        }

        public void Run(byte[] b, int length, Action<double> step)
        {
            at = letter = frame = 0;
            int sectors = length / Raw;
            byte[] user = new byte[sectors * 2048];
            for (int i = 0; i < sectors; i++) Buffer.BlockCopy(b, i * Raw + 24, user, i * 2048, 2048);
            List<byte> made = new List<byte>(), none = new List<byte>();
            long count = Next();
            for (long i = 0; i < count; i++)
            {
                int a = (int)Next();
                Fill(Copies(a > 0 ? Unpack(user, a - 1) : new byte[0], none), made);
                if (i % 50 == 0) step(0.4 * i / count);
            }
            HashSet<int> changed = new HashSet<int>();
            count = Next();
            for (long i = 0; i < count; i++)
            {
                int first = (int)Next(), size = (int)Next();
                byte[] data = Copies(user, made);
                if (data.Length != size * 2048) throw new Problem("The patch inside this program is damaged.");
                for (int k = 0; k < size; k++) { Buffer.BlockCopy(data, k * 2048, b, (first + k) * Raw + 24, 2048); changed.Add(first + k); }
                step(0.4 + 0.3 * i / count);
            }
            count = Next();
            for (long i = 0; i < count; i++)
            {
                int s = (int)Next(); byte v = (byte)Next();
                b[s * Raw + 18] = b[s * Raw + 22] = v;
                changed.Add(s);
            }
            int done = 0;
            foreach (int s in changed) { Sector.Seal(b, s * Raw); if (++done % 500 == 0) step(0.7 + 0.3 * done / changed.Count); }
        }
    }

    /// <summary>Checksums of a MODE2 sector (EDC and ECC); real consoles and burned discs need them.</summary>
    static class Sector
    {
        static readonly uint[] Edc = new uint[256];
        static readonly byte[] Fwd = new byte[256], Back = new byte[256];

        static Sector()
        {
            for (int i = 0; i < 256; i++)
            {
                uint c = (uint)i;
                for (int k = 0; k < 8; k++) c = (c >> 1) ^ ((c & 1) != 0 ? 0xD8018001 : 0);
                Edc[i] = c;
                Fwd[i] = (byte)((i << 1) ^ ((i & 0x80) != 0 ? 0x11D : 0));
                Back[i ^ Fwd[i]] = (byte)i;
            }
        }

        static void Sum(byte[] b, int from, int to)
        {
            uint c = 0;
            for (int i = from; i < to; i++) c = (c >> 8) ^ Edc[(c ^ b[i]) & 255];
            Buffer.BlockCopy(BitConverter.GetBytes(c), 0, b, to, 4);
        }

        static void Ecc(byte[] b, int from, int to, int major, int minor, int mul, int inc)
        {
            int size = major * minor;
            for (int m = 0; m < major; m++)
            {
                int k = (m >> 1) * mul + (m & 1);
                byte x = 0, y = 0;
                for (int i = 0; i < minor; i++)
                {
                    byte t = b[from + k];
                    k += inc;
                    if (k >= size) k -= size;
                    x = Fwd[x ^ t];
                    y ^= t;
                }
                x = Back[Fwd[x] ^ y];
                b[to + m] = x;
                b[to + m + major] = (byte)(x ^ y);
            }
        }

        public static void Seal(byte[] b, int p)
        {
            if ((b[p + 18] & 0x20) != 0) { Sum(b, p + 16, p + 2348); return; }
            Sum(b, p + 16, p + 2072);
            byte[] head = new byte[4];
            Buffer.BlockCopy(b, p + 12, head, 0, 4);
            Array.Clear(b, p + 12, 4);
            Ecc(b, p + 12, p + 2076, 86, 24, 2, 86);
            Ecc(b, p + 12, p + 2248, 52, 43, 86, 88);
            Buffer.BlockCopy(head, 0, b, p + 12, 4);
        }
    }

    public static class Work
    {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool GetDiskFreeSpaceEx(string folder, out long free, out long total, out long all);

        /// <summary>The files that a CUE file names, looked for beside it (CUE files from other computers may hold whole paths).</summary>
        static string[] Files(string cue)
        {
            byte[] b = File.ReadAllBytes(cue);
            bool wide = b.Length > 1 && (b[0] == 0xFF && b[1] == 0xFE || b[0] == 0xFE && b[1] == 0xFF);
            string[] names = new string[0];
            foreach (Encoding e in wide ? new[] { b[0] == 0xFF ? Encoding.Unicode : Encoding.BigEndianUnicode }
                                        : new[] { Encoding.UTF8, Encoding.GetEncoding(932), Encoding.GetEncoding(28591) })
            {
                names = Regex.Matches(e.GetString(b).TrimStart('\uFEFF'), "^\\s*FILE\\s+(?:\"([^\"]+)\"|(.+?))\\s+\\w+\\s*$", RegexOptions.Multiline | RegexOptions.IgnoreCase)
                    .Cast<Match>().Select(m => (m.Groups[1].Value + m.Groups[2].Value).Split('/', '\\').Last().Trim()).ToArray();
                if (names.Length > 0 && names.All(n => Exists(Path.GetDirectoryName(Path.GetFullPath(cue)), n))) break;      // the reading whose files exist
            }
            return names;
        }

        static bool Exists(string folder, string name)
        {
            return name.IndexOfAny(Path.GetInvalidFileNameChars()) < 0 && File.Exists(Path.Combine(folder, name));
        }

        /// <summary>The files of the player's copy, in the order of the disc.</summary>
        static string[] Find(string path)
        {
            if (!File.Exists(path)) throw new Problem("The file does not exist: " + path);
            string folder = Path.GetDirectoryName(Path.GetFullPath(path)), cue = path;
            if (!path.EndsWith(".cue", StringComparison.OrdinalIgnoreCase))
                cue = Directory.GetFiles(folder, "*.cue").FirstOrDefault(c =>
                {
                    string first = Files(c).FirstOrDefault();
                    return first != null && first.Equals(Path.GetFileName(path), StringComparison.OrdinalIgnoreCase);
                });
            if (cue == null) return new[] { path };
            string[] all = Files(cue);
            if (all.Length == 0) throw new Problem("No tracks were found in this CUE file.");
            foreach (string f in all) if (!Exists(folder, f)) throw new Problem(f + ", named in the CUE file, is missing.");
            return all.Select(f => Path.Combine(folder, f)).ToArray();
        }

        static string Sha(byte[] b, long from, long size)
        {
            using (SHA1 h = SHA1.Create()) return BitConverter.ToString(h.ComputeHash(b, (int)from, (int)size)).Replace("-", "").ToLowerInvariant();
        }

        /// <summary>Checks the copy, applies the patch and writes the image. Returns the path of the new CUE file.</summary>
        public static string Do(Patch patch, string source, string target, Action<double, string> say)
        {
            Facts f = patch.Facts;
            string[] files = Find(source);
            long want = f.tracks.Sum(t => t.size), have = files.Sum(x => new FileInfo(x).Length);
            if (have != want)
                throw new Problem("This copy cannot be used. All tracks together must have " + want.ToString("N0", System.Globalization.CultureInfo.InvariantCulture) +
                                  " bytes. Select the CUE file of a complete copy of the disc.");
            if (File.Exists(target) || Directory.Exists(target) && Directory.EnumerateFileSystemEntries(target).Any())
                throw new Problem("The new folder already contains files. Select another folder.");
            string near = Path.GetFullPath(target);
            while (near != null && !Directory.Exists(near)) near = Path.GetDirectoryName(near);
            if (near == null) throw new Problem("The drive or folder does not exist: " + target);
            long free, all, total;
            if (GetDiskFreeSpaceEx(near.TrimEnd('\\') + "\\", out free, out all, out total) && free < want + (1 << 20))
                throw new Problem("There is not enough free space for the English disc image.");
            say(0, "Reading the copy of the game...");
            byte[] disc = new byte[want];
            int at = 0;
            foreach (string x in files)
                using (FileStream s = new FileStream(x, FileMode.Open, FileAccess.Read, FileShare.Read))
                    for (int n; (n = s.Read(disc, at, (int)Math.Min(1 << 20, disc.Length - at))) > 0; at += n) { }
            if (at != want) throw new Problem("The copy could not be read completely.");
            say(0.15, "Checking the copy of the game...");
            long p = 0;
            int number = 0;
            foreach (Track t in f.tracks)
            {
                number++;
                string sha = Sha(disc, p, t.size);
                if (sha != t.sha1)
                    throw new Problem(sha == t.result ? "This copy is already in English." : "Track " + number + " of this copy differs from the known disc (" + f.serial + "). Nothing was written.");
                p += t.size;
            }
            say(0.3, "Applying the English text and pictures...");
            patch.Run(disc, (int)f.tracks[0].size, x => say(0.3 + 0.5 * x, null));
            if (Sha(disc, 0, f.tracks[0].size) != f.tracks[0].result) throw new Problem("The result is not correct. Nothing was written.");
            say(0.85, "Writing the English disc image...");
            string cue = Path.Combine(target, f.cue_name);
            bool fresh = !Directory.Exists(target);
            List<string> done = new List<string>();
            try
            {
                Directory.CreateDirectory(target);
                p = 0;
                foreach (Track t in f.tracks)
                {
                    string part = Path.Combine(target, t.name);
                    done.Add(part);
                    using (FileStream s = new FileStream(part + ".part", FileMode.CreateNew)) s.Write(disc, (int)p, (int)t.size);
                    p += t.size;
                    say(0.85 + 0.14 * p / want, null);
                }
                done.Add(cue);
                File.WriteAllText(cue + ".part", f.cue.Replace("\r\n", "\n").Replace("\n", "\r\n"), Encoding.ASCII);
                foreach (string x in done) File.Move(x + ".part", x);
            }
            catch (Exception)
            {
                try                                                             // all files or none; only files of this run are removed
                {
                    foreach (string x in done) { File.Delete(x + ".part"); File.Delete(x); }
                    if (fresh && Directory.Exists(target) && !Directory.EnumerateFileSystemEntries(target).Any()) Directory.Delete(target);
                }
                catch (Exception) { }
                throw;
            }
            say(1, "Finished.");
            return cue;
        }
    }

    public sealed class Window : Form
    {
        readonly TextBox source = new TextBox(), target = new TextBox();
        readonly Button open = new Button(), folder = new Button(), go = new Button(), close = new Button();
        readonly ProgressBar bar = new ProgressBar();
        readonly Label status = new Label();
        readonly BackgroundWorker worker = new BackgroundWorker();
        readonly Patch patch;
        string result;

        public Window(Patch p)
        {
            patch = p;
            Facts f = p.Facts;
            SuspendLayout();
            Text = f.title + " - English Edition " + f.version;
            Font = new Font("Segoe UI", 9f);
            AutoScaleDimensions = new SizeF(96, 96);
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(600, 384);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.White;
            AllowDrop = true;
            Panel head = new Panel { Bounds = new Rectangle(0, 0, 600, 76), BackColor = Color.FromArgb(118, 32, 46) };
            head.Controls.Add(new Label { Text = f.title, Font = new Font("Georgia", 16f, FontStyle.Bold), ForeColor = Color.White, Bounds = new Rectangle(24, 12, 560, 32), UseMnemonic = false });
            head.Controls.Add(new Label { Text = "Unofficial English edition " + f.version + " for PlayStation", ForeColor = Color.FromArgb(240, 220, 200), Bounds = new Rectangle(26, 45, 560, 20) });
            Controls.Add(head);
            Add(new Label { Text = "This program creates an English disc image from a copy of the game that the player owns (" + f.serial + "). The copy is not changed. No game files are included.", UseMnemonic = false }, 24, 90, 552, 38);
            Add(new Label { Text = "&Copy of the game (CUE, BIN or IMG file):" }, 24, 138, 552, 18);
            Add(source, 24, 158, 444, 24);
            Set(open, "&Browse...", 476, 157, 100);
            Add(new Label { Text = "&New folder for the English disc image:" }, 24, 194, 552, 18);
            Add(target, 24, 214, 444, 24);
            Set(folder, "B&rowse...", 476, 213, 100);
            Add(bar, 24, 256, 552, 16);
            Add(status, 24, 280, 552, 50);
            status.UseMnemonic = false;
            Set(go, "Create &image", 356, 340, 110);
            Set(close, "Close", 476, 340, 100);
            go.Enabled = false;
            AcceptButton = go;
            CancelButton = close;
            close.Click += (s, e) => Close();
            open.Click += (s, e) =>
            {
                using (OpenFileDialog d = new OpenFileDialog { Filter = "Disc images (*.cue;*.bin;*.img)|*.cue;*.bin;*.img|All files|*.*", Title = "Copy of the game", RestoreDirectory = true })
                    if (d.ShowDialog(this) == DialogResult.OK) Choose(d.FileName);
            };
            folder.Click += (s, e) =>
            {
                using (FolderBrowserDialog d = new FolderBrowserDialog { Description = "Folder in which the new folder is created" })
                    if (d.ShowDialog(this) == DialogResult.OK) target.Text = Path.Combine(d.SelectedPath, Path.GetFileNameWithoutExtension(patch.Facts.cue_name));
            };
            DragEnter += (s, e) => { if (e.Data.GetDataPresent(DataFormats.FileDrop) && !worker.IsBusy && result == null) e.Effect = DragDropEffects.Copy; };
            DragDrop += (s, e) => { string[] x = (string[])e.Data.GetData(DataFormats.FileDrop); if (x != null && x.Length > 0 && result == null) Choose(x[0]); };
            source.TextChanged += (s, e) => Ready();
            target.TextChanged += (s, e) => Ready();
            go.Click += (s, e) => Start();
            worker.WorkerReportsProgress = true;
            worker.DoWork += (s, e) =>
            {
                string[] a = (string[])e.Argument;
                e.Result = Work.Do(patch, a[0], a[1], (x, t) => worker.ReportProgress((int)(x * 100), t));
            };
            worker.ProgressChanged += (s, e) => { bar.Value = Math.Min(100, e.ProgressPercentage); if (e.UserState != null) Say((string)e.UserState, Color.Black); };
            worker.RunWorkerCompleted += (s, e) => Finished(e);
            FormClosing += (s, e) =>
            {
                if (!worker.IsBusy || e.CloseReason != CloseReason.UserClosing) return;
                e.Cancel = true;
                Say("Please wait until the image is finished.", Color.Black);
            };
            ResumeLayout(true);
        }

        void Add(Control c, int x, int y, int w, int h) { c.Bounds = new Rectangle(x, y, w, h); Controls.Add(c); }
        void Set(Button b, string text, int x, int y, int w) { b.Text = text; b.UseVisualStyleBackColor = true; Add(b, x, y, w, 28); }
        void Say(string text, Color c) { status.ForeColor = c; status.Text = text; }
        void Ready() { go.Enabled = !worker.IsBusy && source.Text.Trim() != "" && target.Text.Trim() != ""; }

        public void Choose(string path)
        {
            source.Text = path;
            if (target.Text == "") target.Text = Path.Combine(Path.GetDirectoryName(Path.GetDirectoryName(path) ?? path) ?? Path.GetDirectoryName(path) ?? "", Path.GetFileNameWithoutExtension(patch.Facts.cue_name));
            Say("", Color.Black);
        }

        void Start()
        {
            if (result != null) { System.Diagnostics.Process.Start("explorer.exe", "/select,\"" + result + "\""); return; }
            string to = target.Text.Trim().Trim('"');
            if (!(to.Length > 3 && (to[1] == ':' && (to[2] == '\\' || to[2] == '/') || to.StartsWith("\\\\"))))
            {
                Say("Enter the new folder with its drive, for example C:\\Games\\The Bistro.", Color.FromArgb(196, 43, 28));
                return;
            }
            foreach (Control c in new Control[] { source, target, open, folder, go, close }) c.Enabled = false;
            worker.RunWorkerAsync(new[] { source.Text.Trim().Trim('"'), to });
        }

        void Finished(RunWorkerCompletedEventArgs e)
        {
            foreach (Control c in new Control[] { source, target, open, folder, go, close }) c.Enabled = true;
            if (e.Error != null)
            {
                bar.Value = 0;
                Say(e.Error is Problem ? e.Error.Message : "The image could not be created: " + e.Error.Message, Color.FromArgb(196, 43, 28));
                return;
            }
            result = (string)e.Result;
            source.Enabled = target.Enabled = open.Enabled = folder.Enabled = false;
            go.Text = "&Open folder";
            Say("The English disc image is ready. Open the CUE file in an emulator:\n" + Path.GetFileName(result), Color.FromArgb(16, 124, 16));
        }

        bool quiet;
        protected override bool ShowWithoutActivation { get { return quiet; } }

        /// <summary>For the documentation and tests: the window as a picture, drawn outside the screen.</summary>
        public void Save(string file, string src, string dst, bool done)
        {
            source.Text = src; target.Text = dst;
            if (done) { bar.Value = 100; result = patch.Facts.cue_name; go.Text = "&Open folder"; Say("The English disc image is ready. Open the CUE file in an emulator:\n" + result, Color.FromArgb(16, 124, 16)); }
            quiet = true;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Location = new Point(-5000, -5000);
            Show();
            Application.DoEvents();
            source.Select(0, 0);
            using (Bitmap b = new Bitmap(Width, Height)) { DrawToBitmap(b, new Rectangle(0, 0, Width, Height)); b.Save(file); }
        }
    }

    static class Program
    {
        [DllImport("kernel32.dll")] static extern bool AttachConsole(int pid);

        [STAThread]
        static int Main(string[] a)
        {
            Patch patch;
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("patch")) patch = new Patch(s);
            Dictionary<string, string> o = new Dictionary<string, string>();
            for (int i = 0; i + 1 < a.Length; i += 2) o[a[i].ToLowerInvariant()] = a[i + 1];
            if (o.ContainsKey("/source") && o.ContainsKey("/out"))
            {
                AttachConsole(-1);
                try { Console.WriteLine("Finished: " + Work.Do(patch, o["/source"], o["/out"], (x, t) => { if (t != null) Console.WriteLine(t); })); return 0; }
                catch (Problem e) { Console.WriteLine(e.Message); return 1; }
                catch (Exception e) { Console.WriteLine(e.GetType().Name + ": " + e.Message); return 2; }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (o.ContainsKey("/picture"))
            {
                string name = Path.GetFileNameWithoutExtension(patch.Facts.cue_name);
                using (Window w = new Window(patch)) w.Save(o["/picture"], "D:\\Games\\The Bistro\\The Bistro (Japan).cue", "D:\\Games\\" + name, a.Length > 2);
                return 0;
            }
            bool dropped = a.Length == 1 && File.Exists(a[0]);                 // a file dropped on the program's icon
            if (a.Length > 0 && !dropped) { AttachConsole(-1); Console.WriteLine("Options: /source <CUE, BIN or IMG file> /out <new folder>"); return 1; }
            Window window = new Window(patch);
            if (dropped) window.Choose(Path.GetFullPath(a[0]));
            Application.Run(window);
            return 0;
        }
    }
}
