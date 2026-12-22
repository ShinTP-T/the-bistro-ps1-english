// Disc images: reading CUE+BIN, BIN or IMG, CCD, MDS+MDF, NRG and CHD, writing BIN+CUE (one BIN a track or one for all), CHD and IMG+CCD+SUB. No other program is needed. C# 5.
// Inside the program a disc is one row of 2352-byte sectors, all tracks one after the other, as in the BIN files.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

namespace EnglishPatch
{
    /// <summary>A piece of an image file: sectors of a given size; only the first 2352 bytes of each are used (the rest is subchannel data).</summary>
    public sealed class Piece
    {
        public string file; public long offset, count; public int sector;
        public Piece(string f, long o, int s, long c) { file = f; offset = o; sector = s; count = c; }
    }

    public static class Images
    {
        public const int Raw = 2352;
        public const string Readable = "*.cue;*.bin;*.img;*.ccd;*.mds;*.mdf;*.nrg;*.chd";
        /// <summary>The forms in which the English image can be written: name for /format, title, explanation.</summary>
        public static readonly string[][] Forms =
        {
            new[] { "cue", "BIN + CUE", "The usual form for emulators and for burning a disc." },
            new[] { "chd", "CHD", "Compressed into one file, for many emulators." },
            new[] { "ccd", "IMG + CCD", "The CloneCD form, with subchannel data (SUB)." },
            new[] { "single", "One BIN + CUE", "All tracks in one file, for devices that require it." },
        };
        /// <summary>The form "single" only means something else than "cue" if the disc has several tracks.</summary>
        public static IEnumerable<string[]> FormsFor(IEnumerable<Facts> all) { bool several = all.Any(f => f.tracks.Length > 1); return Forms.Where(x => several || x[0] != "single"); }

        static bool Ends(string path, string e) { return path.EndsWith(e, StringComparison.OrdinalIgnoreCase); }

        // ---------------------------------------------------------------- reading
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

        static string Beside(string path, string ending)
        {
            string other = Path.ChangeExtension(path, ending);
            if (!File.Exists(other)) throw new Problem(Path.GetFileName(other) + " is missing beside " + Path.GetFileName(path) + ".");
            return other;
        }

        static Piece Whole(string f)
        {
            long n = new FileInfo(f).Length;
            if (n % Raw != 0) throw new Problem("This copy cannot be used: " + Path.GetFileName(f) + " does not consist of complete sectors of 2,352 bytes.");
            return new Piece(f, 0, Raw, n / Raw);
        }

        /// <summary>The pieces of the player's copy, in the order of the disc; null for a CHD file.</summary>
        static List<Piece> Open(string path)
        {
            if (!File.Exists(path)) throw new Problem("The file does not exist: " + path);
            if (Ends(path, ".chd")) return null;
            if (Ends(path, ".nrg")) return Nero(path);
            if (Ends(path, ".mdf")) path = Beside(path, ".mds");
            if (Ends(path, ".mds")) return Alcohol(path, Beside(path, ".mdf"));
            if (Ends(path, ".ccd")) return new List<Piece> { Whole(Beside(path, ".img")) };
            string folder = Path.GetDirectoryName(Path.GetFullPath(path)), cue = path;
            if (!Ends(path, ".cue"))
                cue = Directory.GetFiles(folder, "*.cue").FirstOrDefault(c =>
                {
                    return Files(c).Any(x => x.Equals(Path.GetFileName(path), StringComparison.OrdinalIgnoreCase));
                });
            if (cue == null) return new List<Piece> { Whole(path) };
            string[] all = Files(cue);
            if (all.Length == 0) throw new Problem("No tracks were found in this CUE file.");
            foreach (string f in all) if (!Exists(folder, f)) throw new Problem(f + ", named in the CUE file, is missing.");
            return all.Select(f => Whole(Path.Combine(folder, f))).ToList();
        }

        static List<Piece> Alcohol(string mds, string mdf)
        {
            byte[] b = File.ReadAllBytes(mds);
            if (b.Length < 0x70 || Encoding.ASCII.GetString(b, 0, 16) != "MEDIA DESCRIPTOR") throw new Problem("This MDS file cannot be read.");
            if (b[16] != 1) throw new Problem("This MDS file belongs to a newer form of the format (MDS version 2 or MDX), which cannot be read. A copy as BIN and CUE is needed.");
            int session = BitConverter.ToInt32(b, 0x50), blocks = b[session + 10], at = BitConverter.ToInt32(b, session + 20);
            for (int i = 0; i < blocks; i++, at += 80)
            {
                if (b[at + 4] < 1 || b[at + 4] > 99) continue;
                int sector = BitConverter.ToUInt16(b, at + 16);
                long from = BitConverter.ToInt64(b, at + 40);
                if (sector < Raw) throw new Problem("This copy cannot be used: it does not hold complete sectors of 2,352 bytes.");
                return new List<Piece> { new Piece(mdf, from, sector, (new FileInfo(mdf).Length - from) / sector) };
            }
            throw new Problem("No tracks were found in this MDS file.");
        }

        static List<Piece> Nero(string nrg)
        {
            using (FileStream s = File.OpenRead(nrg))
            {
                byte[] tail = Part(s, Math.Max(0, s.Length - 12), 12);
                bool two = Encoding.ASCII.GetString(tail, 0, 4) == "NER5";
                if (!two && Encoding.ASCII.GetString(tail, 4, 4) != "NERO") throw new Problem("This NRG file cannot be read.");
                long at = two ? Big(tail, 4, 8) : Big(tail, 8, 4);
                List<Piece> all = new List<Piece>();
                while (at + 8 <= s.Length)
                {
                    byte[] head = Part(s, at, 8);
                    string name = Encoding.ASCII.GetString(head, 0, 4);
                    int size = (int)Big(head, 4, 4);
                    if (name == "END!") break;
                    if (name == "DAOX" || name == "DAOI")
                    {
                        byte[] b = Part(s, at + 8, size);
                        int w = name == "DAOX" ? 8 : 4;
                        for (int p = 22; p + 18 + 3 * w <= b.Length; p += 18 + 3 * w)
                        {
                            int sector = (int)Big(b, p + 12, 2);
                            long from = Big(b, p + 18 + (all.Count == 0 ? w : 0), w), end = Big(b, p + 18 + 2 * w, w);     // the pause before track 1 is not part of the copy
                            if (sector < Raw) throw new Problem("This copy cannot be used: it does not hold complete sectors of 2,352 bytes.");
                            all.Add(new Piece(nrg, from, sector, (end - from) / sector));
                        }
                    }
                    if (name == "ETN2" || name == "ETNF")                       // written track by track
                    {
                        byte[] b = Part(s, at + 8, size);
                        int w = name == "ETN2" ? 8 : 4;
                        for (int p = 0; p + (w == 8 ? 32 : 20) <= b.Length; p += w == 8 ? 32 : 20)
                        {
                            int mode = (int)Big(b, p + 2 * w, 4), sector = mode >= 5 && mode <= 7 ? Raw : mode >= 0xF && mode <= 0x11 ? 2448 : 0;
                            if (sector == 0) throw new Problem("This copy cannot be used: it does not hold complete sectors of 2,352 bytes.");
                            all.Add(new Piece(nrg, Big(b, p, w), sector, Big(b, p + w, w) / sector));
                        }
                    }
                    at += 8 + size;
                }
                if (all.Count == 0) throw new Problem("No tracks were found in this NRG file.");
                return all;
            }
        }

        static byte[] Part(Stream s, long at, int size)
        {
            if (at < 0 || size < 0 || at + size > s.Length) throw new Problem("This copy is damaged or incomplete.");
            byte[] b = new byte[size];
            s.Position = at;
            for (int p = 0, n; p < size; p += n) if ((n = s.Read(b, p, size - p)) <= 0) throw new Problem("The copy could not be read completely.");
            return b;
        }

        static long Big(byte[] b, int at, int size) { long v = 0; for (int i = 0; i < size; i++) v = v << 8 | b[at + i]; return v; }

        /// <summary>Size of the copy in bytes, all tracks together, without reading it.</summary>
        public static long Size(string path)
        {
            List<Piece> all = Open(path);
            return all == null ? Chd.Open(path).Size : all.Sum(x => x.count) * Raw;
        }

        public static byte[] Read(string path, Action<double> step)
        {
            List<Piece> all = Open(path);
            if (all == null) return Chd.Open(path).Read(step);
            byte[] disc = new byte[all.Sum(x => x.count) * Raw];
            int to = 0;
            foreach (Piece x in all)
                using (FileStream s = new FileStream(x.file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
                {
                    if (x.offset < 0 || x.offset + x.count * x.sector > s.Length) throw new Problem("The copy could not be read completely.");
                    s.Position = x.offset;
                    int many = x.sector == Raw ? 1 << 20 : x.sector;
                    byte[] one = new byte[many];
                    for (long left = x.count * x.sector; left > 0; )
                    {
                        int n = (int)Math.Min(many, left), got = 0;
                        while (got < n) { int k = s.Read(one, got, n - got); if (k <= 0) throw new Problem("The copy could not be read completely."); got += k; }
                        int use = x.sector == Raw ? n : Raw;
                        Buffer.BlockCopy(one, 0, disc, to, use);
                        to += use;
                        left -= n;
                        step((double)to / disc.Length);
                    }
                }
            return disc;
        }

        // ---------------------------------------------------------------- writing
        sealed class Song { public int number, from, frames, pause; public bool audio; }

        /// <summary>Tracks from the CUE text of the patch: every track is a file of its own there.</summary>
        static List<Song> Songs(Facts f)
        {
            List<Song> all = new List<Song>();
            int at = 0, k = 0;
            foreach (Match m in Regex.Matches(f.cue, "TRACK\\s+(\\d+)\\s+(\\S+)([^T]*?INDEX 01\\s+(\\d+):(\\d+):(\\d+))", RegexOptions.Singleline))
            {
                int frames = (int)(f.tracks[k++].size / Raw);
                all.Add(new Song { number = int.Parse(m.Groups[1].Value), audio = m.Groups[2].Value == "AUDIO", from = at, frames = frames,
                                   pause = (int.Parse(m.Groups[4].Value) * 60 + int.Parse(m.Groups[5].Value)) * 75 + int.Parse(m.Groups[6].Value) });
                at += frames;
            }
            if (all.Count != f.tracks.Length) throw new Problem("The patch inside this program is damaged.");
            return all;
        }

        /// <summary>Write the image in one of the forms; all files or none. Returns the file to open.</summary>
        public static string Write(string form, byte[] disc, Facts f, string folder, Action<double> step)
        {
            string stem = Path.Combine(folder, Path.GetFileNameWithoutExtension(f.cue_name)), open = form == "chd" ? stem + ".chd" : form == "ccd" ? stem + ".ccd" : stem + ".cue";
            bool fresh = !Directory.Exists(folder);
            List<string> done = new List<string>(), ready = new List<string>();          // made by this run: parts, finished files
            Func<string, FileStream> make = x => { FileStream s = new FileStream(x + ".part", FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20); done.Add(x); return s; };
            Action<string, string> text = (x, t) => { using (FileStream s = make(x)) { byte[] b = Encoding.ASCII.GetBytes(t.Replace("\r\n", "\n").Replace("\n", "\r\n")); s.Write(b, 0, b.Length); } };
            try
            {
                Directory.CreateDirectory(folder);
                List<Song> songs = Songs(f);
                if (form == "chd")
                    using (FileStream s = make(open)) Chd.Write(s, disc, songs.Select(x => new[] { x.number, x.from, x.frames, x.pause, x.audio ? 1 : 0 }).ToList(), step);
                else if (form == "ccd")
                {
                    using (FileStream s = make(stem + ".img")) Copy(s, disc, 0, disc.Length, 0, 0.8, step);
                    using (FileStream s = make(stem + ".sub")) Subchannel(s, songs, x => step(0.8 + 0.2 * x));
                    text(open, CloneCd(songs));
                }
                else if (form == "single" && songs.Count > 1)
                {
                    using (FileStream s = make(stem + ".bin")) Copy(s, disc, 0, disc.Length, 0, 1, step);
                    text(open, OneFile(f.cue, songs, Path.GetFileName(stem) + ".bin"));
                }
                else
                {
                    long p = 0;
                    foreach (Track t in f.tracks)
                    {
                        using (FileStream s = make(Path.Combine(folder, t.name))) Copy(s, disc, p, t.size, (double)p / disc.Length, (double)t.size / disc.Length, step);
                        p += t.size;
                    }
                    text(open, f.cue);
                }
                foreach (string x in done) { File.Move(x + ".part", x); ready.Add(x); }
                return open;
            }
            catch (Exception)
            {
                foreach (string x in done) try { File.Delete(ready.Contains(x) ? x : x + ".part"); } catch (Exception) { }      // only files of this run
                try
                {
                    if (fresh && Directory.Exists(folder) && !Directory.EnumerateFileSystemEntries(folder).Any()) Directory.Delete(folder);
                }
                catch (Exception) { }
                throw;
            }
        }

        /// <summary>The CUE file for one BIN with all tracks: one FILE line, every time counted from the start of the disc image.</summary>
        static string OneFile(string cue, List<Song> songs, string bin)
        {
            StringBuilder t = new StringBuilder("FILE \"" + bin + "\" BINARY\n");
            int k = -1;
            foreach (string line in cue.Replace("\r", "").Split('\n'))
            {
                if (line.Trim().Length == 0 || Regex.IsMatch(line, "^\\s*FILE\\s")) continue;
                if (Regex.IsMatch(line, "^\\s*TRACK\\s")) k++;
                t.Append(Regex.Replace(line, "(\\d+):(\\d+):(\\d+)\\s*$", m =>
                {
                    int at = songs[k].from + (int.Parse(m.Groups[1].Value) * 60 + int.Parse(m.Groups[2].Value)) * 75 + int.Parse(m.Groups[3].Value);
                    return (at / 4500).ToString("D2") + ":" + (at / 75 % 60).ToString("D2") + ":" + (at % 75).ToString("D2");
                })).Append('\n');
            }
            return t.ToString();
        }

        static void Copy(Stream s, byte[] b, long from, long size, double start, double share, Action<double> step)
        {
            for (long p = 0; p < size; p += 1 << 22) { s.Write(b, (int)(from + p), (int)Math.Min(1 << 22, size - p)); step(start + share * p / size); }
        }

        static byte Bcd(int v) { return (byte)(v / 10 << 4 | v % 10); }

        /// <summary>96 bytes a sector, as CloneCD keeps them: channel P, then Q with number, index and time, R to W empty.</summary>
        static void Subchannel(Stream s, List<Song> songs, Action<double> step)
        {
            int total = songs.Sum(x => x.frames);
            foreach (Song x in songs)
            {
                byte[] b = new byte[x.frames * 96];
                for (int i = 0; i < x.frames; i++)
                {
                    int p = i * 96, time = i < x.pause ? x.pause - 1 - i : i - x.pause, disc = x.from + i + 150;
                    if (i < x.pause) for (int k = 0; k < 12; k++) b[p + k] = 0xFF;
                    byte[] q = { (byte)(x.audio ? 0x01 : 0x41), Bcd(x.number), (byte)(i < x.pause ? 0 : 1), Bcd(time / 4500), Bcd(time / 75 % 60), Bcd(time % 75), 0,
                                 Bcd(disc / 4500), Bcd(disc / 75 % 60), Bcd(disc % 75), 0, 0 };
                    int crc = ~Crc(q, 0, 10, 0);
                    q[10] = (byte)(crc >> 8);
                    q[11] = (byte)crc;
                    Buffer.BlockCopy(q, 0, b, p + 12, 12);
                }
                s.Write(b, 0, b.Length);
                step((double)(x.from + x.frames) / total);
            }
        }

        public static int Crc(byte[] b, int from, int size, int start)
        {
            int c = start;
            for (int i = from; i < from + size; i++) c = (c << 8 ^ Crc16[(c >> 8 ^ b[i]) & 255]) & 0xFFFF;
            return c;
        }

        static readonly int[] Crc16 = Enumerable.Range(0, 256).Select(i => { int c = i << 8; for (int k = 0; k < 8; k++) c = (c << 1 ^ ((c & 0x8000) != 0 ? 0x1021 : 0)) & 0xFFFF; return c; }).ToArray();

        static string CloneCd(List<Song> songs)
        {
            StringBuilder t = new StringBuilder("[CloneCD]\nVersion=3\n[Disc]\nTocEntries=" + (songs.Count + 3) + "\nSessions=1\nDataTracksScrambled=0\nCDTextLength=0\n[Session 1]\nPreGapMode=2\nPreGapSubC=1\n");
            int end = songs.Sum(x => x.frames), n = 0;
            Action<int, int, int, int, int, int> entry = (point, control, minute, second, frame, lba) =>
                t.Append("[Entry " + n++ + "]\nSession=1\nPoint=0x" + point.ToString("x2") + "\nADR=0x01\nControl=0x" + control.ToString("x2") + "\nTrackNo=0\nAMin=0\nASec=0\nAFrame=0\nALBA=-150\nZero=0\nPMin=" + minute +
                         "\nPSec=" + second + "\nPFrame=" + frame + "\nPLBA=" + lba + "\n");
            Song first = songs[0], last = songs[songs.Count - 1];
            entry(0xA0, first.audio ? 0 : 4, first.number, first.audio ? 0 : 0x20, 0, (first.number * 60 + (first.audio ? 0 : 0x20)) * 75 - 150);
            entry(0xA1, last.audio ? 0 : 4, last.number, 0, 0, last.number * 4500 - 150);
            entry(0xA2, last.audio ? 0 : 4, (end + 150) / 4500, (end + 150) / 75 % 60, (end + 150) % 75, end);
            foreach (Song x in songs) { int a = x.from + x.pause + 150; entry(x.number, x.audio ? 0 : 4, a / 4500, a / 75 % 60, a % 75, a - 150); }
            foreach (Song x in songs) t.Append("[TRACK " + x.number + "]\nMODE=" + (x.audio ? 0 : 2) + "\n" + (x.pause > 0 ? "INDEX 0=" + x.from + "\n" : "") + "INDEX 1=" + (x.from + x.pause) + "\n");
            return t.ToString();
        }
    }

    /// <summary>CHD version 5 (the form of MAME's chdman): 8 sectors with 96 bytes subchannel each make a hunk. Written with the codec cdzl; read with cdzl, cdlz and cdfl.</summary>
    public sealed class Chd
    {
        const int Unit = 2448, Per = 8, Hunk = Unit * Per, Raw = 2352;           // as written here; files that are read may have other hunks
        int per = Per, hunk = Hunk;
        string path;
        byte[] map;
        readonly string[] codecs = new string[4];
        int hunks;
        readonly List<int[]> songs = new List<int[]>();                         // first frame in the file, frames, audio

        public long Size { get { return songs.Sum(x => (long)x[1]) * Raw; } }

        static long Big(byte[] b, int at, int size) { long v = 0; for (int i = 0; i < size; i++) v = v << 8 | b[at + i]; return v; }
        static void Put(byte[] b, int at, int size, long v) { for (int i = size - 1; i >= 0; i--, v >>= 8) b[at + i] = (byte)v; }

        static byte[] Part(Stream s, long at, int size)
        {
            if (at < 0 || size < 0 || at + size > s.Length) throw new Problem("This CHD file is damaged.");
            byte[] b = new byte[size];
            s.Position = at;
            for (int p = 0, n; p < size; p += n) if ((n = s.Read(b, p, size - p)) <= 0) throw new Problem("This CHD file is damaged.");
            return b;
        }

        // ---------------------------------------------------------------- reading
        public static Chd Open(string path)
        {
            using (FileStream s = File.OpenRead(path))
            {
                if (s.Length < 124) throw new Problem("This CHD file is damaged.");
                byte[] h = Part(s, 0, 124);
                if (Encoding.ASCII.GetString(h, 0, 8) != "MComprHD") throw new Problem("This is not a CHD file.");
                if (Big(h, 12, 4) != 5 || Big(h, 60, 4) != Unit || Big(h, 56, 4) == 0 || Big(h, 56, 4) % Unit != 0 || Big(h, 56, 4) > 1 << 20)
                    throw new Problem("This kind of CHD file cannot be read. A CHD file made by a current version of chdman (createcd) is needed.");
                Chd c = new Chd { path = path, hunk = (int)Big(h, 56, 4), per = (int)Big(h, 56, 4) / Unit };
                for (int i = 0; i < 4; i++) c.codecs[i] = Encoding.ASCII.GetString(h, 16 + 4 * i, 4);
                c.hunks = (int)((Big(h, 32, 8) + c.hunk - 1) / c.hunk);
                int frame = 0;
                for (long at = Big(h, 48, 8); at != 0; )
                {
                    byte[] m = Part(s, at, 16);
                    string tag = Encoding.ASCII.GetString(m, 0, 4);
                    if (tag == "CHT2" || tag == "CHTR")
                    {
                        string t = Encoding.ASCII.GetString(Part(s, at + 16, (int)Big(m, 5, 3)));
                        int frames = int.Parse(Regex.Match(t, "FRAMES:(\\d+)").Groups[1].Value), pause = tag == "CHT2" ? int.Parse(Regex.Match(t, "PREGAP:(\\d+)").Groups[1].Value) : 0;
                        string type = Regex.Match(t, "TYPE:(\\S+)").Groups[1].Value;
                        if (type != "AUDIO" && !type.EndsWith("_RAW")) throw new Problem("This copy cannot be used: it does not hold complete sectors of 2,352 bytes.");
                        if (pause > 0 && !Regex.IsMatch(t, "PGTYPE:V")) throw new Problem("This CHD file does not hold the pauses between the tracks. Select the CUE file of a complete copy of the disc.");
                        c.songs.Add(new[] { frame, frames, type == "AUDIO" ? 1 : 0 });
                        frame += (frames + 3) / 4 * 4;
                    }
                    at = Big(m, 8, 8);
                }
                if (c.songs.Count == 0) throw new Problem("No tracks were found in this CHD file.");
                if ((frame + c.per - 1) / c.per > c.hunks) throw new Problem("This CHD file is damaged.");
                c.Map(s, Big(h, 40, 8), Big(h, 16, 4) == 0);
                return c;
            }
        }

        /// <summary>12 bytes a hunk: kind, length, place, checksum.</summary>
        void Map(Stream s, long at, bool plain)
        {
            map = new byte[hunks * 12];
            if (plain)
            {
                byte[] list = Part(s, at, hunks * 4);
                for (int i = 0; i < hunks; i++) { map[i * 12] = (byte)(Big(list, i * 4, 4) == 0 ? 11 : 4); Put(map, i * 12 + 1, 3, hunk); Put(map, i * 12 + 4, 6, Big(list, i * 4, 4) * hunk); }      // place 0: nothing but zeros
                return;
            }
            byte[] h = Part(s, at, 16);
            Bits b = new Bits(Part(s, at + 16, (int)Big(h, 0, 4)));
            long place = Big(h, 4, 6);
            int lengths = h[12], selfs = h[13], again = 0, last = 0;
            int[] size = new int[16];
            for (int i = 0; i < 16; )
            {
                int n = b.Read(4);
                if (n != 1) { size[i++] = n; continue; }
                n = b.Read(4);
                if (n == 1) { size[i++] = 1; continue; }
                for (int k = b.Read(4) + 3; k > 0 && i < 16; k--) size[i++] = n;
            }
            Func<int> next = Codes(size, b);
            for (int i = 0; i < hunks; i++)
            {
                if (again > 0) { map[i * 12] = (byte)last; again--; continue; }
                int v = next();
                if (v == 7) { map[i * 12] = (byte)last; again = 2 + next(); }
                else if (v == 8) { map[i * 12] = (byte)last; again = 2 + 16 + (next() << 4); again += next(); }
                else map[i * 12] = (byte)(last = v);
            }
            long self = 0;
            for (int i = 0; i < hunks; i++)
            {
                int p = i * 12, kind = map[p];
                if (kind <= 4)
                {
                    int n = kind == 4 ? hunk : b.Read(lengths);
                    Put(map, p + 1, 3, n);
                    Put(map, p + 4, 6, place);
                    Put(map, p + 10, 2, b.Read(16));
                    place += n;
                }
                else if (kind == 5 || kind == 9 || kind == 10)
                {
                    self = kind == 5 ? b.Read(selfs) : self + kind - 9;
                    map[p] = 5;
                    Put(map, p + 4, 6, self);
                }
                else throw new Problem("This CHD file needs another CHD file and cannot be read.");
            }
            if (Images.Crc(map, 0, map.Length, 0xFFFF) != (int)Big(h, 10, 2)) throw new Problem("This CHD file is damaged.");
        }

        /// <summary>Decoder for canonical codes: longer codes have the lower values.</summary>
        static Func<int> Codes(int[] size, Bits b)
        {
            Dictionary<int, int> found = new Dictionary<int, int>();
            int start = 0;
            for (int n = 32; n > 0; n--)
            {
                for (int i = 0; i < size.Length; i++) if (size[i] == n) found[n << 16 | start++] = i;
                start >>= 1;
            }
            return () =>
            {
                int v = 0, got;
                for (int n = 1; n <= 16; n++) { v = v << 1 | b.Read(1); if (found.TryGetValue(n << 16 | v, out got)) return got; }
                throw new Problem("This CHD file is damaged.");
            };
        }

        public byte[] Read(Action<double> step)
        {
            byte[] disc = new byte[Size];
            byte[] file = File.ReadAllBytes(path);
            int[] to = new int[hunks * per];                                    // place of every frame on the disc, -1 = padding
            bool[] audio = new bool[hunks * per];
            for (int i = 0; i < to.Length; i++) to[i] = -1;
            int at = 0;
            foreach (int[] x in songs) for (int i = 0; i < x[1]; i++) { to[x[0] + i] = at++; audio[x[0] + i] = x[2] == 1; }
            int done = 0;
            try
            {
                Parallel.For(0, hunks, i =>
                {
                    byte[] h = One(file, i, 0);
                    for (int k = 0; k < per; k++)
                    {
                        int n = to[i * per + k];
                        if (n < 0) continue;
                        if (audio[i * per + k]) for (int q = 0; q < Raw; q += 2) { byte v = h[k * Unit + q]; h[k * Unit + q] = h[k * Unit + q + 1]; h[k * Unit + q + 1] = v; }
                        Buffer.BlockCopy(h, k * Unit, disc, n * Raw, Raw);
                    }
                    int count = System.Threading.Interlocked.Increment(ref done);
                    if (count % 400 == 0) lock (songs) step((double)count / hunks);
                });
            }
            catch (AggregateException e)
            {
                Problem p = e.Flatten().InnerExceptions.OfType<Problem>().FirstOrDefault();
                throw p ?? new Problem("This CHD file is damaged.");
            }
            return disc;
        }

        byte[] One(byte[] file, int i, int depth)
        {
            int p = i * 12, kind = map[p], size = (int)Big(map, p + 1, 3);
            long from = Big(map, p + 4, 6);
            if (kind == 5)
            {
                if (from >= hunks || depth > 4) throw new Problem("This CHD file is damaged.");
                return One(file, (int)from, depth + 1);
            }
            if (kind == 11) return new byte[hunk];
            if (from + size > file.Length) throw new Problem("This CHD file is damaged.");
            byte[] h = new byte[hunk];
            if (kind == 4) { Buffer.BlockCopy(file, (int)from, h, 0, hunk); return h; }
            byte[] sectors;
            string codec = codecs[kind];
            int a = (int)from;
            if (codec == "cdfl") sectors = Flac.Decode(file, a, size, per * Raw / 4);
            else if (codec == "cdzl" || codec == "cdlz")
            {
                int bits = (per + 7) / 8, wide = hunk < 65536 ? 2 : 3, start = bits + wide, length = (int)Big(file, a + bits, wide);      // one bit a sector, then the length of the packed sectors
                if (start + length > size) throw new Problem("This CHD file is damaged.");
                sectors = codec == "cdlz" ? Lzma.Decode(file, a + start, length, per * Raw) : Inflate(file, a + start, length, per * Raw);
                for (int k = 0; k < per; k++)
                    if ((file[a + k / 8] >> k % 8 & 1) != 0) { Buffer.BlockCopy(Sync, 0, sectors, k * Raw, 12); Sector.Parity(sectors, k * Raw); }
            }
            else throw new Problem("This CHD file is packed with the method " + codec + ", which cannot be read. A CHD file with the standard methods of chdman (createcd) is needed.");
            for (int k = 0; k < per; k++) Buffer.BlockCopy(sectors, k * Raw, h, k * Unit, Raw);
            return h;                                                           // subchannel data is not needed
        }

        static readonly byte[] Sync = { 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0 };

        static byte[] Inflate(byte[] b, int from, int size, int want)
        {
            byte[] o = new byte[want];
            using (DeflateStream d = new DeflateStream(new MemoryStream(b, from, size), CompressionMode.Decompress))
                for (int p = 0, n; p < want; p += n) if ((n = d.Read(o, p, want - p)) <= 0) throw new Problem("This CHD file is damaged.");
            return o;
        }

        // ---------------------------------------------------------------- writing
        static byte[] Deflate(byte[] b)
        {
            using (MemoryStream m = new MemoryStream())
            {
                using (DeflateStream d = new DeflateStream(m, CompressionLevel.Optimal)) d.Write(b, 0, b.Length);
                return m.ToArray();
            }
        }

        /// <summary>songs: number, first sector, sectors, pause, audio. Every track is filled up to a multiple of 4 sectors.</summary>
        public static void Write(Stream s, byte[] disc, List<int[]> songs, Action<double> step)
        {
            List<int> frames = new List<int>();                                 // sector of the disc, -1 = padding, audio + 2^30
            List<byte[]> notes = new List<byte[]>();
            foreach (int[] x in songs)
            {
                for (int i = 0; i < x[2]; i++) frames.Add(x[1] + i | x[4] << 30);
                while (frames.Count % 4 != 0) frames.Add(-1);
                string t = "TRACK:" + x[0] + " TYPE:" + (x[4] == 1 ? "AUDIO" : "MODE2_RAW") + " SUBTYPE:NONE FRAMES:" + x[2] + " PREGAP:" + x[3] + " PGTYPE:" +
                           (x[3] == 0 ? "MODE1" : x[4] == 1 ? "VAUDIO" : "VMODE2_RAW") + " PGSUB:NONE POSTGAP:0\0";
                notes.Add(Encoding.ASCII.GetBytes(t));
            }
            long logical = (long)frames.Count * Unit;
            int hunks = (int)((logical + Hunk - 1) / Hunk);
            byte[] head = new byte[124];
            s.Write(head, 0, 124);
            long at = 124, note = at;
            using (SHA1 sha = SHA1.Create())
            {
                List<byte[]> marks = new List<byte[]>();
                for (int i = 0; i < notes.Count; i++)
                {
                    byte[] m = new byte[16];
                    Encoding.ASCII.GetBytes("CHT2").CopyTo(m, 0);
                    m[4] = 1;
                    Put(m, 5, 3, notes[i].Length);
                    Put(m, 8, 8, i + 1 < notes.Count ? at + 16 + notes[i].Length : 0);
                    s.Write(m, 0, 16);
                    s.Write(notes[i], 0, notes[i].Length);
                    at += 16 + notes[i].Length;
                    marks.Add(m.Take(4).Concat(sha.ComputeHash(notes[i])).ToArray());
                }
                byte[] map = new byte[hunks * 12];
                long first = at;
                using (SHA1 whole = SHA1.Create())
                {
                    const int Batch = 512;
                    for (int start = 0; start < hunks; start += Batch)
                    {
                        int n = Math.Min(Batch, hunks - start);
                        byte[][] plain = new byte[n][], packed = new byte[n][];
                        Parallel.For(0, n, k => { plain[k] = Gather(disc, frames, start + k); packed[k] = Pack(plain[k]); });
                        for (int k = 0; k < n; k++)
                        {
                            int p = (start + k) * 12;
                            byte[] o = packed[k] ?? plain[k];
                            map[p] = (byte)(packed[k] == null ? 4 : 0);
                            Put(map, p + 1, 3, o.Length);
                            Put(map, p + 4, 6, at);
                            Put(map, p + 10, 2, Images.Crc(plain[k], 0, Hunk, 0xFFFF));
                            s.Write(o, 0, o.Length);
                            at += o.Length;
                            whole.TransformBlock(plain[k], 0, (int)Math.Min(Hunk, logical - (long)(start + k) * Hunk), null, 0);
                        }
                        step((double)(start + n) / hunks);
                    }
                    whole.TransformFinalBlock(new byte[0], 0, 0);
                    Encoding.ASCII.GetBytes("MComprHD").CopyTo(head, 0);
                    Put(head, 8, 4, 124);
                    Put(head, 12, 4, 5);
                    Encoding.ASCII.GetBytes("cdzl").CopyTo(head, 16);
                    Put(head, 32, 8, logical);
                    Put(head, 40, 8, at);
                    Put(head, 48, 8, note);
                    Put(head, 56, 4, Hunk);
                    Put(head, 60, 4, Unit);
                    whole.Hash.CopyTo(head, 64);
                    marks.Sort((x, y) => { for (int i = 0; i < x.Length; i++) if (x[i] != y[i]) return x[i] - y[i]; return 0; });
                    sha.ComputeHash(whole.Hash.Concat(marks.SelectMany(x => x)).ToArray()).CopyTo(head, 84);
                }
                byte[] small = Squeeze(map, hunks, first);
                s.Write(small, 0, small.Length);
            }
            s.Position = 0;
            s.Write(head, 0, 124);
        }

        static byte[] Gather(byte[] disc, List<int> frames, int hunk)
        {
            byte[] h = new byte[Hunk];
            for (int k = 0; k < Per && hunk * Per + k < frames.Count; k++)
            {
                int n = frames[hunk * Per + k];
                if (n < 0) continue;
                bool audio = (n >> 30 & 1) != 0;
                Buffer.BlockCopy(disc, (n & 0x3FFFFFFF) * Raw, h, k * Unit, Raw);
                if (audio) for (int q = k * Unit; q < k * Unit + Raw; q += 2) { byte v = h[q]; h[q] = h[q + 1]; h[q + 1] = v; }      // CHD keeps music with the high byte first
            }
            return h;
        }

        /// <summary>Codec cdzl; null if the hunk does not become smaller. Sync and parity that can be calculated are left out.</summary>
        static byte[] Pack(byte[] h)
        {
            byte[] sectors = new byte[Per * Raw], sub = new byte[Per * 96];
            int left = 0;
            for (int k = 0; k < Per; k++)
            {
                Buffer.BlockCopy(h, k * Unit, sectors, k * Raw, Raw);
                byte[] test = new byte[Raw];
                Buffer.BlockCopy(sectors, k * Raw, test, 0, Raw);
                bool sync = true;
                for (int i = 0; i < 12; i++) sync &= test[i] == Sync[i];
                if (!sync) continue;
                Sector.Parity(test, 0);
                bool same = true;
                for (int i = 2076; i < Raw && same; i++) same = test[i] == sectors[k * Raw + i];
                if (!same) continue;
                left |= 1 << k;
                Array.Clear(sectors, k * Raw, 12);
                Array.Clear(sectors, k * Raw + 2076, 276);
            }
            byte[] a = Deflate(sectors), b = Deflate(sub);
            if (3 + a.Length + b.Length >= Hunk) return null;
            byte[] o = new byte[3 + a.Length + b.Length];
            o[0] = (byte)left;
            Put(o, 1, 2, a.Length);
            a.CopyTo(o, 3);
            b.CopyTo(o, 3 + a.Length);
            return o;
        }

        /// <summary>The map in its packed form: one bit for the kind (0 = packed, 1 = plain), then length and checksum of every hunk.</summary>
        static byte[] Squeeze(byte[] map, int hunks, long first)
        {
            const int Lengths = 15;                                             // a hunk has 19,584 bytes
            List<byte> o = new List<byte>();
            int hold = 0, count = 0;
            Action<int, int> put = (v, n) => { for (int i = n - 1; i >= 0; i--) { hold = hold << 1 | v >> i & 1; if (++count == 8) { o.Add((byte)hold); hold = count = 0; } } };
            for (int i = 0; i < 16; i++) { if (i == 0 || i == 4) { put(1, 4); put(1, 4); } else put(0, 4); }
            for (int i = 0; i < hunks; i++) put(map[i * 12] == 4 ? 1 : 0, 1);
            for (int i = 0; i < hunks; i++) { if (map[i * 12] != 4) put((int)Big(map, i * 12 + 1, 3), Lengths); put((int)Big(map, i * 12 + 10, 2), 16); }
            while (count != 0) put(0, 1);
            byte[] h = new byte[16];
            Put(h, 0, 4, o.Count);
            Put(h, 4, 6, first);
            Put(h, 10, 2, Images.Crc(map, 0, map.Length, 0xFFFF));
            h[12] = Lengths;
            return h.Concat(o).ToArray();
        }
    }

    /// <summary>Bits, highest first.</summary>
    sealed class Bits
    {
        readonly byte[] b;
        int p;
        readonly int end;
        ulong hold;
        int have;
        public Bits(byte[] data) : this(data, 0, data.Length) { }
        public Bits(byte[] data, int from, int size) { b = data; p = from; end = from + size; }

        public int Read(int n)
        {
            if (n == 0) return 0;
            while (have < n) { hold = hold << 8 | (p < end ? b[p] : (byte)0); if (p > end + 8) throw new Problem("This CHD file is damaged."); p++; have += 8; }
            have -= n;
            return (int)(hold >> have & (1UL << n) - 1);
        }

        public int Signed(int n) { int v = Read(n); return n > 0 && v >> n - 1 != 0 ? v - (1 << n) : v; }
        public int Zeros() { int n = 0; while (Read(1) == 0) n++; return n; }
        public void Align() { have -= have % 8; }
    }

    /// <summary>LZMA without a header, as CHD uses it: lc 3, lp 0, pb 2.</summary>
    static class Lzma
    {
        sealed class Coder
        {
            public byte[] b; public int p; public uint range = 0xFFFFFFFF, code;
            public int Bit(ushort[] m, int i)
            {
                uint half = (range >> 11) * m[i];
                int v;
                if (code < half) { range = half; m[i] += (ushort)(2048 - m[i] >> 5); v = 0; }
                else { range -= half; code -= half; m[i] -= (ushort)(m[i] >> 5); v = 1; }
                if (range < 1 << 24) { range <<= 8; code = code << 8 | (p < b.Length ? b[p] : (byte)0); p++; }
                return v;
            }
            public int Direct(int n)
            {
                int v = 0;
                for (; n > 0; n--)
                {
                    range >>= 1;
                    int bit = code >= range ? 1 : 0;
                    if (bit == 1) code -= range;
                    v = v << 1 | bit;
                    if (range < 1 << 24) { range <<= 8; code = code << 8 | (p < b.Length ? b[p] : (byte)0); p++; }
                }
                return v;
            }
            public int Tree(ushort[] m, int from, int bits) { int k = 1; for (int i = 0; i < bits; i++) k = k << 1 | Bit(m, from + k); return k - (1 << bits); }
            public int Back(ushort[] m, int from, int bits) { int k = 1, v = 0; for (int i = 0; i < bits; i++) { int t = Bit(m, from + k); k = k << 1 | t; v |= t << i; } return v; }
        }

        static ushort[] New(int n) { ushort[] m = new ushort[n]; for (int i = 0; i < n; i++) m[i] = 1024; return m; }

        sealed class Lengths
        {
            readonly ushort[] choice = New(2), low = New(16 * 8), mid = New(16 * 8), high = New(256);
            public int Read(Coder c, int place)
            {
                if (c.Bit(choice, 0) == 0) return c.Tree(low, place * 8, 3);
                if (c.Bit(choice, 1) == 0) return 8 + c.Tree(mid, place * 8, 3);
                return 16 + c.Tree(high, 0, 8);
            }
        }

        public static byte[] Decode(byte[] b, int from, int size, int want)
        {
            byte[] o = new byte[want];
            Coder c = new Coder { b = b, p = from + 1 };
            for (int i = 0; i < 4; i++) c.code = c.code << 8 | b[c.p++];
            ushort[] match = New(12 * 16), rep = New(12), rep0 = New(12), rep1 = New(12), rep2 = New(12), rep0Long = New(12 * 16), literal = New(0x300 * 8), slot = New(4 * 64), special = New(128), align = New(16);
            Lengths first = new Lengths(), again = new Lengths();
            int state = 0, r0 = 0, r1 = 0, r2 = 0, r3 = 0, at = 0;
            while (at < want)
            {
                int place = at & 3, n;
                if (c.Bit(match, state * 16 + place) == 0)
                {
                    int m = 0x300 * ((at > 0 ? o[at - 1] : 0) >> 5), k = 1;
                    if (state >= 7)
                    {
                        int old = o[at - r0 - 1];
                        while (k < 0x100)
                        {
                            int e = old >> 7 & 1;
                            old <<= 1;
                            int t = c.Bit(literal, m + (1 + e << 8) + k);
                            k = k << 1 | t;
                            if (e != t) break;
                        }
                    }
                    while (k < 0x100) k = k << 1 | c.Bit(literal, m + k);
                    o[at++] = (byte)k;
                    state = state < 4 ? 0 : state < 10 ? state - 3 : state - 6;
                    continue;
                }
                if (c.Bit(rep, state) != 0)
                {
                    if (c.Bit(rep0, state) == 0)
                    {
                        if (c.Bit(rep0Long, state * 16 + place) == 0)
                        {
                            state = state < 7 ? 9 : 11;
                            if (r0 >= at) throw new Problem("This CHD file is damaged.");
                            o[at] = o[at - r0 - 1];
                            at++;
                            continue;
                        }
                    }
                    else
                    {
                        int d;
                        if (c.Bit(rep1, state) == 0) d = r1;
                        else { if (c.Bit(rep2, state) == 0) d = r2; else { d = r3; r3 = r2; } r2 = r1; }
                        r1 = r0;
                        r0 = d;
                    }
                    n = again.Read(c, place);
                    state = state < 7 ? 8 : 11;
                }
                else
                {
                    r3 = r2; r2 = r1; r1 = r0;
                    n = first.Read(c, place);
                    state = state < 7 ? 7 : 10;
                    int d = c.Tree(slot, Math.Min(n, 3) * 64, 6);
                    if (d < 4) r0 = d;
                    else
                    {
                        int bits = (d >> 1) - 1;
                        r0 = (2 | d & 1) << bits;
                        if (d < 14) r0 += c.Back(special, r0 - d, bits);
                        else { r0 += c.Direct(bits - 4) << 4; r0 += c.Back(align, 0, 4); }
                        if (r0 == -1) break;                                    // mark of the end
                    }
                }
                if (r0 >= at || r0 < 0) throw new Problem("This CHD file is damaged.");
                for (n += 2; n > 0 && at < want; n--, at++) o[at] = o[at - r0 - 1];
            }
            if (at != want) throw new Problem("This CHD file is damaged.");
            return o;
        }
    }

    /// <summary>FLAC frames without a file head: 16 bits, two channels; the result has the high byte first, as CHD keeps music.</summary>
    static class Flac
    {
        public static byte[] Decode(byte[] b, int from, int size, int want)
        {
            byte[] o = new byte[want * 4];
            Bits s = new Bits(b, from, size);
            int done = 0;
            while (done < want)
            {
                if (s.Read(14) != 0x3FFE) throw new Problem("This CHD file is damaged.");
                s.Read(2);
                int block = s.Read(4), rate = s.Read(4), channels = s.Read(4);
                s.Read(4);
                int more = s.Read(8);                                           // frame number, 1 to 7 bytes
                for (int k = more < 0x80 ? 0 : more < 0xE0 ? 1 : more < 0xF0 ? 2 : more < 0xF8 ? 3 : more < 0xFC ? 4 : more < 0xFE ? 5 : 6; k > 0; k--) s.Read(8);
                int n = block == 1 ? 192 : block < 6 ? 576 << block - 2 : block == 6 ? s.Read(8) + 1 : block == 7 ? s.Read(16) + 1 : 256 << block - 8;
                if (rate == 12) s.Read(8); else if (rate == 13 || rate == 14) s.Read(16);
                s.Read(8);
                if (channels != 1 && (channels < 8 || channels > 10)) throw new Problem("This CHD file is damaged.");
                int[] x = Channel(s, n, channels == 9 ? 17 : 16), y = Channel(s, n, channels == 8 || channels == 10 ? 17 : 16);
                s.Align();
                s.Read(16);
                for (int i = 0; i < n && done < want; i++, done++)
                {
                    int l = x[i], r = y[i];
                    if (channels == 8) r = l - r;
                    else if (channels == 9) l = l + r;
                    else if (channels == 10) { int m = l << 1 | r & 1; l = m + r >> 1; r = m - r >> 1; }
                    o[done * 4] = (byte)(l >> 8); o[done * 4 + 1] = (byte)l; o[done * 4 + 2] = (byte)(r >> 8); o[done * 4 + 3] = (byte)r;
                }
            }
            return o;
        }

        static int[] Channel(Bits s, int n, int bits)
        {
            s.Read(1);
            int kind = s.Read(6), waste = s.Read(1) == 1 ? s.Zeros() + 1 : 0;
            bits -= waste;
            int[] x = new int[n];
            if (kind == 0) { int v = s.Signed(bits); for (int i = 0; i < n; i++) x[i] = v; }
            else if (kind == 1) for (int i = 0; i < n; i++) x[i] = s.Signed(bits);
            else if (kind >= 8 && kind <= 12)
            {
                int order = kind - 8;
                for (int i = 0; i < order; i++) x[i] = s.Signed(bits);
                Rest(s, x, order);
                for (int i = order; i < n; i++)
                    x[i] += order == 0 ? 0 : order == 1 ? x[i - 1] : order == 2 ? 2 * x[i - 1] - x[i - 2] : order == 3 ? 3 * x[i - 1] - 3 * x[i - 2] + x[i - 3] : 4 * x[i - 1] - 6 * x[i - 2] + 4 * x[i - 3] - x[i - 4];
            }
            else if (kind >= 32)
            {
                int order = kind - 31;
                for (int i = 0; i < order; i++) x[i] = s.Signed(bits);
                int precision = s.Read(4) + 1, shift = s.Signed(5);
                int[] c = new int[order];
                for (int i = 0; i < order; i++) c[i] = s.Signed(precision);
                Rest(s, x, order);
                for (int i = order; i < n; i++) { long v = 0; for (int k = 0; k < order; k++) v += (long)c[k] * x[i - 1 - k]; x[i] += (int)(v >> shift); }
            }
            else throw new Problem("This CHD file is damaged.");
            if (waste > 0) for (int i = 0; i < n; i++) x[i] <<= waste;
            return x;
        }

        static void Rest(Bits s, int[] x, int order)
        {
            int wide = s.Read(2) == 1 ? 5 : 4, parts = s.Read(4), i = order;
            for (int p = 0; p < 1 << parts; p++)
            {
                int end = (x.Length >> parts) * (p + 1), k = s.Read(wide);
                if (k == (1 << wide) - 1) { k = s.Read(5); for (; i < end; i++) x[i] = s.Signed(k); }
                else for (; i < end; i++) { int v = s.Zeros() << k | s.Read(k); x[i] = v >> 1 ^ -(v & 1); }
            }
        }
    }
}
