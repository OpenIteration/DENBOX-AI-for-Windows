using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace Denbox;

/// A picture in memory: four bytes a point, blue, green, red and one that means nothing.
readonly struct GamePicture(IntPtr at, int wide, int high, int stride) {
  public IntPtr At => at;
  public int Wide => wide;
  public int High => high;
  public int Stride => stride;

  /// A copy that can be kept.
  public Bitmap Copy() {
    var made = new Bitmap(wide, high, PixelFormat.Format32bppRgb);
    var data = made.LockBits(new(0, 0, wide, high), ImageLockMode.WriteOnly, PixelFormat.Format32bppRgb);
    try {
      var row = new byte[wide * 4];
      for (var y = 0; y < high; y++) {
        Marshal.Copy(at + y * stride, row, 0, row.Length);
        Marshal.Copy(row, 0, data.Scan0 + y * data.Stride, row.Length);
      }
    }
    finally { made.UnlockBits(data); }
    return made;
  }
}

/// What is seen of the approved window: a ring of small pictures for the part that plays. Pictures stay in memory, and the service gets a handle that can only read. As game/eyes.swift of the Mac app.
sealed class GameEyes(Action<Said> tell, Action<long, long> saw) {
  public const int Slots = 4, Black = 1, Same = 2, Resized = 4;
  readonly object gate = new();
  readonly HashSet<string> told = [];
  SharedMemory? ring;
  int slot, boxW, boxH;
  byte[] before = [];
  (int W, int H) was;
  long seq, newest, arrived, blackSince;

  public int Stride { get { lock (gate) return slot; } }

  /// The size of a picture that fits into a box, never larger than it is.
  internal static (int W, int H) Fit(int w, int h, int boxW, int boxH) {
    var k = Math.Min(1.0, Math.Min((double)boxW / Math.Max(1, w), (double)boxH / Math.Max(1, h)));
    return (Math.Min(boxW, Math.Max(1, (int)Math.Round(w * k))), Math.Min(boxH, Math.Max(1, (int)Math.Round(h * k))));
  }

  /// The picture in a smaller size as red, green and blue. Each point is the middle of up to sixteen points of the large one, which is enough here and quick also for a very large window.
  internal static byte[] Shrink(GamePicture p, int w, int h) {
    int across = Math.Min(4, Math.Max(1, p.Wide / w)), down = Math.Min(4, Math.Max(1, p.High / h)), n = across * down;
    var at = new int[w * across];
    for (var x = 0; x < w; x++) for (var k = 0; k < across; k++) at[x * across + k] = Math.Min(p.Wide - 1, (int)((x + (k + .5) / across) * p.Wide / w)) * 4;
    byte[] row = new byte[p.Wide * 4], rgb = new byte[w * h * 3];
    var sum = new int[w * 3];
    for (var y = 0; y < h; y++) {
      Array.Clear(sum, 0, sum.Length);
      for (var k = 0; k < down; k++) {
        Marshal.Copy(p.At + Math.Min(p.High - 1, (int)((y + (k + .5) / down) * p.High / h)) * p.Stride, row, 0, row.Length);
        for (int x = 0, j = 0; x < sum.Length; x += 3) for (var i = 0; i < across; i++, j++) { var o = at[j]; sum[x] += row[o + 2]; sum[x + 1] += row[o + 1]; sum[x + 2] += row[o]; }
      }
      for (var x = 0; x < sum.Length; x++) rgb[y * sum.Length + x] = (byte)((sum[x] + n / 2) / n);
    }
    return rgb;
  }

  static bool Dark(byte[] rgb) { foreach (var b in rgb) if (b > 10) return false; return true; }
  static bool Equal(byte[] a, byte[] b) { if (a.Length != b.Length) return false; for (var i = 0; i < a.Length; i++) if (a[i] != b[i]) return false; return true; }

  /// A new ring for pictures of at most w × h, and its handle in the process that may read it.
  public long Open(int w, int h, IntPtr reader) {
    lock (gate) {
      Shut();
      slot = (64 + w * h * 3 + 63) / 64 * 64;
      ring = new(slot * Slots);
      (boxW, boxH, arrived, blackSince) = (w, h, GameClock.Now, 0);
      told.Clear();
      try { return ring.Give(reader, false); } catch (System.ComponentModel.Win32Exception) { Shut(); throw; }
    }
  }
  public void Close() { lock (gate) Shut(); }
  void Shut() { ring?.Dispose(); ring = null; before = []; was = (0, 0); }

  /// A picture from the capture. `captured`: when it stood on the screen. One that is not newer than the last is dropped. Its number, or 0.
  public long Take(GamePicture p, long captured, bool resized = false) {
    long number;
    List<Said> news;
    lock (gate) {
      var now = arrived = GameClock.Now;
      if (ring == null || captured <= newest || captured > now + 50 * GameClock.Ms || p.Wide < 1 || p.High < 1) return 0;
      var (w, h) = Fit(p.Wide, p.High, boxW, boxH);
      var rgb = Shrink(p, w, h);
      var changed = was != (0, 0) && was != (w, h) || resized;
      var black = Dark(rgb);
      var flags = (black ? Black : 0) | (was == (w, h) && Equal(rgb, before) ? Same : 0) | (changed ? Resized : 0);
      (before, was) = (rgb, (w, h));
      number = Put(captured, now, flags);
      news = Weigh(now, black, changed);
    }
    saw(number, captured);
    foreach (var e in news) tell(e);
    return number;
  }

  /// Nothing changed since the last picture. That is news too: what was seen is still so, at this time.
  public long Still(long captured) {
    long number;
    List<Said> news;
    lock (gate) {
      var now = arrived = GameClock.Now;
      if (ring == null || before.Length == 0 || captured <= newest || captured > now + 50 * GameClock.Ms) return 0;
      var black = Dark(before);
      number = Put(captured, now, Same | (black ? Black : 0));
      news = Weigh(now, black, false);
    }
    saw(number, captured);
    foreach (var e in news) tell(e);
    return number;
  }

  /// One slot: 64 bytes, then the points. Its number is 0 while it is being written, so a reader that comes in between looks again.
  long Put(long captured, long now, int flags) {
    seq++; newest = captured;
    var at = ring!.At + (int)(seq % Slots) * slot;
    Marshal.WriteInt64(at, 8, 0);
    Thread.MemoryBarrier();
    Marshal.WriteInt32(at, 0, 0x47584244);   // DBXG
    Marshal.WriteInt32(at, 4, 1);
    Marshal.WriteInt64(at, 16, captured);
    Marshal.WriteInt64(at, 24, now);
    Marshal.WriteInt32(at, 32, was.W);
    Marshal.WriteInt32(at, 36, was.H);
    Marshal.WriteInt32(at, 40, flags);
    Marshal.Copy(before, 0, at + 64, before.Length);
    Thread.MemoryBarrier();
    Marshal.WriteInt64(at, 8, seq);
    return seq;
  }

  List<Said> Weigh(long now, bool black, bool resized) {
    List<Said> news = [];
    if (resized) news.Add(new() { ["event"] = "resized", ["at"] = now, ["w"] = was.W, ["h"] = was.H });
    told.Remove("frozen");
    if (!black) { blackSince = 0; told.Remove("black"); }
    else if (blackSince == 0) blackSince = now;
    else if (now - blackSince > 1000 * GameClock.Ms && told.Add("black")) news.Add(new() { ["event"] = "black", ["at"] = now });
    return news;
  }

  /// Asked a few times a second: whether pictures still come at all. A game that stands still is not frozen, see Still().
  public void Check() {
    var now = GameClock.Now;
    lock (gate) if (ring == null || now - arrived <= 1000 * GameClock.Ms || !told.Add("frozen")) return;
    tell(new() { ["event"] = "frozen", ["at"] = now });
  }

  // ---- a closer look

  /// A part of a picture, given in 0 to 1 from the top left, or null when nothing is left of it.
  internal static Rectangle? Part(Size whole, double x, double y, double w, double h) {
    int left = (int)Math.Floor(x * whole.Width), top = (int)Math.Floor(y * whole.Height);
    int right = Math.Min(whole.Width, (int)Math.Ceiling((x + w) * whole.Width)), foot = Math.Min(whole.Height, (int)Math.Ceiling((y + h) * whole.Height));
    return right - left > 1 && foot - top > 1 ? new Rectangle(left, top, right - left, foot - top) : null;
  }

  internal static Bitmap Scaled(Bitmap from, Rectangle part, int w, int h) {
    var made = new Bitmap(w, h, PixelFormat.Format32bppRgb);
    using var g = Graphics.FromImage(made);
    using var edge = new ImageAttributes();
    edge.SetWrapMode(WrapMode.TileFlipXY);   // or the edges fade
    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
    g.PixelOffsetMode = PixelOffsetMode.HighQuality;
    g.CompositingMode = CompositingMode.SourceCopy;
    g.DrawImage(from, new Rectangle(0, 0, w, h), part.X, part.Y, part.Width, part.Height, GraphicsUnit.Pixel, edge);
    return made;
  }

  /// PNG of at most `most` points across and 700,000 bytes, which fits into one line of the service. It is made smaller until it does.
  internal static (byte[] Raw, int W, int H)? Png(Bitmap from, Rectangle part, int most) {
    for (var w = Math.Min(most, part.Width); w >= 16; w = w * 7 / 10) {
      var h = Math.Max(1, (int)Math.Round((double)part.Height * w / part.Width));
      if (h > 9000) continue;
      using var small = Scaled(from, part, w, h);
      using var plain = small.Clone(new Rectangle(0, 0, w, h), PixelFormat.Format24bppRgb);
      using var raw = new MemoryStream();
      plain.Save(raw, ImageFormat.Png);
      if (raw.Length <= 700_000) return (raw.ToArray(), w, h);
    }
    return null;
  }
}
