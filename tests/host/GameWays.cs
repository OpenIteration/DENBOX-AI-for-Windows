using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Denbox.Tests;

/// Games hear their keys in different ways. Three windows of our own do it in the common ones, and each gets the same keys twice: through the stream of all programs, and as messages to it alone.
/// It is said which of them heard what, and whether the picture changed. No game of anybody else is here, so nothing is known about one. Real windows and keys, so it runs only where GameLive.cs runs.
static partial class Checks {
  static readonly string[] GameWayKeys = ["w", "a", "space", "up", "right", "shift", "return", "1"];

  /// A page in WebView2 that listens to keydown and keyup, and shows a white field while a key is down.
  sealed class GameWeb : GameNote {
    readonly WebView2 view = new() { Dock = DockStyle.Fill };
    readonly string place = Path.Combine(Path.GetTempPath(), "denbox game " + Guid.NewGuid().ToString("N"));
    static readonly Dictionary<string, string> Codes = new() { ["KeyW"] = "w", ["KeyA"] = "a", ["Space"] = "space", ["ArrowUp"] = "up", ["ArrowRight"] = "right", ["ShiftLeft"] = "shift", ["Enter"] = "return", ["Digit1"] = "1" };
    public GameWeb(string name, int x) {
      Text = name; StartPosition = FormStartPosition.Manual; Bounds = new(x, 60, 480, 400);
      Controls.Add(view);
      Activated += (_, _) => view.Focus();
      Shown += async (_, _) => {
        try { await view.EnsureCoreWebView2Async(await CoreWebView2Environment.CreateAsync(null, place)); }
        catch (Exception e) { Say("wrong " + e.GetType().Name + " " + e.Message.Replace('\r', ' ').Replace('\n', ' ')); return; }
        view.CoreWebView2.WebMessageReceived += (_, e) => {
          var w = e.TryGetWebMessageAsString().Split(' ');
          if (w[0] == "ready") { Say($"window {Handle.ToInt64()} {Process.GetCurrentProcess().Id}"); GameOrders(this, _ => view.Focus()); }
          else Say($"{GameClock.Now} {(w[0] == "keydown" ? "down" : "up")} {(Codes.TryGetValue(w[1], out var k) ? GameKeys.Codes[k] : 0)} 0 0 0");
        };
        view.CoreWebView2.NavigateToString("<body style='margin:0;background:#a22'><script>const down=new Set();for(const kind of ['keydown','keyup'])addEventListener(kind,e=>{e.preventDefault();kind=='keydown'?down.add(e.code):down.delete(e.code);document.body.style.background=down.size?'#fff':'#a22';if(!e.repeat)chrome.webview.postMessage(kind+' '+e.code)},true);chrome.webview.postMessage('ready')</script>");
      };
    }
  }

  /// Looks past the messages: at the keyboard itself (raw input), at what Windows says is down now (GetAsyncKeyState), and at what this window's line of messages says is down (GetKeyState).
  /// Each shows a white field of its own.
  sealed class GameDirect : GameNote {
    [StructLayout(LayoutKind.Sequential)] struct Device { public ushort Page, Usage; public uint Flags; public IntPtr Target; }
    [DllImport("user32.dll", SetLastError = true)] static extern bool RegisterRawInputDevices([In] Device[] all, uint count, uint size);
    [DllImport("user32.dll")] static extern uint GetRawInputData(IntPtr input, uint what, byte[] to, ref uint size, uint header);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern short GetKeyState(int key);
    readonly System.Windows.Forms.Timer clock = new() { Interval = 5 };
    readonly HashSet<(string Way, int Place)> down = [];
    public GameDirect(string name, int x) {
      Text = name; StartPosition = FormStartPosition.Manual; Bounds = new(x, 60, 480, 400); DoubleBuffered = true;
      clock.Tick += (_, _) => {
        foreach (var k in GameWayKeys) {
          var place = GameKeys.Codes[k];
          var key = GameKeys.Meaning(place, GetKeyboardLayout(0));
          Heard("async", place, GetForegroundWindow() == Handle && GetAsyncKeyState(key) < 0);
          Heard("state", place, GetKeyState(key) < 0);
        }
      };
      Shown += (_, _) => {
        if (!RegisterRawInputDevices([new() { Page = 1, Usage = 6, Target = Handle }], 1, (uint)Marshal.SizeOf<Device>())) Say("0 failed 0 0 0 0");
        clock.Start();
        Say($"window {Handle.ToInt64()} {Process.GetCurrentProcess().Id}");
        GameOrders(this, _ => { });
      };
    }
    void Heard(string way, int place, bool isDown) {
      if (!(isDown ? down.Add((way, place)) : down.Remove((way, place)))) return;
      Say($"{GameClock.Now} {way}{(isDown ? "down" : "up")} {place} 0 0 0");
      Invalidate();
    }
    protected override void WndProc(ref Message m) {
      if (m.Msg == 0xFF) {   // WM_INPUT
        uint size = 64;
        var data = new byte[size];
        // RAWINPUTHEADER is 24 bytes on 64 bits; then the scan code, the flags (1: up, 2: E0) and more.
        if (GetRawInputData(m.LParam, 0x10000003, data, ref size, 24) is > 0 and < 65 && BitConverter.ToUInt32(data, 0) == 1) {
          var (scan, flags) = (BitConverter.ToUInt16(data, 24), BitConverter.ToUInt16(data, 26));
          Heard("raw", scan & 0x7F | ((flags & 2) != 0 ? GameKeys.Far : 0), (flags & 1) == 0);
        }
      }
      base.WndProc(ref m);
    }
    protected override void OnPaint(PaintEventArgs e) {
      e.Graphics.Clear(Color.DarkRed);
      foreach (var (way, _) in down) e.Graphics.FillRectangle(Brushes.White, way == "raw" ? 20 : way == "async" ? 160 : 300, 100, 120, 120);
    }
  }

  [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(uint process);

  static void GameOrders(Form of, Action<string> then) =>
    new Thread(() => {
      while (Console.In.ReadLine() is { } line) of.Invoke(new Action(() => {
        if (line == "allow") AllowSetForegroundWindow(0xFFFFFFFF); else if (line == "front") { SetForegroundWindow(of.Handle); then(line); }
        lock (Console.Out) { Console.WriteLine("did " + line + " "); Console.Out.Flush(); }
      }));
      of.BeginInvoke(new Action(of.Close));
    }) { IsBackground = true }.Start();

  static int GameWays() {
    using var stage = new Form();
    _ = stage.Handle;
    new Thread(() => {
      try { foreach (var kind in new[] { "", "web", "direct" }) GameWay(stage, kind); }
      catch (Exception e) { Is(false, "the checks ran to their end", e); }
      finally { stage.BeginInvoke(new Action(Application.ExitThread)); }
    }) { IsBackground = true }.Start();
    Application.Run();
    Console.WriteLine(bad == 0 ? "All checks passed" : $"{bad} check(s) failed");
    return bad == 0 ? 0 : 1;
  }

  static void GameWay(Form stage, string kind) {
    Console.WriteLine(kind switch { "" => "a window that takes its keys from messages", "web" => "a page in WebView2", _ => "a window that looks past the messages: raw input, GetAsyncKeyState, GetKeyState" });
    using var target = new GameSeen("DENBOX target", 40, kind);
    using var other = new GameSeen("DENBOX bystander", 560);
    using var talk = new GameTalk((contract, say) => new GamePlay(contract, say, SharedMemory.GetCurrentProcess, page => new GameWindow(page.Mark, what => stage.BeginInvoke(what), _ => false, _ => { }), _ => { }, () => Net48.Start(Me, "--game-release")));
    talk.Open();
    for (var i = 0; i < 20 && GetForegroundWindow() != target.Window; i++) { other.Tell("allow"); target.Tell("front"); Thread.Sleep(20); }
    if (GetForegroundWindow() != target.Window) { var person = new GameSink(0) { Window = target.Window }; person.Point(.5, .9); person.Press(256, true); person.Press(256, false); }
    Is(Within(3, () => GetForegroundWindow() == target.Window), "it comes to the front");
    var row = talk.Ask("windows").GetProperty("windows").EnumerateArray().First(w => w.GetProperty("window").GetInt64() == (uint)(long)target.Window);
    Is(GameNo(talk.Ask("bind", new() { ["window"] = (long)(uint)(long)target.Window, ["pid"] = target.Id, ["started"] = row.GetProperty("started").GetInt64() })) == "", "it is taken");
    var ring = talk.Ask("watch", new() { ["fps"] = 60, ["w"] = 320, ["h"] = 200 });
    var at = MapViewOfFile(new IntPtr(long.Parse(ring.GetProperty("ring").GetString()!.Substring(7), CultureInfo.InvariantCulture)), 4, 0, 0, UIntPtr.Zero);
    var slot = ring.GetProperty("slot").GetInt32();
    Thread.Sleep(1200);
    var part = new GameSink(0) { Window = target.Window }.Part().Window;
    var name = new System.Text.StringBuilder(200);
    _ = GetClassNameW(part, name, name.Capacity);
    Console.WriteLine($"        the keyboard belongs to {(part == target.Window ? "the window itself" : "a part of it")}, {name}");
    string[] ears = kind == "direct" ? ["raw", "async", "state", ""] : [""];
    foreach (var way in new[] { "session", "app" }) {
      var (heard, changed, wrong) = (ears.ToDictionary(e => e, _ => 0), 0, new List<string>());
      var no = "";
      for (var i = 0; i < 40; i++, Thread.Sleep(50)) if ((no = GameNo(talk.Ask("lease", GameLeaseOf("l" + way, way == "app" ? 2 : 1, GameWayKeys, ("way", way))))) != "person") break;
      if (no != "") { Is(false, "a lease", no); continue; }
      Thread.Sleep(300);
      var seq = 0L;
      for (var n = 0; n < 3 * GameWayKeys.Length; n++) {
        var key = GameWayKeys[n % GameWayKeys.Length];
        if (GameNewest(at, slot) is not { } before) { wrong.Add("no picture"); continue; }
        var began = GameClock.Now;
        if (GameNo(talk.Ask("act", new() { ["lease"] = "l" + way, ["revision"] = way == "app" ? 2 : 1, ["seq"] = ++seq, ["basis"] = before.Seq, ["basis_ns"] = before.At, ["kind"] = "pulse", ["key"] = key, ["ms"] = 180 })) is { Length: > 0 } bar) { wrong.Add($"{key}: {bar}"); Thread.Sleep(100); continue; }
        // The windows stand still otherwise, but the plain one is always moving, so nothing is said of its picture. All 24 keys fit into the 20 seconds of the lease.
        if (SpinWait.SpinUntil(() => GameNewest(at, slot) is { } p && p.At > began && p.At < began + 260 * GameClock.Ms && GameDiffers(before.Rgb, p.Rgb), 350)) changed++;
        while (GameClock.Now < began + 420 * GameClock.Ms) Thread.Sleep(5);
        foreach (var e in ears) if (target.All.Any(x => x.At >= began && x.What == e + "down" && x.Place == GameKeys.Codes[key]) && target.All.Any(x => x.At >= began && x.What == e + "up" && x.Place == GameKeys.Codes[key])) heard[e]++;
      }
      talk.Ask("revoke", new() { ["why"] = "done" });
      Thread.Sleep(300);
      var how = way == "app" ? "as messages to it alone" : "through the stream of all programs";
      foreach (var e in ears) Console.WriteLine($"        {how}, heard {(e switch { "raw" => "by raw input", "async" => "by GetAsyncKeyState", "state" => "by GetKeyState", _ => kind == "web" ? "by the page" : "as messages" })}: {heard[e]} of {3 * GameWayKeys.Length}");
      if (kind != "") Console.WriteLine($"        {how}, the picture changed: {changed} of {3 * GameWayKeys.Length}");
      Is(wrong.Count == 0, how + ": every key could be sent", string.Join("; ", wrong.Take(6)));
      if (way == "session" || kind != "direct") Is(heard.Values.All(v => v == 3 * GameWayKeys.Length), how + ": every key is heard");
    }
    Is(!other.All.Any(x => x.What is "down" or "repeat" && x.Place < GameKeys.Mouse), "the window beside it got no key");
    talk.Close();
  }

  static bool GameDiffers(byte[] a, byte[] b) {
    if (a.Length != b.Length) return true;
    var n = 0;
    for (var i = 0; i < a.Length; i += 3) if (Math.Abs(a[i + 1] - b[i + 1]) > 60) n++;
    return n > 200;   // of the green of 64,000 points at most
  }
}
