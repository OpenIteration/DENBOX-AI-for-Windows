using System.Collections.Concurrent;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Denbox.Tests;

/// Games, without touching anything of this PC. REAL: the lease, the watchdog, the second process, the messages, the ring of pictures. MADE UP: the window, its pictures, the person, and the events:
/// they go into a list. Nothing here sends a key, listens to one or opens a window. What only real windows can show is in GameLive.cs.
static partial class Checks {
  /// Writes down what would have been sent, in a list and if asked in a file, so that it can be read after the process is gone.
  sealed class GameLedger(string? file = null) : IGameSink {
    readonly object gate = new();
    readonly List<(long Ns, string Kind, int Place, bool Down)> list = [];
    readonly StreamWriter? paper = file == null ? null : new(new FileStream(file, FileMode.Append, FileAccess.Write, FileShare.ReadWrite)) { AutoFlush = true };
    int fails;
    public void Spoil(int n) { lock (gate) fails = n; }
    public (long Ns, string Kind, int Place, bool Down)[] All { get { lock (gate) return [.. list]; } }
    bool Note(string kind, int place, bool down) {
      lock (gate) {
        if (fails > 0) { fails--; return false; }
        list.Add((GameClock.Now, kind, place, down));
        paper?.WriteLine($"{GameClock.Now} {kind} {place} {(down ? 1 : 0)}");
        return true;
      }
    }
    public (IntPtr Window, uint Thread) Only { get; set; }
    public (IntPtr Window, uint Thread) Part() => (new(77), 5);
    public bool Press(int place, bool down) => Note(Only.Window == IntPtr.Zero ? "key" : "message", place, down);
    public bool Move(int dx, int dy) => Note("move", 0, false);
    public bool Point(double x, double y) => Note("point", 0, false);
    public bool Wheel(int dx, int dy) => Note("wheel", 0, false);
  }

  /// Red above, green below, a white block that walks to the right, black words on a white sign.
  static void GamePaint(Graphics g, Size s, int n, string words) {
    g.Clear(Color.FromArgb(200, 25, 25));
    using var green = new SolidBrush(Color.FromArgb(25, 150, 50));
    g.FillRectangle(green, 0, s.Height / 2, s.Width, s.Height - s.Height / 2);
    g.FillRectangle(Brushes.White, n * 12 % Math.Max(1, s.Width - 60), s.Height * 7 / 10, 60, 60);
    g.FillRectangle(Brushes.White, s.Width / 20, s.Height / 20, s.Width * 9 / 10, s.Height * 3 / 20);
    using var font = new Font("Segoe UI", s.Height * .08f, GraphicsUnit.Pixel);
    g.DrawString(words, font, Brushes.Black, s.Width * .07f, s.Height * .06f);
  }

  sealed class MadeWorld(IGameSink sink) : IGameWorld {
    GameHands hands = null!; GameEyes eyes = null!; Action<Said> tell = null!;
    public volatile string Bar = "", Mode = "moving";
    public volatile bool Hears = true, Recent, Plays;
    public HashSet<int> Held = [];
    Bitmap? last;
    (long Seq, long Ns) shown;
    volatile int painter;
    public IGameSink Sink => sink;
    public GameHands Hands => hands;
    public GameEyes Eyes => eyes;
    public void Attach(GameHands hands, GameEyes eyes, Action<Said> tell) { this.hands = hands; this.eyes = eyes; this.tell = tell; }
    public Said Status() => new() { ["access"] = true, ["listen"] = true, ["screen"] = true, ["hotkey"] = true, ["locked"] = false, ["made"] = true };
    public List<Said> Windows() => [new() { ["window"] = 7L, ["pid"] = 4242L, ["started"] = 5L, ["app"] = "Boats", ["bundle"] = "boats.exe", ["title"] = "Boats 茶 \"x\"", ["bounds"] = new[] { 0, 0, 960, 540 }, ["full"] = false, ["minimised"] = false, ["role"] = "", ["game"] = true }];
    public (string Why, string Last, Said Said) Bind(long window, int process, long started) => window != 7 || started != 5 ? ("gone", "", []) : process != 4242 ? ("barred", "runs as administrator", []) : ("", "", new() { ["ok"] = true, ["bounds"] = new[] { 0, 0, 960, 540 }, ["front"] = true });
    public void Leave() => Unwatch();
    public string Ready(GameAct? act) => Bar;
    public bool Listens() => Hears;
    public void Quiet() { }
    public HashSet<int> Down() => Held;
    public bool Touched() => Recent;
    public void Playing() => Plays = hands.Live;
    public void Away(string why) { hands.End(why, new() { ["event"] = "slept", ["at"] = GameClock.Now }); }
    public string Watch(int fps) {
      var me = ++painter;
      new Thread(() => {
        for (var n = 0; painter == me; n++, Thread.Sleep(1000 / fps)) {
          if (Mode == "still") { eyes.Still(GameClock.Now); continue; }
          if (Mode == "frozen") continue;
          var image = new Bitmap(Mode == "small" ? 600 : 960, 540, PixelFormat.Format32bppRgb);
          using (var g = Graphics.FromImage(image)) if (Mode == "black") g.Clear(Color.Black); else GamePaint(g, image.Size, n, "Bring the parcel to gate 4");
          var at = GameClock.Now;
          var data = image.LockBits(new(0, 0, image.Width, image.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
          var seq = eyes.Take(new(data.Scan0, image.Width, image.Height, data.Stride), at);
          image.UnlockBits(data);
          lock (this) { last?.Dispose(); last = image; if (seq > 0) shown = (seq, at); }
        }
      }) { IsBackground = true }.Start();
      return "";
    }
    public void Unwatch() => painter++;
    public (Bitmap Image, long Seq, long Ns)? Whole() { lock (this) return last == null || shown.Seq == 0 ? null : (new Bitmap(last), shown.Seq, shown.Ns); }
    public void Tell(Said said) => tell(said);
    public void Dispose() => Unwatch();
  }

  /// The service's side of a link, without a service.
  sealed class GameTalk : IDisposable {
    readonly ConcurrentDictionary<long, JsonElement> answers = new();
    readonly List<(long At, JsonElement What)> news = [];
    readonly Contract contract = new();
    public readonly GamePlay Play;
    long id, link;
    volatile bool quiet, over;
    public GameTalk(Func<Contract, Action<long, string>, GamePlay> make) {
      Play = make(contract, Hear);
      new Thread(() => { while (!over) { if (!quiet && link > 0) Step("beat", null); Thread.Sleep(100); } }) { IsBackground = true }.Start();
    }
    void Hear(long to, string line) {
      var x = contract.GameSaid(line);   // refused here if it does not fit
      if (to != Interlocked.Read(ref link)) return;
      if (x.TryGetProperty("event", out _)) lock (news) news.Add((GameClock.Now, x)); else answers[x.GetProperty("id").GetInt64()] = x;
    }
    public void Open() => Play.Take("gameOpen", Interlocked.Increment(ref link), "");
    public void Close() => Play.Take("gameClose", Interlocked.Read(ref link), "");
    /// No sign of life any more, as from a service that hangs.
    public bool Quiet { set => quiet = value; }
    long Step(string op, Said? fields) {
      var n = Interlocked.Increment(ref id);
      Play.Take("gameStep", Interlocked.Read(ref link), Contract.Text(new Said(fields ?? []) { ["op"] = op, ["id"] = n }));
      return n;
    }
    public JsonElement Ask(string op, Said? fields = null, int seconds = 20) {
      var n = Step(op, fields);
      for (var end = GameClock.Now + seconds * 1000 * GameClock.Ms; GameClock.Now < end; Thread.Sleep(0)) if (answers.TryRemove(n, out var a)) return a;
      return JsonSerializer.SerializeToElement(new { refused = "no answer" });
    }
    public (long At, JsonElement What)[] News { get { lock (news) return [.. news]; } }
    public void Clear() { lock (news) news.Clear(); }
    public JsonElement? Event(string name, int seconds = 5, string? why = null) {
      for (var end = GameClock.Now + seconds * 1000 * GameClock.Ms; GameClock.Now < end; Thread.Sleep(1))
        foreach (var (_, e) in News) if (e.GetProperty("event").ValueEquals(name) && (why == null || e.GetProperty("why").ValueEquals(why))) return e;
      return null;
    }
    public void Dispose() { over = true; Play.Dispose(); }
  }
  static string GameNo(JsonElement a) => a.TryGetProperty("refused", out var r) ? r.GetString()! : "";
  static Said GameLeaseOf(string id, int revision, string[] keys, params (string, object)[] more) {
    var q = new Said { ["lease"] = id, ["task"] = "t", ["revision"] = revision, ["keys"] = keys, ["until_ns"] = GameClock.Now + 20_000 * GameClock.Ms, ["hold_ms"] = 200, ["rate"] = 60, ["step"] = 50, ["way"] = "session" };
    foreach (var (k, v) in more) q[k] = v;
    return q;
  }

  /// The program as one of the helpers of these checks: the second process with a list for the events, or a player that is ended in the middle.
  static int GameHelper(string[] a) {
    if (a[0] == "--game-release-made") return GameRelease.Run(_ => new GameLedger(a[1]));
    if (a[0] != "--game-holder") return 5;
    var page = new GamePage(1L << 29);
    var backup = new GameBackup(page, () => { }, () => Net48.Start(Me, "--game-release-made", a[1] + ".second"));
    if (!backup.Ready()) return 6;
    var hands = new GameHands(new GameLedger(a[1]), page, _ => { }) { Rouse = backup.Rouse };
    hands.Begin(new() { Id = "a", Task = "t", Keys = [0x11, 0x2A, 0x39], Long = [0x39], Until = GameClock.Now + 20_000 * GameClock.Ms, Hold = 250 * GameClock.Ms, Rate = 60 }, []);
    for (var n = 1; ; n++) {
      var at = GameClock.Now;
      hands.Saw(n, at);
      foreach (var key in new[] { "shift", "w" }) hands.Act(new() { Lease = "a", Seq = n * 2 + (key == "w" ? 1 : 0), Basis = n, BasisNs = at, Kind = n == 1 ? "down" : "keep", Key = key }, () => "");
      if (n == 1) { Console.WriteLine("holding"); Console.Out.Flush(); }
      Thread.Sleep(20);
    }
  }

  static void Games(JsonElement cases, string folder) {
    Console.WriteLine("games, made up");
    Directory.CreateDirectory(folder);
    // As in the app, where a window is always there before anything is drawn: with its first one .NET tells Windows how this program sees the screens, and after a drawing it is too late for that.
    var first = new Thread(() => { using var window = new Form(); _ = window.Handle; });
    first.SetApartmentState(ApartmentState.STA); first.Start(); first.Join();
    var contract = new Contract();
    var wrong = new List<string>();
    foreach (var c in cases.GetProperty("game").EnumerateArray()) {
      string line = c.GetProperty("line").GetString()!, want = c.GetProperty("expect").GetString()!;
      var got = c.GetProperty("way").ValueEquals("ask") ? contract.GameAsk(line).Op != "" ? "ok" : "refused" : Outcome(() => contract.GameSaid(line));
      if (c.GetProperty("way").ValueEquals("ask") ? got == "ok" != (want == "ok") : got != want) wrong.Add($"{c.GetProperty("name")}: {got}, expected {want}");
    }
    Is(wrong.Count == 0, "the shared lines about games", string.Join("; ", wrong));
    GameNumbers(contract);
    GamePictures();
    var (n, times, bad) = GameTrials(1100, 1);
    Is(bad.Count == 0, $"{n} random interruptions with a list in place of Windows", string.Join("\n        ", bad.Take(12)));
    foreach (var (kind, t) in times.OrderBy(p => p.Key, StringComparer.Ordinal)) Console.WriteLine("        " + GameSpread(kind, t));
    GameEnded(folder);
    GameLink(folder);
  }

  static string GameSpread(string kind, List<double> ms) {
    var t = ms.OrderBy(x => x).ToArray();
    double At(double part) => t[Math.Min(t.Length - 1, (int)Math.Ceiling(t.Length * part) - 1 < 0 ? 0 : (int)Math.Ceiling(t.Length * part) - 1)];
    return FormattableString.Invariant($"{kind}: {t.Length} times, median {At(.5):0.00} ms, 95 % {At(.95):0.00}, 99 % {At(.99):0.00}, longest {t[t.Length - 1]:0.00}");
  }

  static void GameNumbers(Contract contract) {
    var all = GameKeys.Codes.Keys.ToArray();
    Is(all.All(k => contract.GameAsk($"{{\"id\":1,\"op\":\"act\",\"lease\":\"a\",\"revision\":0,\"seq\":1,\"basis\":1,\"basis_ns\":1,\"kind\":\"down\",\"key\":\"{k}\"}}").Op == "act") && all.Length == 85, "every key has its place", all.Length);
    HashSet<int> Of(string keys) => [.. keys.Split(' ').Select(k => k == "win" ? GameKeys.Wins[0] : GameKeys.Codes[k])];
    foreach (var k in new[] { "win w", "ctrl alt", "right_ctrl alt x", "alt tab", "alt f4", "right_alt return", "alt space", "alt escape", "ctrl escape", "ctrl space", "shift alt", "ctrl right_shift", "ctrl c", "ctrl w", "alt w", "right_alt 1", "ctrl mouse_left", "alt up" }) Is(GameKeys.IsOrder(Of(k)), "an order to Windows: " + k);
    foreach (var k in new[] { "shift w d", "ctrl", "alt", "space w mouse_left", "tab", "f4", "shift f4", "escape" }) Is(!GameKeys.IsOrder(Of(k)), "none: " + k);
    foreach (var (key, scan, flags, want) in new (uint, uint, uint, int)[] { (0x57, 0x11, 0, 0x11), (0x26, 0x48, 1, 0xC8), (0x68, 0x48, 0, 0x48), (0xA1, 0x36, 1, 0x36), (0xA1, 0x36, 0, 0x36), (0xA2, 0x21D, 0, -1), (0xA5, 0x38, 1, 0xB8), (0x57, 0, 0x10, 0x11), (0x26, 0, 0x10, 0xC8), (0x2E, 0, 0x10, 0xD3), (0x68, 0, 0x10, 0x48), (0x5B, 0x5B, 1, 0xDB) })
      Is(GameEar.PlaceOf(key, scan, flags) == want, $"the place of key {key:x} with {scan:x}", GameEar.PlaceOf(key, scan, flags));
    foreach (var (seen, want, what) in new[] { (new Rectangle(7, 0, 466, 393), true, "a window with its edge"), (new Rectangle(0, 0, 480, 400), true, "one without"), (new Rectangle(7, 0, 686, 353), false, "a new width that reaches over the old edge"), (new Rectangle(7, 0, 300, 393), false, "an edge that is too wide") })
      Is(GamePrint.Fits(new(480, 400), seen) == want, "both sizes of a window belong together: " + what);
    // By Microsoft's rule for the whole of all screens: the point has to come out as itself again.
    var off = 0;
    foreach (var wide in new[] { 1024, 1366, 1920, 2560, 3840, 5760 }) for (var x = 0; x < wide; x++) if ((long)GameSink.Share(x, wide) * wide / 65536 != x || GameSink.Share(x, wide) > 65535) off++;
    Is(off == 0, "every point of the screens is met", off);
    foreach (var (path, want) in new[] { (@"C:\Windows\System32\cmd.exe", "barred"), (@"C:\Windows\regedit.exe", "barred"), (@"C:\nowhere\steam.exe", "launcher"), (@"C:\nowhere\EpicGamesLauncher.exe", "launcher"), (@"C:\nowhere\boats.exe", ""),
      (@"C:\Windows\System32\notepad.exe", "ordinary"), (@"C:\nowhere\WINWORD.EXE", "ordinary"), (@"C:\nowhere\Discord.exe", "ordinary"), (@"C:\nowhere\ms-teams.exe", "ordinary"), (@"C:\nowhere\Excelsior.exe", ""), (@"C:\nowhere\Lineage.exe", ""), (@"D:\Windows games\boats.exe", "") }) Is(GameWho.Judge(path, false).Wrong == want, "what is left alone: " + path, GameWho.Judge(path, false));
    foreach (var (path, want) in new[] { (@"D:\SteamLibrary\steamapps\common\Boats\boats.exe", true), (@"C:\Program Files\Epic Games\Boats\boats.exe", true), (@"C:\XboxGames\Boats\Content\boats.exe", true), (@"C:\nowhere\steamapps boats.exe", false), (@"C:\Games\boats.exe", false), ("", false) }) Is(GameWho.Game(path) == want, "whether a shop for games put it there: " + path);
    // A key as a message: what it is called, and what stands beside it.
    foreach (var (key, name, down, up) in new[] { ("w", 0x57, 0x110001L, 0xC0110001L), ("up", 0x26, 0x1480001L, 0xC1480001L), ("space", 0x20, 0x390001L, 0xC0390001L), ("right_shift", 0x10, 0x360001L, 0xC0360001L), ("right_ctrl", 0x11, 0x11D0001L, 0xC11D0001L), ("alt", 0x12, 0x20380001L, 0xE0380001L), ("pad_7", 0x67, 0x470001L, 0xC0470001L), ("f10", 0x79, 0x440001L, 0xC0440001L) }) {
      var place = GameKeys.Codes[key];
      Is((GameKeys.Meaning(place, GetKeyboardLayout(0)), GameKeys.About(place, true), GameKeys.About(place, false)) == (name, down, up), $"{key} as a message", $"{GameKeys.Meaning(place, GetKeyboardLayout(0)):X} {GameKeys.About(place, true):X} {GameKeys.About(place, false):X}");
    }
  }

  [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr MapViewOfFile(IntPtr memory, uint rights, uint high, uint low, UIntPtr size);
  [DllImport("user32.dll")] static extern IntPtr GetKeyboardLayout(uint thread);
  [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);
  [DllImport("winmm.dll")] static extern uint timeEndPeriod(uint ms);

  /// The newest whole picture in a ring, as gamewire.py reads it.
  static (long Seq, long At, int W, int H, int Flags, byte[] Rgb)? GameNewest(IntPtr at, int slot) {
    for (var again = 0; again < 6; again++) {
      var best = Enumerable.Range(0, GameEyes.Slots).OrderByDescending(k => Marshal.ReadInt64(at, k * slot + 8)).First() * slot;
      var seq = Marshal.ReadInt64(at, best + 8);
      if (seq == 0) return null;
      int w = Marshal.ReadInt32(at, best + 32), h = Marshal.ReadInt32(at, best + 36);
      var rgb = new byte[w * h * 3];
      Marshal.Copy(at + best + 64, rgb, 0, rgb.Length);
      var got = (seq, Marshal.ReadInt64(at, best + 16), w, h, Marshal.ReadInt32(at, best + 40), rgb);
      if (Marshal.ReadInt64(at, best + 8) == seq) return got;
    }
    return null;
  }

  static void GamePictures() {
    var told = new List<string>();
    var eyes = new GameEyes(e => told.Add((string)e["event"]), (_, _) => { });
    var handle = new IntPtr(eyes.Open(320, 200, SharedMemory.GetCurrentProcess()));
    var at = MapViewOfFile(handle, 4, 0, 0, UIntPtr.Zero);
    Is(at != IntPtr.Zero && MapViewOfFile(handle, 2, 0, 0, UIntPtr.Zero) == IntPtr.Zero, "who gets the pictures can read them and not write");
    long Take(int w, int h, bool black = false) {
      using var image = new Bitmap(w, h, PixelFormat.Format32bppRgb);
      using (var g = Graphics.FromImage(image)) if (black) g.Clear(Color.Black); else GamePaint(g, image.Size, 3, "Gate 4");
      var data = image.LockBits(new(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
      var n = eyes.Take(new(data.Scan0, w, h, data.Stride), GameClock.Now);
      image.UnlockBits(data);
      return n;
    }
    Is(Take(1920, 1080) == 1, "the first picture");
    var p = GameNewest(at, eyes.Stride)!.Value;
    (int, int, int) Dot(int x, int y) { var i = (y * p.W + x) * 3; return (p.Rgb[i], p.Rgb[i + 1], p.Rgb[i + 2]); }
    Is((p.W, p.H, p.Flags) == (320, 180, 0) && Dot(310, 60) == (200, 25, 25) && Dot(310, 170) == (25, 150, 50), "it stands upright, in its shape and colours", $"{p.W} x {p.H}, {Dot(310, 60)}, {Dot(310, 170)}");
    Is(Take(1920, 1080) == 2 && GameNewest(at, eyes.Stride)!.Value.Flags == 2 && eyes.Still(GameClock.Now) == 3 && eyes.Still(GameClock.Now - 1_000_000_000) == 0, "the same again is told as the same, and nothing older is taken");
    Take(1000, 1000);
    Is(GameNewest(at, eyes.Stride)!.Value is { W: 200, H: 200, Flags: 4 } && told.SequenceEqual(["resized"]), "another shape is told", string.Join(" ", told));
    Take(1000, 1000, true); Thread.Sleep(1100); Take(1000, 1000, true);
    Is(GameNewest(at, eyes.Stride)!.Value.Flags == 3 && told.Contains("black"), "black is told as black", string.Join(" ", told));
    Thread.Sleep(1100); eyes.Check(); eyes.Check();
    Is(told.Count(x => x == "frozen") == 1, "no picture for a second is told once");
    // Noise is the picture that PNG makes largest.
    using var noise = new Bitmap(2560, 1440, PixelFormat.Format24bppRgb);
    var bits = noise.LockBits(new(0, 0, 2560, 1440), ImageLockMode.WriteOnly, PixelFormat.Format24bppRgb);
    var raw = new byte[bits.Stride * 1440];
    new Random(1).NextBytes(raw);
    Marshal.Copy(raw, 0, bits.Scan0, raw.Length);
    noise.UnlockBits(bits);
    var png = GameEyes.Png(noise, new(0, 0, 2560, 1440), 1600);
    Is(png is { } made && made.Raw.Length <= 700_000 && Math.Abs((double)made.W / made.H - 16 / 9.0) < .02, "a closer look fits into a line", png is { } q ? $"{q.W} x {q.H}, {q.Raw.Length} bytes" : "none");
    Is(GameEyes.Part(new(100, 100), .5, .5, .001, .001) == null && GameEyes.Part(new(100, 100), .5, .25, 1, .5) == new Rectangle(50, 25, 50, 50), "parts of a picture stay in it");
    eyes.Close();
    Is(Marshal.ReadInt64(at, 8) >= 0, "who still looks when it ends sees the last pictures");
  }

  static readonly string[] GameKinds = ["their other key", "their same key", "their mouse", "their click", "stop", "stop and key at once", "front", "locked", "slept", "gone", "revoke", "second process gone", "caret", "neutral", "hold runs out", "lease runs out", "host silent", "events that fail"];

  /// One interruption at a random moment, while another thread goes on pressing. Its kind, the milliseconds until the last key came up, and what was wrong. As trial() in game/trial.swift of the Mac app.
  static (string Kind, double Ms, List<string> Bad) GameTrial(int n, int seed) {
    var d = new Random(unchecked(seed * 7919 + n));
    int Between(int a, int b) => d.Next(a, b + 1);
    var kind = GameKinds[n % GameKinds.Length];
    if (kind == "host silent" && n % (3 * GameKinds.Length) >= GameKinds.Length) kind = "stop";   // half a second each: fewer of them
    var scene = kind == "host silent" ? "long press" : new[] { "chord", "drag", "steering", "steering", "long press", "chord" }[d.Next(6)];
    var (paper, bad, news) = (new GameLedger(), new List<string>(), new ConcurrentQueue<Said>());
    using var page = new GamePage(1L << 29);
    var hands = new GameHands(paper, page, news.Enqueue);
    HashSet<int> Places(params string[] of) => [.. of.Select(k => GameKeys.Codes[k])];
    int hold = Between(60, 250);
    long born = GameClock.Now, most = kind == "lease runs out" ? Between(40, 80) * GameClock.Ms : 10_000 * GameClock.Ms;
    var lease = new GameLease { Id = "l" + n, Task = "t", Revision = 1, Keys = Places("w", "a", "s", "d", "shift", "space", "mouse_left"), Long = Places("space"), Axes = ["mouse_x", "mouse_y", "wheel"], Until = born + most, Hold = hold * GameClock.Ms, Rate = 60, Step = 50 };
    if (!hands.Begin(lease, []).ContainsKey("ok")) bad.Add("no lease");
    var turn = new object();
    long seq = 0, last = 0;
    Said Act(string what, string key = "", int ms = 0, int dx = 0, int dy = 0) {
      lock (turn) {
        seq++;
        var at = last = GameClock.Now;
        hands.Saw(seq, at);
        return hands.Act(new() { Lease = lease.Id, Revision = 1, Seq = seq, Basis = seq, BasisNs = at, Kind = what, Key = key, Ms = ms, Dx = dx, Dy = dy }, () => "");
      }
    }
    string[] mine = scene switch { "chord" => ["shift", "w", "d"], "drag" => ["mouse_left"], "steering" => ["w", "a"], _ => ["space"] };
    foreach (var k in mine) { var r = scene == "long press" ? Act("pulse", k, 1500) : Act("down", k); if (!r.ContainsKey("sent_ns") && kind != "lease runs out") bad.Add($"{k} not pressed: {r["refused"]}"); }
    // Another thread goes on playing through the interruption and after it, as a loop does that has not heard of it yet.
    using var quit = new ManualResetEvent(false);
    var quiet = kind is "host silent" or "hold runs out";
    Thread? player = null;
    if (!quiet) {
      var e = new Random(d.Next());
      player = new Thread(() => {
        while (!quit.WaitOne(e.Next(0, 3)))
          switch (e.Next(6)) {
            case 0: Act("move", dx: e.Next(-9, 10), dy: 1); break;
            case 1: Act("down", new[] { "s", "w", "a" }[e.Next(3)]); break;
            case 2: Act("up", new[] { "s", "a" }[e.Next(2)]); break;
            default: if (scene != "long press") foreach (var k in mine) Act("keep", k); break;
          }
      }) { IsBackground = true, Priority = ThreadPriority.AboveNormal };
      player.Start();
    }
    Thread.Sleep(Between(0, 25));
    if (kind == "events that fail") paper.Spoil(Between(1, 4));
    var (since, same) = (GameClock.Now, GameKeys.Codes[mine[0]]);
    switch (kind) {
      case "their other key": hands.Heard(new("down", GameKeys.Codes["j"])); break;
      case "their same key": hands.Heard(new("down", same)); break;
      case "their mouse": hands.Heard(new("move", -1, 11)); break;
      case "their click": hands.Heard(new("down", 257)); break;
      case "stop" or "events that fail": hands.Stop(); break;
      case "stop and key at once": { var other = Task.Run(hands.Stop); hands.Heard(new("down", GameKeys.Codes["j"])); other.Wait(); break; }
      case "front" or "locked" or "slept" or "gone" or "revoke": hands.End(kind); break;
      case "second process gone": page.Dead = true; hands.End("backup"); break;
      case "caret": hands.Caret("caret"); break;
      case "neutral": since = (long)hands.Neutral()["asked_ns"]; quit.Set(); break;
      case "hold runs out": since = 0; Thread.Sleep(hold + 30); break;
      case "lease runs out": since = born + most; Thread.Sleep((int)Math.Max(0, (since - GameClock.Now) / GameClock.Ms) + 30); break;
      default: since = last + GameHands.Silent; Thread.Sleep((int)Math.Max(0, (since - GameClock.Now) / GameClock.Ms) + 40); break;
    }
    if (kind == "hold runs out" && scene != "long press" && hands.State.Held.Length > 0) bad.Add("held without a keep: " + string.Join(" ", hands.State.Held));
    Thread.Sleep(Between(1, 9));
    for (var tries = 0; kind == "events that fail" && hands.State.Held.Length > 0 && tries < 300; tries++) Thread.Sleep(1);
    var ends = kind is not ("caret" or "neutral" or "hold runs out");
    if (hands.Live == ends) bad.Add("lease live: " + !ends);
    quit.Set();
    player?.Join();
    var before = paper.All;
    var after = Act("down", "s");
    if (ends && (after.TryGetValue("refused", out var no) ? (string)no : "") != "over" || kind == "caret" && (after.TryGetValue("refused", out var no2) ? (string)no2 : "") != "caret") bad.Add("pressed after the end");
    var twice = paper.All.Length;
    if (ends) { hands.End("again"); hands.Neutral(); hands.Stop(); if (paper.All.Length != twice) bad.Add("cleaning up twice sent something"); }
    if (!hands.Close()) bad.Add("the watchdog did not end");
    // A press that could not be made is let go all the same: one key up too many is harmless, one too few is not.
    var balance = paper.All.Where(x => x.Kind == "key").GroupBy(x => x.Place).ToDictionary(g => g.Key, g => g.Sum(x => x.Down ? 1 : -1));
    var theirs = kind == "their same key" ? same : -1;
    foreach (var (p, b) in balance) if (b != 0 && !(p == theirs && b == 1) && !(b < 0 && kind == "events that fail")) bad.Add($"{GameKeys.Name(p)} is down {b} times too often");
    if (hands.State.Held.Length > 0 || page.Down().Length > 0) bad.Add("still written down as held");
    var told = news.ToArray();
    double ns;
    if (kind == "hold runs out") ns = told.Where(v => (string)v["event"] == "released" && (string)v["why"] == "hold").Select(v => (double)((long)v["done_ns"] - (long)v["asked_ns"])).DefaultIfEmpty(0).Max();
    else ns = before.Where(x => x.Ns >= since && (kind != "neutral" || x.Kind == "key" && !x.Down)).Select(x => (double)(x.Ns - since)).DefaultIfEmpty(0).Max();
    if (ends) {
      var end = told.FirstOrDefault(v => (string)v["event"] == "released" && (bool)v["over"]);
      if (end == null) bad.Add("nobody was told");
      else if (before.Any(x => x.Ns > (long)end["done_ns"] && (x.Kind != "key" || x.Down))) bad.Add("something was sent after the end");
    }
    return (kind, ns / GameClock.Ms, [.. bad.Select(b => $"{n} {kind}, {scene}: {b}")]);
  }

  static (int, Dictionary<string, List<double>>, List<string>) GameTrials(int count, int seed) {
    var (times, bad, next) = (new Dictionary<string, List<double>>(), new List<string>(), -1);
    _ = timeBeginPeriod(1);   // as during a lease
    var threads = Enumerable.Range(0, 4).Select(_ => new Thread(() => {
      while (Interlocked.Increment(ref next) is var n && n < count) {
        var (kind, ms, wrong) = GameTrial(n, seed);
        lock (times) { if (!times.TryGetValue(kind, out var all)) times[kind] = all = []; all.Add(ms); bad.AddRange(wrong); }
      }
    })).ToArray();
    foreach (var t in threads) t.Start();
    foreach (var t in threads) t.Join();
    _ = timeEndPeriod(1);
    return (count, times, bad);
  }

  /// A player that is ended by force while it holds two keys. Its second process lets go of them, the modifier last.
  static void GameEnded(string folder) {
    var (took, wrong) = (new List<double>(), new List<string>());
    for (var n = 0; n < 10; n++) {
      var file = Path.Combine(folder, "held" + n);
      using var p = Process.Start(With(Net48.Start(Me, "--game-holder", file)))!;
      if (p.StandardOutput.ReadLine() != "holding") { wrong.Add("it did not begin"); continue; }
      Thread.Sleep(20 + n * 17);
      var at = GameClock.Now;
      p.Kill();
      string[] Lines() { try { using var r = new StreamReader(new FileStream(file + ".second", FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)); return r.ReadToEnd().Split(['\n'], StringSplitOptions.RemoveEmptyEntries); } catch (IOException) { return []; } }
      for (var i = 0; i < 300 && Lines().Length < 2; i++) Thread.Sleep(10);
      var said = Lines().Select(l => l.Trim().Split(' ')).ToArray();
      if (said.Length != 2 || said[0][2] != "17" || said[1][2] != "42" || said.Any(l => l[3] != "0")) wrong.Add(string.Join(", ", said.Select(l => string.Join(" ", l))));
      else took.Add((long.Parse(said[1][0], System.Globalization.CultureInfo.InvariantCulture) - at) / (double)GameClock.Ms);
    }
    Is(wrong.Count == 0 && took.Count == 10, "a player that is ended by force leaves no key down", string.Join("; ", wrong));
    if (took.Count > 0) Console.WriteLine("        " + GameSpread("from its end to the last key", took));
  }

  /// The whole way of the lines, with a made-up window.
  static void GameLink(string folder) {
    var paper = new GameLedger();
    var world = new MadeWorld(paper);
    var log = new ConcurrentQueue<string>();
    using var talk = new GameTalk((contract, say) => new GamePlay(contract, say, SharedMemory.GetCurrentProcess, _ => world, log.Enqueue, () => Net48.Start(Me, "--game-release-made", Path.Combine(folder, "second"))));
    string Lease(string id, int revision, string[] keys, params (string, object)[] more) => GameNo(talk.Ask("lease", GameLeaseOf(id, revision, keys, more)));
    talk.Play.Take("gameStep", 1, "{\"id\":1,\"op\":\"windows\"}");   // before any link: nobody hears it
    talk.Open();
    Is(talk.Ask("status") is var s && s.GetProperty("made").GetBoolean() && !s.GetProperty("bound").GetBoolean(), "a link begins", s);
    Is(talk.Ask("windows").GetProperty("windows")[0].GetProperty("title").ValueEquals("Boats 茶 \"x\""), "the windows come whole");
    Is(Lease("a", 1, ["w"]) == "unbound" && GameNo(talk.Ask("look", new() { ["x"] = 0, ["y"] = 0, ["w"] = 1, ["h"] = 1, ["most"] = 200 })) == "blind", "nothing without a window");
    Said Bound(int process) => new() { ["window"] = 7, ["pid"] = process, ["started"] = 5 };
    Is(talk.Ask("bind", Bound(9)) is var no && GameNo(no) == "barred" && no.GetProperty("last").ValueEquals("runs as administrator"), "a program with more rights is refused with the reason", no);
    Is(GameNo(talk.Ask("bind", Bound(4242))) == "", "a window is taken");
    var off = talk.Ask("lease", GameLeaseOf("s", 1, ["w"]));
    Is(GameNo(off) == "barred" && off.GetProperty("last").ValueEquals("keys for all programs are switched off"), "keys never go to all programs", off);
    GamePlay.Shared = true;   // only in this process, for what follows
    var ring = talk.Ask("watch", new() { ["fps"] = 60, ["w"] = 320, ["h"] = 200 });
    var at = MapViewOfFile(new IntPtr(long.Parse(ring.GetProperty("ring").GetString()!.Substring(7), System.Globalization.CultureInfo.InvariantCulture)), 4, 0, 0, UIntPtr.Zero);
    var slot = ring.GetProperty("slot").GetInt32();
    long seq = 0;
    (long Seq, long At) Fresh(long since) {
      for (var i = 0; i < 3000; i++, Thread.Sleep(1)) if (GameNewest(at, slot) is { } p && p.At >= since) return (p.Seq, p.At);
      return (1, 1);
    }
    JsonElement Act(string lease, int revision, string kind, params (string, object)[] more) {
      var f = Fresh(GameClock.Now);
      var q = new Said { ["lease"] = lease, ["revision"] = revision, ["seq"] = ++seq, ["basis"] = f.Seq, ["basis_ns"] = f.At, ["kind"] = kind };
      foreach (var (k, v) in more) q[k] = v;
      return talk.Ask("act", q);
    }
    world.Bar = "front"; Is(Lease("a", 1, ["w"]) == "front", "no lease while another window is in front"); world.Bar = "";
    world.Hears = false; Is(Lease("a", 1, ["w"]) == "deaf", "no lease when the person cannot be heard"); world.Hears = true;
    world.Recent = true; Is(Lease("a", 1, ["w"]) == "person", "no lease while the person types"); world.Recent = false;
    Is(Lease("a", 1, ["w", "shift", "alt", "tab"], ("buttons", new[] { "mouse_left" }), ("axes", new[] { "pointer" })) == "" && Lease("b", 1, ["w"]) == "second", "one lease at a time");
    Is(Within(2, () => world.Plays), "the window hears that it began");
    Thread.Sleep(60);
    Is(GameNo(Act("a", 1, "down", ("key", "w"))) == "" && paper.All is [{ Place: 0x11, Down: true }], "a key goes down");
    Is(GameNo(Act("a", 1, "down", ("key", "w"))) == "held" && GameNo(Act("a", 1, "down", ("key", "s"))) == "key" && GameNo(Act("a", 2, "down", ("key", "shift"))) == "revision", "what does not fit is refused");
    Is(GameNo(Act("a", 1, "pulse", ("key", "alt"), ("ms", 200))) == "chord" && paper.All is [{ Place: 0x11, Down: true }], "no order to Windows: Alt with another key");
    world.Bar = "covered"; Is(GameNo(Act("a", 1, "button", ("key", "mouse_left"))) == "covered", "no click on what lies over it");
    world.Bar = "";
    world.Hands.Heard(new("down", GameKeys.Codes["j"]));
    Is(talk.Event("taken") is { } e && e.GetProperty("name").ValueEquals("another key") && talk.Event("released", 5, "taken") != null && paper.All.GroupBy(x => x.Place).All(g => g.Count(x => x.Down) == g.Count(x => !x.Down)), "a key of the person takes over, and is not named", talk.Event("taken"));
    Is(GameNo(Act("a", 1, "down", ("key", "w"))) == "over" && Lease("c", 1, ["w"]) == "again", "afterwards a new yes is needed");
    Thread.Sleep(300);
    Is(Lease("d", 2, ["space"], ("long", new[] { "space" })) == "" && GameNo(Act("d", 2, "pulse", ("key", "space"), ("ms", 1500))) == "", "with one it goes on");
    talk.Quiet = true;
    Is(talk.Event("released", 5, "silent") != null, "a service that says nothing any more ends it");
    talk.Quiet = false;
    Is(Lease("d2", 2, ["w"]) == "again", "after that end, too, a new yes is needed");
    talk.Clear();
    Is(Lease("h", 3, ["w"]) == "" && GameNo(talk.Ask("revoke", new() { ["why"] = "done" })) == "" && world.Hands.Minds && Lease("h2", 3, ["w"]) == "" && talk.Event("taken", 0) == null, "a lease that DENBOX gave back can be followed by another of the same yes");
    talk.Ask("revoke", new() { ["why"] = "done" }); talk.Clear();
    world.Hands.Heard(new("down", GameKeys.Codes["j"])); world.Hands.Heard(new("up", GameKeys.Codes["j"]));
    string?[] order = talk.Event("released", 5, "taken") == null ? [] : talk.News.Select(x => x.What.GetProperty("event").GetString()).ToArray();
    Is(order.SequenceEqual(["taken", "released"]) && !world.Hands.Minds, "a key between two of them takes over, too, and is told first", string.Join(" ", order));
    Thread.Sleep(300);
    Is(Lease("h3", 3, ["w"]) == "again", "and then a new yes is needed");
    Is(Lease("i", 4, ["w"]) == "", "a lease in which nothing is held");
    talk.Quiet = true;
    var quietly = GameClock.Now;
    Is(talk.Event("released", 5, "silent") != null, "silence ends that one as well");
    Is(GameClock.Now - quietly is > 1500 * GameClock.Ms and < 4000 * GameClock.Ms, "after two seconds", (GameClock.Now - quietly) / GameClock.Ms);
    talk.Quiet = false;
    var look = talk.Ask("look", new() { ["x"] = 0, ["y"] = 0, ["w"] = 1, ["h"] = .5, ["most"] = 400 });
    using (var image = Image.FromStream(new MemoryStream(Convert.FromBase64String(look.GetProperty("png").GetString()!)))) Is(image.Size == new Size(400, 112), "a closer look", image.Size);
    var read = talk.Ask("ocr", new() { ["regions"] = new[] { new[] { 0, 0, 1, .3 } }, ["langs"] = new[] { "en" } }, 60);
    // Windows' recognition comes with a language; a PC without English says so honestly.
    Is(GameNo(read) == "unread" || read.GetProperty("lines").EnumerateArray().Any(l => l.GetProperty("text").GetString()!.Contains("gate 4")), "text in the picture is read, or it is said that it cannot be", read);
    Is(Lease("m0", 5, ["w"], ("way", "app"), ("buttons", new[] { "mouse_left" })) == "shared" && Lease("m1", 5, ["w"], ("way", "app"), ("axes", new[] { "mouse_x" })) == "shared", "the mouse cannot go to one window alone");
    Is(Lease("m", 5, ["w"], ("way", "app")) == "" && GameNo(Act("m", 5, "down", ("key", "w"))) == "" && paper.All.Last() is { Kind: "message", Place: 0x11, Down: true }, "a key as a message to the game");
    Is(GameNo(talk.Ask("revoke", new() { ["why"] = "done" })) == "" && paper.All.Last() is { Kind: "message", Place: 0x11, Down: false }, "and it comes up the same way");
    Is(Lease("e", 5, ["w"]) == "" && GameNo(Act("e", 5, "down", ("key", "w"))) == "", "a lease for the next check");
    talk.Close();
    Is(Within(2, () => paper.All.Last() is { Place: 0x11, Down: false }) && GameNo(talk.Ask("status", null, 1)) == "no answer", "the end of the link lets go of every key, and then nobody answers");
    talk.Open();
    Is(Lease("f", 9, ["w"]) == "unbound", "a new link begins without a window");
    var second = talk.Play.Second;
    talk.Play.Dispose();
    Is(second > 0 && Within(5, () => { try { using var p = Process.GetProcessById(second); return p.HasExited; } catch (ArgumentException) { return true; } }), "the second process ends with the app");
    Is(!log.Any(l => l.Contains("fit") || l.Contains("failed")), "nothing went wrong on the way", string.Join("; ", log));
  }
}
