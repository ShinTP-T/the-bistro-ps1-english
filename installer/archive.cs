// Copies inside a ZIP, 7Z or RAR archive: only the disc images are unpacked, into a temporary folder of this program that is removed again. C# 5.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;

namespace EnglishPatch
{
    public sealed class Archive : IDisposable
    {
        const string Mark = "EnglishPatch-";
        static readonly string[] Endings = { ".zip", ".7z", ".rar" };
        /// <summary>Disc images, the best choice first; the others only belong to one of them.</summary>
        static readonly string[] Order = { ".cue", ".chd", ".ccd", ".mds", ".nrg", ".zip", ".7z", ".rar", ".img", ".bin" }, Parts = { ".cue", ".chd", ".ccd", ".mds", ".mdf", ".nrg", ".img", ".bin" };
        const string Locked = "This archive is protected with a password. Unpack it with 7-Zip or a similar program and select the disc image inside.";

        readonly string folder;
        readonly FileStream held;                                               // open as long as this program uses the folder
        static volatile bool stop;
        static Process child;
        static readonly object turn = new object();

        public static bool Is(string path) { return Endings.Contains(Path.GetExtension(path).ToLowerInvariant()); }

        /// <summary>Ends reading and unpacking soon; the temporary folder is removed on the way out.</summary>
        public static void Stop()
        {
            stop = true;
            lock (turn) if (child != null) try { child.Kill(); } catch (Exception) { }
        }

        public static void Go() { if (stop) throw new Problem("Stopped."); }

        static int Rank(string path) { int i = Array.IndexOf(Order, Path.GetExtension(path).ToLowerInvariant()); return i < 0 ? 99 : i; }

        /// <summary>The best of several dropped files or of the files in a dropped folder; null if there is nothing.</summary>
        public static string Pick(IEnumerable<string> dropped)
        {
            string[] all = dropped.ToArray();
            if (all.Length == 1 && File.Exists(all[0])) return all[0];
            List<string> files = new List<string>();
            foreach (string x in all)
                try { if (Directory.Exists(x)) files.AddRange(Directory.GetFiles(x)); else files.Add(x); } catch (Exception) { }
            return files.Where(x => Rank(x) < 99).OrderBy(Rank).ThenBy(x => x, StringComparer.OrdinalIgnoreCase).FirstOrDefault() ?? files.FirstOrDefault() ?? all.FirstOrDefault();
        }

        public Archive(string path, long room, Func<string, long> free)
        {
            string temp = Path.GetTempPath();
            Sweep(temp);
            folder = Path.Combine(temp, Mark + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(folder);
            held = new FileStream(Path.Combine(folder, "in-use"), FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None);
            try
            {
                bool zip = path.EndsWith(".zip", StringComparison.OrdinalIgnoreCase);
                Func<long, bool> tight = need => free(folder) < need + (1 << 24);
                Problem full = new Problem("There is not enough free space on drive " + Path.GetPathRoot(folder).TrimEnd('\\') + " for unpacking the archive.");
                if (tight(room)) throw full;
                try { if (zip && Zip(path, need => { if (tight(need)) throw full; })) return; }
                catch (InvalidDataException) { }                                // a method that .NET does not know: other programs may
                Go();
                if (Other(path)) return;
                Go();
                if (tight(0)) throw full;
                throw new Problem("This archive could not be unpacked. Unpack it with 7-Zip or a similar program and select the disc image inside.");
            }
            catch (Exception) { Dispose(); throw; }
        }

        /// <summary>Images in the archive, the best first.</summary>
        public string[] Images
        {
            get { return Directory.GetFiles(folder, "*", SearchOption.AllDirectories).Where(x => Rank(x) < 99 && !Is(x)).OrderBy(Rank).ThenBy(x => x, StringComparer.OrdinalIgnoreCase).ToArray(); }
        }

        public void Dispose()
        {
            held.Dispose();
            Remove(folder);
        }

        static void Remove(string folder)
        {
            for (int turns = 0; turns < 10; turns++)
                try
                {
                    foreach (string x in Directory.GetFiles(folder, "*", SearchOption.AllDirectories)) File.SetAttributes(x, FileAttributes.Normal);      // archives keep the mark "read-only"
                    Directory.Delete(folder, true);
                    return;
                }
                catch (DirectoryNotFoundException) { return; }
                catch (Exception) { System.Threading.Thread.Sleep(100); }       // a program that was just stopped still holds a file
        }

        /// <summary>Folders of earlier runs that were ended from outside; those in use are held open by their program.</summary>
        static void Sweep(string temp)
        {
            try
            {
                foreach (string x in Directory.GetDirectories(temp, Mark + "*"))
                {
                    string mark = Path.Combine(x, "in-use");
                    if (!File.Exists(mark)) continue;
                    try { using (new FileStream(mark, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { } } catch (Exception) { continue; }
                    Remove(x);
                }
            }
            catch (Exception) { }
        }

        // ---------------------------------------------------------------- ZIP
        sealed class Entry { public int flags; public byte[] name; }

        /// <summary>The list at the end of a ZIP file: .NET shows neither the password mark nor the coding of the names. Null for very large archives.</summary>
        static List<Entry> Directory_(string path)
        {
            using (FileStream s = File.OpenRead(path))
            using (BinaryReader r = new BinaryReader(s))
            {
                int size = (int)Math.Min(s.Length, 65557);
                s.Position = s.Length - size;
                byte[] b = r.ReadBytes(size);
                int p = size - 22;
                while (p >= 0 && BitConverter.ToUInt32(b, p) != 0x06054B50) p--;
                if (p < 0) return null;
                int count = BitConverter.ToUInt16(b, p + 10);
                uint at = BitConverter.ToUInt32(b, p + 16);
                if (count == 0xFFFF || at == 0xFFFFFFFF || at > s.Length) return null;
                s.Position = at;
                List<Entry> all = new List<Entry>();
                for (int i = 0; i < count; i++)
                {
                    byte[] h = r.ReadBytes(46);
                    if (h.Length < 46 || BitConverter.ToUInt32(h, 0) != 0x02014B50) return null;
                    all.Add(new Entry { flags = BitConverter.ToUInt16(h, 8), name = r.ReadBytes(BitConverter.ToUInt16(h, 28)) });
                    s.Position += BitConverter.ToUInt16(h, 30) + BitConverter.ToUInt16(h, 32);
                }
                return all;
            }
        }

        static string Name(Entry e, string own)
        {
            if (e == null || (e.flags & 0x800) != 0) return own;
            foreach (int page in new[] { 65001, 932 })                          // Japanese programs write Shift JIS without saying so
                try { return Encoding.GetEncoding(page, EncoderFallback.ExceptionFallback, DecoderFallback.ExceptionFallback).GetString(e.name); } catch (DecoderFallbackException) { }
            return own;
        }

        bool Zip(string path, Action<long> need)
        {
            List<Entry> list = Directory_(path);
            using (ZipArchive z = ZipFile.OpenRead(path))
            {
                if (list != null && list.Count != z.Entries.Count) list = null;
                List<KeyValuePair<ZipArchiveEntry, string>> wanted = new List<KeyValuePair<ZipArchiveEntry, string>>();
                List<string> folders = new List<string>(), taken = new List<string>();
                for (int i = 0; i < z.Entries.Count; i++)
                {
                    string[] name = Name(list == null ? null : list[i], z.Entries[i].FullName).Split('/', '\\');
                    string last = string.Join("_", name.Last().Split(Path.GetInvalidFileNameChars())).Trim(), within = string.Join("/", name.Take(name.Length - 1)).ToLowerInvariant();
                    if (!Parts.Contains(Path.GetExtension(last).ToLowerInvariant())) continue;
                    if (list != null && (list[i].flags & 1) != 0) throw new Problem(Locked);
                    if (!folders.Contains(within)) folders.Add(within);         // every folder of the archive becomes a numbered one: no name from outside makes a path
                    string to = Path.Combine(folder, folders.IndexOf(within).ToString(), last);
                    if (taken.Contains(to.ToLowerInvariant())) continue;
                    taken.Add(to.ToLowerInvariant());
                    wanted.Add(new KeyValuePair<ZipArchiveEntry, string>(z.Entries[i], to));
                }
                need(wanted.Sum(x => x.Key.Length));
                byte[] b = new byte[1 << 20];
                foreach (KeyValuePair<ZipArchiveEntry, string> x in wanted)
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(x.Value));
                    using (Stream from = x.Key.Open())
                    using (FileStream to = File.Create(x.Value))
                        for (int n; (n = from.Read(b, 0, b.Length)) > 0; ) { Go(); to.Write(b, 0, n); }
                }
                return true;
            }
        }

        // ---------------------------------------------------------------- 7Z and RAR: 7-Zip if it is installed, else the tar program of Windows
        bool Other(string path)
        {
            string seven = new[] { "ProgramW6432", "ProgramFiles", "ProgramFiles(x86)" }.Select(Environment.GetEnvironmentVariable).Where(x => !string.IsNullOrEmpty(x))
                .Select(x => Path.Combine(x, "7-Zip", "7z.exe")).FirstOrDefault(File.Exists);
            string said;
            if (seven != null)
            {
                string only = string.Concat(Parts.Select(x => " \"-ir!*" + x + "\""));
                if (Start(seven, "x -y -bd -p- \"-o" + Path.Combine(folder, "7") + "\"" + only + " -- \"" + path + "\"", out said)) return true;
                if (said.IndexOf("password", StringComparison.OrdinalIgnoreCase) >= 0 || said.IndexOf("encrypted", StringComparison.OrdinalIgnoreCase) >= 0) throw new Problem(Locked);
                Go();
            }
            string tar = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "tar.exe"), name = path;
            if (!File.Exists(tar)) return false;
            if (path.Any(x => x > 126)) File.Copy(path, Path.Combine(folder, name = "archive.tmp"));                 // tar does not find names in other scripts
            bool good = Start(tar, "-x -f \"" + name + "\"", out said);
            if (!good && (said.IndexOf("passphrase", StringComparison.OrdinalIgnoreCase) >= 0 || said.IndexOf("encrypt", StringComparison.OrdinalIgnoreCase) >= 0)) throw new Problem(Locked);
            return good;
        }

        bool Start(string program, string arguments, out string said)
        {
            StringBuilder text = new StringBuilder();
            using (Process p = new Process())
            {
                p.StartInfo = new ProcessStartInfo(program, arguments) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true, WorkingDirectory = folder };
                DataReceivedEventHandler add = (s, e) => { lock (text) if (e.Data != null && text.Length < 20000) text.AppendLine(e.Data); };
                p.OutputDataReceived += add;
                p.ErrorDataReceived += add;
                lock (turn) { Go(); p.Start(); child = p; }
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                try { p.StandardInput.Close(); } catch (IOException) { }        // a question for a password gets no answer
                p.WaitForExit();
                lock (turn) child = null;
                lock (text) said = text.ToString();
                return p.ExitCode == 0;
            }
        }
    }
}
