// Applies an English patch (tools/ps1/patch.py) to the player's own copy of a PlayStation disc. C# 5, .NET Framework 4.x.
// The program is the same for every game: title, tracks and checksums come from the embedded patch. It never changes the copy, uses no
// network and needs no administrator rights. The method is described in tools/ps1/apply.py, the same program in Python.
//   patcher.exe                                        window (window.cs, window.xaml)
//   patcher.exe /source <copy of the game> /out <new folder> [/format cue|chd|ccd|single]     without a window; exit code 0 = finished, message on the console
// Copies may be CUE with BIN, BIN or IMG, CCD, MDS, NRG, CHD (images.cs), also inside a ZIP, 7Z or RAR archive.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

[assembly: AssemblyTitle(EnglishPatch.App.Title)]
[assembly: AssemblyProduct(EnglishPatch.App.Title)]
[assembly: AssemblyVersion(EnglishPatch.App.Version)]
[assembly: AssemblyFileVersion(EnglishPatch.App.Version)]

namespace EnglishPatch
{
    public sealed class Problem : Exception { public Problem(string text) : base(text) { } }

    public sealed class Track { public string name, sha1, result; public long size; }

    public sealed class Facts
    {
        public string title, version, serial, edition, cue_name, cue;
        public Track[] tracks;
        public Dictionary<string, string> earlier;                              // track 1 of the published versions: checksum and version
        public int[] cover;                                                     // picture on the player's own disc: first sector, bytes, then left, top, width, height
    }

    /// <summary>The patch file and what it does; see tools/ps1/apply.py.</summary>
    public sealed class Patch
    {
        const int Raw = 2352;
        public readonly Facts Facts;
        readonly byte[] numbers, letters, frames;
        int at, letter, frame;

        public long Size { get { return Facts.tracks.Sum(t => t.size); } }

        /// <summary>One patch for each version of the game; they stand one after the other.</summary>
        public static Patch[] All(Stream s)
        {
            byte[] b;
            using (MemoryStream m = new MemoryStream()) { s.CopyTo(m); b = m.ToArray(); }
            List<Patch> all = new List<Patch>();
            for (int p = 0; p < b.Length || p == 0; ) all.Add(new Patch(b, ref p));
            return all.ToArray();
        }

        Patch(byte[] b, ref int p)
        {
            const string magic = "PS1PATCH1\n";
            if (b.Length < p + magic.Length || Encoding.ASCII.GetString(b, p, magic.Length) != magic) throw new Problem("The patch inside this program is damaged.");
            int start = p + magic.Length, end = Array.IndexOf(b, (byte)10, start);
            Facts = new JavaScriptSerializer().Deserialize<Facts>(Encoding.ASCII.GetString(b, start, end - start));
            p = end + 1;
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
            Parity(b, p);
        }

        /// <summary>The last 276 bytes of a sector; in mode 2 the four bytes of the address count as zero.</summary>
        public static void Parity(byte[] b, int p)
        {
            bool two = b[p + 15] == 2;
            byte[] head = new byte[4];
            Buffer.BlockCopy(b, p + 12, head, 0, 4);
            if (two) Array.Clear(b, p + 12, 4);
            Ecc(b, p + 12, p + 2076, 86, 24, 2, 86);
            Ecc(b, p + 12, p + 2248, 52, 43, 86, 88);
            Buffer.BlockCopy(head, 0, b, p + 12, 4);
        }
    }

    /// <summary>The player's copy in memory, checked, with the patch that fits it.</summary>
    public sealed class Loaded { public byte[] disc; public Patch patch; }

    public static class Work
    {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool GetDiskFreeSpaceEx(string folder, out long free, out long total, out long all);

        public const string Filter = "Copies of the game|" + Images.Readable + ";*.zip;*.7z;*.rar|All files|*.*";

        static string Sha(byte[] b, long from, long size)
        {
            using (SHA1 h = SHA1.Create()) return BitConverter.ToString(h.ComputeHash(b, (int)from, (int)size)).Replace("-", "").ToLowerInvariant();
        }

        /// <summary>The patch whose original this copy is.</summary>
        static Patch Choose(byte[] disc, Patch[] fitting)
        {
            string reason = null;                                               // told about the version that fits best
            int best = 0;
            foreach (Patch x in fitting)
            {
                long p = 0;
                int number = 0;
                bool right = true;
                foreach (Track t in x.Facts.tracks)
                {
                    number++;
                    string sha = Sha(disc, p, t.size);
                    p += t.size;
                    if (sha == t.sha1) continue;
                    if (sha == t.result) throw new Problem("This copy is already in English.");
                    if (x.Facts.earlier != null && x.Facts.earlier.ContainsKey(sha)) throw new Problem("This is the English image of version " + x.Facts.earlier[sha] + ". For the update, select the original Japanese copy.");
                    if (number > best)
                    {
                        best = number;
                        reason = "Track " + number + " of this copy differs from the known disc (" + (number > 1 ? x.Facts.serial : string.Join(" / ", fitting.Select(y => y.Facts.serial))) + "). Nothing was written.";
                    }
                    right = false;
                    break;
                }
                if (right) return x;
            }
            throw new Problem(reason);
        }

        static string Number(long n) { return n.ToString("N0", System.Globalization.CultureInfo.InvariantCulture); }

        /// <summary>Reads and checks a copy; one inside an archive is unpacked into a temporary folder first.</summary>
        public static Loaded Load(Patch[] patches, string path, Action<double, string> tell)
        {
            if (!File.Exists(path)) throw new Problem(Directory.Exists(path) ? "This is a folder. Select the disc image in it." : "The file does not exist: " + path);
            Action<double, string> say = (x, t) => { Archive.Go(); tell(x, t); };
            if (!Archive.Is(path)) return One(patches, path, say);
            say(0, "Unpacking the archive...");
            using (Archive box = new Archive(path, patches.Max(x => x.Size), Free))
            {
                string[] found = box.Images;
                if (found.Length == 0) throw new Problem("This archive does not contain a disc image that can be read.");
                Problem first = null;
                foreach (string x in found)                                     // an archive may hold several images
                {
                    try { return One(patches, x, say); }
                    catch (OutOfMemoryException) { throw; }
                    catch (Exception e) { first = first ?? e as Problem ?? new Problem("The disc image in the archive could not be read: " + e.Message); }
                    Archive.Go();
                }
                throw first;
            }
        }

        static long Free(string folder)
        {
            long free, all, total;
            return GetDiskFreeSpaceEx(folder.TrimEnd('\\') + "\\", out free, out all, out total) ? free : long.MaxValue;
        }

        static Loaded One(Patch[] patches, string path, Action<double, string> say)
        {
            try { return Known(patches, path, say); }
            catch (Problem) { throw; }
            catch (IOException) { throw; }
            catch (UnauthorizedAccessException) { throw; }
            catch (OutOfMemoryException) { throw new Problem("There is not enough free memory to read the copy. Close other programs and try again."); }
            catch (Exception) { throw new Problem("This " + Path.GetExtension(path).TrimStart('.').ToUpperInvariant() + " file is damaged or of an unknown kind."); }
        }

        static Loaded Known(Patch[] patches, string path, Action<double, string> say)
        {
            say(0, "Reading the copy of the game...");
            long want = Images.Size(path);
            Patch[] fitting = patches.Where(x => x.Size == want).ToArray();
            if (fitting.Length == 0)
                throw new Problem("This copy cannot be used. All tracks together must have " + string.Join(" or ", patches.Select(x => x.Size).Distinct().OrderBy(x => x).Select(Number)) +
                                  " bytes; this copy has " + Number(want) + ". A complete copy of the disc is needed.");
            byte[] disc = Images.Read(path, x => say(0.8 * x, null));
            say(0.8, "Checking the copy of the game...");
            return new Loaded { disc = disc, patch = Choose(disc, fitting) };
        }

        /// <summary>Refuses a new folder that cannot be used, before the work begins.</summary>
        public static void Check(string target, long want)
        {
            if (File.Exists(target) || Directory.Exists(target) && Directory.EnumerateFileSystemEntries(target).Any())
                throw new Problem("The new folder already contains files. Select another folder.");
            string near = Path.GetFullPath(target);
            while (near != null && !Directory.Exists(near)) near = Path.GetDirectoryName(near);
            if (near == null) throw new Problem("The drive or folder does not exist: " + target);
            if (Free(near) < want + want / 20 + (1 << 20))
                throw new Problem("There is not enough free space for the English disc image.");
        }

        /// <summary>Applies the patch and writes the image. The copy in memory is English afterwards. Returns the file to open.</summary>
        public static string Finish(Loaded copy, string target, string form, Action<double, string> say)
        {
            Facts f = copy.patch.Facts;
            Check(target, copy.disc.Length);
            say(0, "Applying the English text and pictures...");
            copy.patch.Run(copy.disc, (int)f.tracks[0].size, x => say(0.5 * x, null));
            if (Sha(copy.disc, 0, f.tracks[0].size) != f.tracks[0].result) throw new Problem("The result is not correct. Nothing was written.");
            say(0.5, "Writing the English disc image...");
            string open = Images.Write(form, copy.disc, f, target, x => say(0.5 + 0.5 * x, null));
            say(1, "Finished.");
            return open;
        }

        public static string Do(Patch[] patches, string source, string target, string form, Action<double, string> say)
        {
            if (Images.Forms.All(x => x[0] != form)) throw new Problem("Unknown format: " + form + ". Possible are " + string.Join(", ", Images.Forms.Select(x => x[0])) + ".");
            Check(target, patches.Min(x => x.Size));
            Loaded copy = Load(patches, source, (x, t) => say(0.4 * x, t));
            return Finish(copy, target, form, (x, t) => say(0.4 + 0.6 * x, t));
        }
    }

    static class Program
    {
        [DllImport("kernel32.dll")] static extern bool AttachConsole(int pid);

        [STAThread]
        static int Main(string[] a)
        {
            Patch[] patches;
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("patch")) patches = Patch.All(s);
            Dictionary<string, string> o = new Dictionary<string, string>();
            for (int i = 0; i + 1 < a.Length; i += 2) o[a[i].ToLowerInvariant()] = a[i + 1];
            string form;
            if (!o.TryGetValue("/format", out form)) form = "cue";
            if (o.ContainsKey("/source") && o.ContainsKey("/out"))
            {
                AttachConsole(-1);
                try { Console.WriteLine("Finished: " + Work.Do(patches, o["/source"], o["/out"], form.ToLowerInvariant(), (x, t) => { if (t != null) Console.WriteLine(t); })); return 0; }
                catch (Problem e) { Console.WriteLine(e.Message); return 1; }
                catch (Exception e) { Console.WriteLine(e.GetType().Name + ": " + e.Message); return 2; }
            }
            if (o.ContainsKey("/picture")) { new Screen(patches).Save(o["/picture"], o.ContainsKey("/state") ? o["/state"] : "start", o.ContainsKey("/source") ? o["/source"] : null); return 0; }
            string[] dropped = a.TakeWhile(x => !x.StartsWith("/")).ToArray();    // files or a folder dropped on the program's icon
            if (dropped.Length == 0 && a.Length > 0 && !o.ContainsKey("/at")) { AttachConsole(-1); Console.WriteLine("Options: /source <copy of the game> /out <new folder> [/format cue|chd|ccd|single]"); return 1; }
            new Screen(patches).Run(dropped.Length > 0 ? Archive.Pick(dropped) : null, o.ContainsKey("/at") ? int.Parse(o["/at"]) : 0, o.ContainsKey("/area") ? o["/area"] : null);
            return 0;
        }
    }
}
