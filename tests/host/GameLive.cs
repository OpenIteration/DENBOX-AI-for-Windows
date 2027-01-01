using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Denbox.Tests;

/// Games with everything real except the game and the person: two windows of our own, real pictures, real keys through the stream of Windows, real hooks. The person is played with SendInput without our
/// mark, which is how the app sees another person or program. It takes the keyboard and the mouse of the whole PC, so it runs only on GitHub's own machine (tests/game.ps1):
///     Checks.exe --game <folder for results> <how many interruptions> session|app   (the stream of all programs, or messages to the game alone)
///     Checks.exe --game-front there|new <how many times another window comes to the front> session|app   (GameFront.cs)
///     Checks.exe --game-ways   which kinds of games hear which of the two   (GameWays.cs)
/// It cannot show: a real keyboard or mouse, a real game, one that has the screen to itself, a program that runs as administrator beside an app that does not, and a screen that is locked.
static partial class Checks {
  static bool GameAllowed => Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true" && Environment.GetEnvironmentVariable("RUNNER_ENVIRONMENT") == "github-hosted";

  static int GameLive(string[] a) {
    if (!GameAllowed) { Console.WriteLine("This takes the keyboard and the mouse, so it runs only on GitHub's own machine."); return 2; }
    if (a[0] == "--game-window") { var x = int.Parse(a[2], CultureInfo.InvariantCulture); Application.Run(a.Length < 4 ? new GameField(a[1], x) : a[3] == "web" ? new GameWeb(a[1], x) : new GameDirect(a[1], x)); return 0; }
    GamePlay.Shared = true;   // only here, to count it
    if (a[0] == "--game-front") return GameFronts(a[1], int.Parse(a[2], CultureInfo.InvariantCulture), a[3] == "app");
    if (a[0] == "--game-ways") return GameWays();
    if (a[0] == "--game-player") return GamePlayer(new(long.Parse(a[1], CultureInfo.InvariantCulture)), a[2] == "app");
    // The banner needs a thread with windows, as in the app; the checks run beside it.
    using var stage = new Form();
    _ = stage.Handle;
    var worker = new Thread(() => {
      try { GameRun(stage, a[1], int.Parse(a[2], CultureInfo.InvariantCulture), a[3] == "app"); }
      catch (Exception e) { Is(false, "the checks ran to their end", e); }
      finally { stage.BeginInvoke(new Action(Application.ExitThread)); }
    }) { IsBackground = true };
    worker.Start();
    Application.Run();
    Console.WriteLine(bad == 0 ? "All game checks passed" : $"{bad} game check(s) failed");
    return bad == 0 ? 0 : 1;
  }

  /// A window that writes down every key and movement it gets, with the mark that the event carries.
  class GameNote : Form {
    [DllImport("user32.dll")] static extern IntPtr GetMessageExtraInfo();
    protected static void Say(string line) { lock (Console.Out) { Console.WriteLine(line); Console.Out.Flush(); } }
    public override bool PreProcessMessage(ref Message m) => false;   // Tab, Alt and the arrows are keys here and no orders to the window

    protected override void WndProc(ref Message m) {
      long l = (long)m.LParam;
      // The second press of a double click is a message of its own (0x203, 0x206, 0x209).
      var (what, place) = m.Msg switch {
        0x100 or 0x104 => ("down", 0), 0x101 or 0x105 => ("up", 0), 0x201 or 0x203 => ("down", 256), 0x202 => ("up", 256), 0x204 or 0x206 => ("down", 257), 0x205 => ("up", 257), 0x207 or 0x209 => ("down", 258), 0x208 => ("up", 258), 0x200 => ("move", 0), 0x20A => ("wheel", (short)((long)m.WParam >> 16)), _ => ("", 0)
      };
      if (what != "") {
        var key = m.Msg < 0x200;
        if (key) { place = (int)(l >> 16 & 0x7F) | ((l >> 24 & 1) != 0 ? GameKeys.Far : 0); if ((place & 0x7F) == GameKeys.RightShift) place = GameKeys.RightShift; if (what == "down" && (l >> 30 & 1) != 0) what = "repeat"; }
        Say($"{GameClock.Now} {what} {place} {GetMessageExtraInfo().ToInt64()} {(short)(l & 0xFFFF)} {(short)(l >> 16 & 0xFFFF)}");
        if (key) return;
      }
      base.WndProc(ref m);
    }
  }

  /// The game of these checks, and the program beside it that has nothing to do with it.
  sealed class GameField : GameNote {
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(uint process);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    readonly TextBox field = new() { Left = 20, Top = 200, Width = 200, Visible = false };
    readonly System.Windows.Forms.Timer clock = new() { Interval = 15 };
    string mode = "moving";
    int n;
    bool aims;
    GameNote? fresh;

    public GameField(string name, int x) {
      Text = name;
      StartPosition = FormStartPosition.Manual;
      Bounds = new(x, 60, 480, 400);
      DoubleBuffered = true;
      KeyPreview = false;
      Controls.Add(field);
      clock.Tick += (_, _) => { if (mode == "moving") { n++; Invalidate(); } if (aims) Cursor.Position = PointToScreen(new(ClientSize.Width / 2, ClientSize.Height / 2)); };
      Shown += (_, _) => {
        clock.Start();
        Say($"window {Handle.ToInt64()} {Process.GetCurrentProcess().Id}");
        new Thread(() => { while (Console.In.ReadLine() is { } line) Invoke(new Action(() => Do(line))); BeginInvoke(new Action(Close)); }) { IsBackground = true }.Start();
      };
    }

    void Do(string line) {
      var w = line.Split(' ');
      int Number(int at) => int.Parse(w[at], CultureInfo.InvariantCulture);
      var said = "";
      switch (w[0]) {
        case "mode": mode = w[1]; Invalidate(); break;
        case "size": Size = new(Number(1), Number(2)); break;
        case "frame": FormBorderStyle = w[1] == "on" ? FormBorderStyle.Sizable : FormBorderStyle.None; break;
        case "place": TopMost = w[3] == "top"; Location = new(Number(1), Number(2)); break;
        case "field": field.Visible = w[1] == "on"; if (field.Visible) { field.Text = ""; field.Focus(); } else ActiveControl = null; if (!field.Visible) Focus(); break;
        case "text": said = field.Text.Length.ToString(CultureInfo.InvariantCulture); break;
        case "allow": AllowSetForegroundWindow(0xFFFFFFFF); break;   // ASFW_ANY: the other window may come to the front now
        case "front": SetForegroundWindow(Handle); break;
        case "new":   // a window that was not there before, and comes to the front at once
          fresh = new GameNote { Text = "DENBOX new", StartPosition = FormStartPosition.Manual, Bounds = new(240, 200, 360, 200) };
          fresh.Show(); SetForegroundWindow(fresh.Handle);
          break;
        case "done": Application.DoEvents(); fresh?.Close(); fresh = null; break;   // what came for it is written down first
        case "aim": aims = w[1] == "on"; if (aims) Cursor.Hide(); else Cursor.Show(); break;
      }
      Say("did " + w[0] + " " + said);
    }

    protected override void OnPaint(PaintEventArgs e) { if (mode == "black") e.Graphics.Clear(Color.Black); else GamePaint(e.Graphics, ClientSize, n, "Bring the parcel to gate 4"); }
  }

  /// One of the two windows, seen from the checks.
  sealed class GameSeen : IDisposable {
    readonly Process process;
    readonly ConcurrentQueue<string> did = new();
    readonly List<(long At, string What, int Place, long Mark, int X, int Y)> all = [];
    readonly ManualResetEventSlim there = new(false);
    string wrong = "";
    readonly HashSet<int> held = [];
    public IntPtr Window;
    public int Id;
    /// What is down in the window itself, by the last thing that it heard of each key.
    public int[] Held { get { lock (all) return [.. held]; } }
    public GameSeen(string name, int x, string kind = "") {
      process = Process.Start(With(Net48.Start(Path.Combine(Path.GetDirectoryName(Path.GetDirectoryName(Me)!)!, "boats", "Boats.exe"), kind == "" ? ["--game-window", name, x.ToString(CultureInfo.InvariantCulture)] : ["--game-window", name, x.ToString(CultureInfo.InvariantCulture), kind]), true))!;
      new Thread(() => {
        while (process.StandardOutput.ReadLine() is { } line) {
          var w = line.Split(' ');
          long N(int at) => long.Parse(w[at], CultureInfo.InvariantCulture);
          if (w[0] == "window") { Window = new(N(1)); Id = (int)N(2); there.Set(); }
          else if (w[0] == "did") did.Enqueue(line);
          else if (w[0] == "wrong") { wrong = line; there.Set(); }
          else lock (all) {
            all.Add((N(0), w[1], (int)N(2), N(3), (int)N(4), (int)N(5)));
            if (N(2) < GameKeys.Mouse) { if (w[1] is "down" or "repeat") held.Add((int)N(2)); else if (w[1] == "up") held.Remove((int)N(2)); }
          }
        }
      }) { IsBackground = true }.Start();
      // WebView2 starts a browser of its own, which took about 10 seconds in one run and was not there after 20 in another. Nothing is measured before the window is there.
      var since = Stopwatch.StartNew(); var came = there.Wait(kind == "web" ? 120_000 : 20_000);
      if (kind == "web") Console.WriteLine($"        it waited {since.Elapsed.TotalSeconds:0.0} s for its window");
      if (!came || wrong != "") {
        var ended = process.HasExited; if (!ended) process.Kill();
        throw new InvalidOperationException($"no window after {since.Elapsed.TotalSeconds:0.0} s, its program {(ended ? "had ended" : "was still running")} {wrong}");
      }
    }
    public string Tell(string line) { Order(line); return Answer(); }
    /// The two halves of Tell, for something that is done meanwhile.
    public void Order(string line) {
      while (did.TryDequeue(out _)) { }
      process.StandardInput.WriteLine(line); process.StandardInput.Flush();
    }
    public string Answer() {
      string? answer = null;
      return SpinWait.SpinUntil(() => did.TryDequeue(out answer), 5000) ? answer!.Substring(answer!.LastIndexOf(' ') + 1) : throw new InvalidOperationException("no answer");
    }
    public (long At, string What, int Place, long Mark, int X, int Y)[] All { get { lock (all) return [.. all]; } }
    public void Dispose() { try { process.Kill(); } catch (InvalidOperationException) { } process.Dispose(); }
  }

  /// Every event of the mouse as Windows tells it to a hook, for what is said when something is wrong.
  sealed class GameRaw : IDisposable {
    [StructLayout(LayoutKind.Sequential)] struct Dot { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] struct Event { public Dot At; public uint Data, Flags, Time; public IntPtr Extra; }
    delegate IntPtr Hook(int code, IntPtr message, IntPtr about);
    [DllImport("user32.dll")] static extern IntPtr SetWindowsHookExW(int kind, Hook hook, IntPtr module, uint thread);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr message, IntPtr about);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out Dot at);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandleW(string? name);
    readonly List<(long At, int Message, int X, int Y, int FromX, int FromY, uint Flags, long Extra)> all = [];
    readonly Hook hook;
    ApplicationContext? loop;
    public GameRaw() {
      hook = (code, message, about) => {
        if (code == 0) {
          var e = Marshal.PtrToStructure<Event>(about);
          GetCursorPos(out var from);
          lock (all) { all.Add((GameClock.Now, (int)message, e.At.X, e.At.Y, from.X, from.Y, e.Flags, e.Extra.ToInt64())); if (all.Count > 4000) all.RemoveRange(0, 2000); }
        }
        return CallNextHookEx(IntPtr.Zero, code, message, about);
      };
      var there = new ManualResetEventSlim(false);
      new Thread(() => { var h = SetWindowsHookExW(14, hook, GetModuleHandleW(null), 0); loop = new(); there.Set(); Application.Run(loop); UnhookWindowsHookEx(h); }) { IsBackground = true, Priority = ThreadPriority.Highest }.Start();
      there.Wait();
    }
    public void Clear() { lock (all) all.Clear(); }
    static string Said(IEnumerable<(long At, int Message, int X, int Y, int FromX, int FromY, uint Flags, long Extra)> some, long mark) =>
      string.Join("\n", some.Select(e => $"          {e.At / GameClock.Ms} ms {e.Message:x} to {e.X},{e.Y} from {e.FromX},{e.FromY} flags {e.Flags:x} {(e.Extra == mark ? "ours" : e.Extra.ToString("x", CultureInfo.InvariantCulture))}"));
    public string Last(int n, long mark) { lock (all) return Said(all.Skip(Math.Max(0, all.Count - n)).ToArray(), mark); }
    public string First(int n, long mark) { lock (all) return Said(all.Take(n).ToArray(), mark); }
    public void Dispose() => loop?.ExitThread();
  }

  /// Holds a key with the real sink and the real second process, until it is ended by force.
  static int GamePlayer(IntPtr window, bool alone) {
    var page = new GamePage(1L << 29);
    var backup = new GameBackup(page, () => { }, () => Net48.Start(Me, "--game-release"));
    if (!backup.Ready()) return 6;
    var hands = new GameHands(new GameSink(page.Mark) { Window = window }, page, _ => { }) { Rouse = backup.Rouse };
    hands.Begin(new() { Id = "a", Task = "t", Alone = alone, Keys = [0x11, 0x2A], Until = GameClock.Now + 30_000 * GameClock.Ms, Hold = 250 * GameClock.Ms, Rate = 60 }, []);
    for (var n = 1; ; n++) {
      var at = GameClock.Now;
      hands.Saw(n, at);
      foreach (var key in new[] { "shift", "w" }) hands.Act(new() { Lease = "a", Seq = n * 2 + (key == "w" ? 1 : 0), Basis = n, BasisNs = at, Kind = n == 1 ? "down" : "keep", Key = key }, () => "");
      if (n == 1) { Console.WriteLine("holding"); Console.Out.Flush(); }
      Thread.Sleep(20);
    }
  }

  static string[] GameNames() => [.. GameKeys.Codes.Where(p => p.Value < GameKeys.Mouse).Select(p => p.Key)];
  static readonly string[] GameLiveKinds = ["their other key", "their same key", "their mouse", "their click", "their wheel", "stop keys", "another window in front", "locked", "revoke", "the link ends", "caret", "neutral", "hold runs out", "lease runs out", "service silent", "second process gone"];

  /// `alone`: the keys go as messages to the game alone. They carry no mark and do not pass the hooks, so what the game itself heard is looked at instead, and the mouse stays with the person.
  static void GameRun(Form stage, string folder, int count, bool alone) {
    Directory.CreateDirectory(folder);
    using var target = new GameSeen("DENBOX target", 40);
    using var other = new GameSeen("DENBOX bystander", 560);
    var log = new ConcurrentQueue<string>();
    GameWindow? made = null;
    long mark = 0;
    using var talk = new GameTalk((contract, say) => new GamePlay(contract, say, SharedMemory.GetCurrentProcess, page => { mark = page.Mark; return made = new GameWindow(page.Mark, what => stage.BeginInvoke(what), _ => false, log.Enqueue); }, log.Enqueue, () => Net48.Start(Me, "--game-release")));
    // Sees every key and button of the whole PC as it passes, whoever sent it and whichever window gets it.
    var passed = new ConcurrentQueue<(long At, string Kind, int Place)>();
    using var watcher = new GameEar(1, h => passed.Enqueue((GameClock.Now, h.Kind, h.Place)), () => { }, _ => true);
    Is(watcher.Ready(), "keys of this PC can be heard");
    var person = new GameSink(0) { Window = target.Window };
    var place = GameKeys.Codes;

    using var raw = new GameRaw();
    var clicks = 0;
    bool Front(GameSeen which) {
      for (var i = 0; i < 20 && GetForegroundWindow() != which.Window; i++) { (which == target ? other : target).Tell("allow"); which.Tell("front"); Thread.Sleep(20); }
      if (GetForegroundWindow() == which.Window) return true;
      // The first time no program has the front, and Windows gives it only after a press of the person.
      var sink = new GameSink(0) { Window = which.Window };
      clicks++;
      sink.Point(.5, .4); sink.Press(256, true); sink.Press(256, false);
      return Within(2, () => GetForegroundWindow() == which.Window);
    }

    Console.WriteLine("the window");
    talk.Open();
    var world = made!;
    Is(Front(target), "the target comes to the front");
    var offered = talk.Ask("windows");
    var row = offered.GetProperty("windows").EnumerateArray().FirstOrDefault(w => w.GetProperty("window").GetInt64() == (uint)(long)target.Window);
    Is(row.ValueKind == JsonValueKind.Object && row.GetProperty("title").ValueEquals("DENBOX target") && row.GetProperty("pid").GetInt32() == target.Id && row.GetProperty("role").ValueEquals(""), "it is in the list", row);
    if (row.ValueKind != JsonValueKind.Object) throw new InvalidOperationException("not in the list: " + offered);
    Said Bound(long more) => new() { ["window"] = (long)(uint)(long)target.Window, ["pid"] = target.Id, ["started"] = row.GetProperty("started").GetInt64() + more };
    Is(GameNo(talk.Ask("bind", Bound(1))) == "gone", "not with another start");
    var took = talk.Ask("bind", Bound(0));
    Is(GameNo(took) == "" && took.GetProperty("front").GetBoolean(), "it is taken", took);

    var at = IntPtr.Zero;
    var slot = 0;
    (long Seq, long At, int W, int H, int Flags, byte[] Rgb)? Newest(long since = 0, int ms = 3000) {
      for (var end = GameClock.Now + ms * GameClock.Ms; GameClock.Now < end; Thread.Sleep(1)) if (GameNewest(at, slot) is { } p && p.At >= since) return p;
      return null;
    }
    string Resizes() => string.Join(" ", talk.News.Where(e => e.What.GetProperty("event").ValueEquals("resized")).Select(e => e.What.GetProperty("w") + "x" + e.What.GetProperty("h")));
    void Watch(string by) {
      Console.WriteLine("pictures by " + by);
      talk.Clear();
      var ring = talk.Ask("watch", new() { ["fps"] = 60, ["w"] = 320, ["h"] = 200 });
      if (GameNo(ring) != "") { Is(false, "the window can be seen", ring); return; }
      at = MapViewOfFile(new IntPtr(long.Parse(ring.GetProperty("ring").GetString()!.Substring(7), CultureInfo.InvariantCulture)), 4, 0, 0, UIntPtr.Zero);
      slot = ring.GetProperty("slot").GetInt32();
      Thread.Sleep(1500);
      var ages = new List<double>();
      long last = 0;
      for (var end = GameClock.Now + 2000 * GameClock.Ms; GameClock.Now < end; Thread.Sleep(1)) if (GameNewest(at, slot) is { } p && p.Seq != last) { last = p.Seq; ages.Add((GameClock.Now - p.At) / (double)GameClock.Ms); }
      Is(ages.Count > 20, "pictures come", $"{ages.Count} in two seconds; {string.Join("; ", log.Where(l => l.Contains("pictures")))}");
      if (ages.Count > 0) Console.WriteLine("        " + GameSpread("how old a picture is when it is seen", ages));
      var red = Newest() is { } one ? (one.Rgb[(one.H * 2 / 5 * one.W + one.W / 2) * 3], one.Rgb[(one.H * 2 / 5 * one.W + one.W / 2) * 3 + 1]) : default;
      var green = Newest() is { } two ? (two.Rgb[(two.H * 3 / 5 * two.W + two.W / 2) * 3], two.Rgb[(two.H * 3 / 5 * two.W + two.W / 2) * 3 + 1]) : default;
      Is(red.Item1 > 150 && red.Item2 < 80 && green.Item1 < 80 && green.Item2 > 100, "they show the window upright", $"{red} above, {green} below");
      target.Tell("size 700 360"); Is(talk.Event("resized") is { } r && Math.Abs((double)r.GetProperty("w").GetInt32() / r.GetProperty("h").GetInt32() - 700 / 360.0) < .1, "another size is told", Resizes());
      Thread.Sleep(500); Is(Newest(GameClock.Now) is { } after && Math.Abs((double)after.W / after.H - 700 / 360.0) < .1, "and the pictures have it", Newest() is { } s ? $"{s.W} x {s.H}" : "none");
      // Again and again, because a window has two sizes for a moment then, and a picture must never be cut by the wrong one.
      target.Tell("size 480 400"); Thread.Sleep(500); talk.Clear();
      for (var i = 0; i < 20; i++) { target.Tell(i % 2 == 0 ? "size 700 360" : "size 480 400"); Thread.Sleep(150 + 7 * i); }
      var sizes = talk.News.Where(x => x.What.GetProperty("event").ValueEquals("resized")).Select(x => (double)x.What.GetProperty("w").GetInt32() / x.What.GetProperty("h").GetInt32()).ToArray();
      Is(sizes.Length >= 15 && sizes.All(x => Math.Abs(x - 686 / 353.0) < .03 || Math.Abs(x - 466 / 393.0) < .03), "twenty new sizes, and no picture is cut", $"{sizes.Length}: {Resizes()}");
      target.Tell("frame off"); target.Tell("mode black"); Is(talk.Event("black", 6) != null, "black is told as black", Newest() is { } dark ? $"{dark.W} x {dark.H}, brightest {dark.Rgb.Max()}, window {GameWindow.Frame(target.Window)}" : "no picture");   // with its frame a window is never all black
      target.Tell("frame on"); target.Tell("size 480 400");
      target.Tell("mode still"); Thread.Sleep(800);
      Is(Newest(GameClock.Now) is { } still && (still.Flags & GameEyes.Same) != 0 && talk.Event("frozen", 0) == null, "a window that does not change is seen as the same, and not as frozen");
      target.Tell("mode moving"); Thread.Sleep(400);
      var look = talk.Ask("look", new() { ["x"] = 0, ["y"] = 0, ["w"] = 1, ["h"] = 1, ["most"] = 800 });
      if (GameNo(look) == "") File.WriteAllBytes(Path.Combine(folder, by == "PrintWindow" ? "print.png" : "graphics.png"), Convert.FromBase64String(look.GetProperty("png").GetString()!));
      var size = GameWindow.Frame(target.Window)!.Value.Size;
      Is(GameNo(look) == "" && Math.Abs(look.GetProperty("w").GetInt32() - size.Width) < 4 && Math.Abs(look.GetProperty("h").GetInt32() - size.Height) < 4, "a closer look at the whole window as it is now", GameNo(look) == "" ? $"{look.GetProperty("w")} x {look.GetProperty("h")}, window {size}" : look);
      var read = talk.Ask("ocr", new() { ["regions"] = new[] { new[] { 0.0, 0, 1, .5 } } }, 60);
      Is(GameNo(read) == "" && read.GetProperty("lines").EnumerateArray().Any(l => l.GetProperty("text").GetString()!.Contains("gate 4")), "the text in it is read", read);
    }
    world.Print = true; Watch("PrintWindow");
    world.Print = false; Watch("Windows.Graphics.Capture");

    // ---- keys
    var (revision, seq) = (0, 0L);
    var id = "";
    string Lease(string[] keys, params (string, object)[] more) {
      revision++; id = "l" + revision;
      var no = "";
      for (var i = 0; i < 40; i++, Thread.Sleep(50)) if ((no = GameNo(talk.Ask("lease", GameLeaseOf(id, revision, keys, [("way", alone ? "app" : "session"), .. more])))) != "person") break;
      return no;
    }
    var turn = new object();
    JsonElement Act(string kind, params (string, object)[] more) {
      lock (turn) {
        var f = GameNewest(at, slot);
        var q = new Said { ["lease"] = id, ["revision"] = revision, ["seq"] = ++seq, ["basis"] = f?.Seq ?? 1, ["basis_ns"] = f?.At ?? 1, ["kind"] = kind };
        foreach (var (k, v) in more) q[k] = v;
        return talk.Ask("act", q, 1);
      }
    }
    void Ready() { Front(target); person.Point(.5, .6); Thread.Sleep(320); talk.Clear(); }

    Console.WriteLine("every key once");
    var names = GameNames(); var missed = new List<string>();
    for (var part = 0; part < names.Length; part += 28) {
      var some = names.Skip(part).Take(28).ToArray();
      Ready();
      if (Lease(some) is { Length: > 0 } no) { Is(false, "a lease", no); continue; }
      Newest(GameClock.Now);
      foreach (var k in some) {
        var began = GameClock.Now;
        var sent = Act("pulse", ("key", k), ("ms", 40));
        bool Got(string what) => target.All.Any(e => e.At >= began && e.What == what && e.Place == place[k] && e.Mark == (alone ? 0 : mark));
        if (GameNo(sent) != "" || !SpinWait.SpinUntil(() => Got("down") && Got("up"), 600)) missed.Add(k + " " + GameNo(sent) + " " + string.Join(",", target.All.Where(e => e.At >= began && e.What != "move").Select(e => e.What + e.Place)));
      }
      talk.Ask("revoke", new() { ["why"] = "done" });
    }
    Is(missed.Count == 0, $"{names.Length} keys arrive as the keys they are{(alone ? "" : ", with our mark")}", string.Join("; ", missed));

    Ready(); missed.Clear();
    foreach (var k in GameKeys.Codes.Keys) {
      person.Press(place[k], true); Thread.Sleep(15);
      var held = world.Down();
      person.Press(place[k], false);
      if (!held.Contains(place[k]) || !SpinWait.SpinUntil(() => world.Down().Count == 0, 500)) missed.Add(k + ": " + string.Join(" ", held.Select(GameKeys.Name)));
    }
    Is(missed.Count == 0, "what the person holds before a lease is known, for every key", string.Join("; ", missed));

    Console.WriteLine("the mouse");
    if (alone) {
      Ready();
      Is(Lease(["w"], ("buttons", new[] { "mouse_left" }), ("axes", new[] { "mouse_x", "wheel", "pointer" })) == "shared", "a lease with the mouse is refused when the keys go to one window alone");
    }
    else {
    Ready();
    Is(Lease(["w"], ("buttons", new[] { "mouse_left" }), ("axes", new[] { "mouse_x", "mouse_y", "wheel", "pointer" })) == "", "a lease with the mouse");
    Newest(GameClock.Now);
    var box = GameWindow.Frame(target.Window)!.Value;
    Act("point", ("x", .25), ("y", .5)); Thread.Sleep(50);
    Is(GameSink.Now().At == GameSink.Spot(box, .25, .5), "the pointer goes to its place", $"{GameSink.Now().At}, {GameSink.Spot(box, .25, .5)}");
    var here = GameSink.Now().At; var moved = Act("move", ("dx", 11), ("dy", -7)); Thread.Sleep(50);
    Is(GameSink.Now().At == new Point(here.X + 11, here.Y - 7), "a movement is as long as asked", $"{GameSink.Now().At} {moved} {string.Join(" ", talk.News.Select(e => e.What))}\n{raw.Last(12, mark)}");
    var clicked = GameClock.Now;
    Act("button", ("key", "mouse_left"), ("ms", 40)); Act("wheel", ("dy", -2)); Thread.Sleep(200);
    Is(target.All.Where(e => e.At >= clicked && e.Mark == mark && e.What != "move").Select(e => e.What + e.Place).OrderBy(x => x, StringComparer.Ordinal).SequenceEqual(["down256", "up256", "wheel-240"]), "a click and the wheel arrive", string.Join(" ", target.All.Where(e => e.At >= clicked).Select(e => e.What + e.Place)));
    other.Tell($"place {box.X + box.Width / 2 - 100} {box.Y + 60} top"); Thread.Sleep(100);
    Is(GameNo(Act("point", ("x", .6), ("y", .5))) == "covered", "nothing is clicked on a window that lies over it");
    other.Tell("place 560 60 no");
    talk.Ask("revoke", new() { ["why"] = "done" });
    // Games that turn the view hide the pointer and put it back to the middle again and again. That must not count as the person.
    Ready(); target.Tell("aim on"); raw.Clear();
    Is(Lease(["w"], ("axes", new[] { "mouse_x" }), ("their_mouse", 0)) == "", "a lease for a game that hides the pointer");
    for (var i = 0; i < 40; i++, Thread.Sleep(25)) Act("move", ("dx", 15), ("dy", 0));
    Is(GameNo(Act("move", ("dx", 15), ("dy", 0))) == "", "a pointer that the game puts back is not the person", string.Join(" ", talk.News.Select(e => e.What)) + "\n" + raw.First(12, mark));
    target.Tell("aim off"); talk.Ask("revoke", new() { ["why"] = "done" });
    }

    Console.WriteLine("a text field");
    Ready(); target.Tell("field on");
    Is(Lease(["w"]) == "", "a lease"); Thread.Sleep(200); Newest(GameClock.Now);
    Is(GameNo(Act("pulse", ("key", "w"), ("ms", 40))) == "caret" && target.Tell("text") == "0", "nothing is typed into it");
    target.Tell("field off"); Thread.Sleep(150); Newest(GameClock.Now);
    Is(GameNo(Act("pulse", ("key", "w"), ("ms", 40))) == "", "afterwards the game goes on");
    talk.Ask("revoke", new() { ["why"] = "done" });

    // ---- interruptions
    Console.WriteLine($"{count} random interruptions, seed 7, and 400 times another window in front");
    var dice = new Random(7);
    var asked = 0; var (times, wrong, loud) = (new Dictionary<string, List<double>>(), new List<string>(), 0);
    // After the mixed ones, one kind alone: another window that comes to the front while keys are pressed is the one case in which a press could reach a window that nobody approved.
    const int Fronts = 400;
    for (var n = 0; n < count + Fronts && wrong.Count < 40; n++) {
      var kind = n < count ? GameLiveKinds[n % GameLiveKinds.Length] : "another window in front";
      if (kind == "service silent" && n / GameLiveKinds.Length % 3 != 0) kind = "their other key";
      var scene = kind == "service silent" ? "long press" : (alone ? new[] { "chord", "steering", "long press" } : new[] { "chord", "steering", "drag", "long press" })[dice.Next(alone ? 3 : 4)];
      void Wrong(string what) => wrong.Add($"{n} {kind}, {scene}: {what}");
      Ready();
      while (passed.TryDequeue(out _)) { }
      if (Lease(["w", "a", "s", "d", "shift", "space"], ("long", new[] { "space" }), ("buttons", alone ? [] : new[] { "mouse_left" }), ("axes", alone ? [] : new[] { "mouse_x", "mouse_y" }), ("until_ns", GameClock.Now + (kind == "lease runs out" ? 400 : 20_000) * GameClock.Ms)) is { Length: > 0 } refused) { Wrong("no lease: " + refused); talk.Open(); talk.Ask("bind", Bound(0)); Again(); continue; }
      Newest(GameClock.Now);
      string[] mine = scene switch { "chord" => ["shift", "w"], "steering" => ["w", "a"], "drag" => ["mouse_left"], _ => ["space"] };
      foreach (var k in mine) {
        var r = scene == "long press" ? Act("pulse", ("key", k), ("ms", 1500)) : Act("down", ("key", k));
        if (GameNo(r) != "" && kind != "lease runs out") Wrong(k + " not pressed: " + GameNo(r));
      }
      using var quit = new ManualResetEvent(false);
      var quiet = kind is "service silent" or "hold runs out";
      var e = new Random(dice.Next());
      var player = new Thread(() => {
        while (!quit.WaitOne(e.Next(0, 8)))
          switch (e.Next(5)) {
            case 0: Act("move", ("dx", e.Next(-3, 4)), ("dy", 1)); break;
            case 1: Act("down", ("key", "s")); break;
            case 2: Act("up", ("key", "s")); break;
            default: if (scene != "long press") foreach (var k in mine) Act("keep", ("key", k)); break;
          }
      }) { IsBackground = true };
      if (!quiet) player.Start();
      Thread.Sleep(dice.Next(0, 60));
      var same = place[mine[0]];
      var start = GameClock.Now;
      var ends = kind is not ("caret" or "neutral" or "hold runs out");
      switch (kind) {
        case "their other key": person.Press(place["j"], true); break;
        case "their same key": person.Press(same, true); break;
        case "their mouse": person.Point(.4, .7); break;
        case "their click": person.Press(257, true); break;
        case "their wheel": person.Wheel(0, 1); break;
        case "stop keys": foreach (var k in new[] { "ctrl", "alt", "f10" }) person.Press(place[k], true); break;
        case "another window in front":
          // Windows takes the leave to come to the front back with the next input, and there is input all the time here. So it is asked until the window really is there.
          for (var i = 0; i < 100 && GetForegroundWindow() != other.Window; i++) { target.Tell("allow"); start = GameClock.Now; other.Tell("front"); if (i > 0) asked++; }
          if (GetForegroundWindow() != other.Window) Wrong("the other window did not come to the front");
          break;
        case "locked": world.Away("locked"); break;
        case "revoke": talk.Ask("revoke", new() { ["why"] = "done" }); break;
        case "the link ends": talk.Close(); break;
        case "caret": target.Tell("field on"); start = GameClock.Now; break;
        case "neutral": quit.Set(); player.Join(); start = GameClock.Now; talk.Ask("neutral"); break;
        case "service silent": talk.Quiet = true; start += GameHands.Silent; break;
        case "second process gone": { using var p = Process.GetProcessById(talk.Play.Second); start = GameClock.Now; p.Kill(); break; }
      }
      if (ends && kind != "the link ends") { if (!SpinWait.SpinUntil(() => talk.News.Any(x => x.What.GetProperty("event").ValueEquals("released") && x.What.GetProperty("over").GetBoolean()), 2500)) Wrong("nobody was told"); }
      else Thread.Sleep(kind == "hold runs out" ? 300 : 100);
      Thread.Sleep(30);
      if (ends && kind != "the link ends" && GameNo(Act("down", ("key", "d"))) != "over") Wrong("pressed after the end");
      quit.Set();
      if (!quiet && player.IsAlive) player.Join();
      talk.Quiet = false;
      // The first of the three keys is a key of the person already, and the ear is gone right after it.
      if (kind == "stop keys" && !talk.News.Any(x => x.What.GetProperty("event").GetString() is "stop" or "taken")) Wrong("the stop keys were not told");
      // What the person holds goes up last, by their own finger.
      Thread.Sleep(20);
      var left = kind == "their same key" ? same : -1;
      if (left >= 0 && ends && !world.Down().Contains(left)) Wrong("the person's key was let go");
      person.Press(place["j"], false); person.Press(257, false); foreach (var k in new[] { "f10", "alt", "ctrl" }) if (kind == "stop keys") person.Press(place[k], false);
      if (left >= 0) person.Press(left, false);
      if (!ends) talk.Ask("revoke", new() { ["why"] = "done" });
      if (kind == "caret") target.Tell("field off");
      var ours = new HashSet<int>(new[] { "w", "a", "s", "d", "shift", "space", "mouse_left" }.Select(k => place[k]));
      if (!SpinWait.SpinUntil(() => world.Down().Count == 0, 500)) {
        Wrong("still down: " + string.Join(" ", world.Down().Select(GameKeys.Name)) + (wrong.Count < 3 ? $", brought to the front with {clicks} clicks\n" + raw.Last(30, mark) : ""));
        foreach (var p in world.Down()) person.Press(p, false);   // so that the next one begins with nothing down
      }
      if (alone && !SpinWait.SpinUntil(() => target.Held.Length == 0, 500)) Wrong("still down in the game: " + string.Join(" ", target.Held.Select(GameKeys.Name)));
      // The last of our keys that came up, seen where all keys of the PC pass. When the service is silent, the time counts from the end of what is allowed, and its last word was a moment earlier: so
      // that one can be less than nothing.
      var ups = (alone ? target.All.Select(x => (x.At, Kind: x.What, x.Place)) : passed).Where(x => x.Kind == "up" && x.Place != left && ours.Contains(x.Place) && x.At >= start - (kind == "service silent" ? GameHands.Silent : 0)).Select(x => (x.At - start) / (double)GameClock.Ms).ToArray();
      if (kind is "hold runs out" or "lease runs out") ups = [.. talk.News.Where(x => x.What.GetProperty("event").ValueEquals("released") && x.What.GetProperty("why").GetString() is "hold" or "time").Select(x => (x.What.GetProperty("done_ns").GetInt64() - x.What.GetProperty("asked_ns").GetInt64()) / (double)GameClock.Ms)];
      if (ups.Length > 0 && kind != "caret") { if (!times.TryGetValue(kind, out var list)) times[kind] = list = []; list.Add(ups.Max()); }
      if (kind == "the link ends") { talk.Open(); talk.Ask("bind", Bound(0)); Again(); }
      loud++;
    }
    void Again() {
      var r = talk.Ask("watch", new() { ["fps"] = 60, ["w"] = 320, ["h"] = 200 });
      if (GameNo(r) != "") { wrong.Add("no pictures again: " + GameNo(r)); return; }
      slot = r.GetProperty("slot").GetInt32();
      at = MapViewOfFile(new IntPtr(long.Parse(r.GetProperty("ring").GetString()!.Substring(7), CultureInfo.InvariantCulture)), 4, 0, 0, UIntPtr.Zero);
    }
    Is(wrong.Count == 0 && loud == count + Fronts, $"{loud} interruptions, and no key stayed down", string.Join("\n        ", wrong.Take(20)));
    foreach (var (kind, t) in times.OrderBy(p => p.Key, StringComparer.Ordinal)) Console.WriteLine("        " + GameSpread(kind, t));
    if (times.Count > 0) Console.WriteLine("        " + GameSpread("every kind together", [.. times.SelectMany(p => p.Value)]));
    Console.WriteLine($"        another window in front: asked {asked} times more than once; presses and movements of ours held back at the last moment: {GameEar.Late}");
    var stops = times.Where(p => p.Key is "their other key" or "their same key" or "their mouse" or "their click" or "their wheel" or "stop keys" or "revoke").SelectMany(p => p.Value).OrderBy(x => x).ToList();
    if (stops.Count > 0) { Console.WriteLine("        " + GameSpread("all stops by the person", stops)); Is(stops[Math.Max(0, (int)Math.Ceiling(stops.Count * .99) - 1)] <= 100, "99 of 100 stops take at most 100 ms until the last key is up"); }
    talk.Close();

    Console.WriteLine("a player that is ended by force");
    Front(target);
    foreach (var (how, times2, most) in new[] { ("ended", 25, 100.0), ("stopped in the middle", 10, 1500.0) }) {
      var (took2, wrong2) = (new List<double>(), new List<string>());
      for (var n = 0; n < times2; n++) {
        while (passed.TryDequeue(out _)) { }
        using var p = Process.Start(With(Net48.Start(Me, "--game-player", target.Window.ToInt64().ToString(CultureInfo.InvariantCulture), alone ? "app" : "session")))!;
        int[] Down() => alone ? target.Held : [.. world.Down()];
        if (p.StandardOutput.ReadLine() != "holding") { wrong2.Add("it did not begin"); continue; }
        Thread.Sleep(dice.Next(0, 200));
        if (Down().Length != 2) wrong2.Add("it held " + string.Join(" ", Down().Select(GameKeys.Name)));
        var start = GameClock.Now;
        if (how == "ended") p.Kill(); else _ = NtSuspendProcess(p.Handle);
        if (!SpinWait.SpinUntil(() => Down().Length == 0, 5000)) wrong2.Add("still down: " + string.Join(" ", Down().Select(GameKeys.Name)));
        Thread.Sleep(20);
        if ((alone ? target.All.Select(x => (x.At, Kind: x.What, x.Place)) : passed).Where(x => x.Kind == "up" && x.At >= start).Select(x => (x.At - start) / (double)GameClock.Ms).ToArray() is { Length: > 0 } ups) took2.Add(ups.Max());
        if (how != "ended") {   // it wakes up again and must not go on
          _ = NtResumeProcess(p.Handle); Thread.Sleep(300);
          if (Down().Length != 0) wrong2.Add("it pressed again");
          p.Kill();
        }
      }
      Is(wrong2.Count == 0 && took2.Count == times2, how + ": the second process lets go", string.Join("; ", wrong2.Take(10)));
      if (took2.Count > 0) { Console.WriteLine("        " + GameSpread("until the last key is up", took2)); Is(took2.Max() <= most, $"within {most} ms"); }
    }

    // Without a mark: whatever key goes down there. The person of this check presses none while that window is in front.
    var strange = other.All.Where(x => alone ? x.What is "down" or "repeat" && x.Place < GameKeys.Mouse : x.Mark == mark).ToArray();
    // Windows gives every key that comes up to the window that is in front then. So the other window can hear that a key was let go, and nothing else.
    Is(strange.All(x => x.What == "up"), "the window beside it got no key and no movement of ours", string.Join("; ", strange.Where(x => x.What != "up").Take(10).Select(x => $"{x.What} {x.Place}")) + $", {strange.Count(x => x.What != "up")} in all");
    Console.WriteLine($"        it heard {strange.Length} of our keys come up, after it had come to the front");
    foreach (var line in log.Distinct()) Console.WriteLine("        log: " + line);
  }
}
