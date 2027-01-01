using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Denbox.Tests;

/// One case alone, thousands of times: another window comes to the front while keys are pressed. It is the only one in which a press of ours could reach a window that nobody approved. Everything is
/// real as in GameLive.cs, and it runs only where that runs. Half of the presses fall at random, half are aimed at the very moment of the change, which no game does.
static partial class Checks {
  static readonly string[] GamePlain = ["w", "a", "s", "d", "e", "1"], GameDoing = ["return", "escape", "backspace", "tab", "space", "f5"];

  /// What Windows tells about windows of other programs that appear and come to the front, with the time at which it was heard here.
  sealed class GameSigns : IDisposable {
    delegate void Seen(IntPtr hook, uint what, IntPtr window, int thing, int child, uint thread, uint time);
    [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module, Seen seen, uint process, uint thread, uint how);
    [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint which);
    [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
    [DllImport("kernel32.dll")] static extern uint GetTickCount();
    readonly List<(long At, uint What, IntPtr Window, int Late)> all = [];
    readonly Seen seen;
    ApplicationContext? loop;
    /// `every`: all that Windows tells, of everything.
    public GameSigns(bool every = false) {
      var desktop = GetDesktopWindow();
      seen = (_, what, window, thing, child, _, time) => {
        if (!every && (what == 0x8004 ? window != desktop : what >= 0x8000 && (thing != 0 || child != 0 || window == IntPtr.Zero || GetAncestor(window, 1) != desktop))) return;   // OBJID_WINDOW; GA_PARENT: a window of its own, no part of one. What lies over what is told of the desktop
        var late = unchecked((int)(GetTickCount() - time));
        lock (all) { all.Add((GameClock.Now, what, window, late)); if (all.Count > 20_000) all.RemoveRange(0, 10_000); }
      };
      var there = new ManualResetEventSlim(false);
      new Thread(() => {
        var hooks = (every ? [(1u, 0x7FFFFFFFu)] : new[] { (3u, 3u), (8u, 8u), (0x8000u, 0x8000u), (0x8002u, 0x8002u), (0x8004u, 0x8004u) }).Select(p => SetWinEventHook(p.Item1, p.Item2, IntPtr.Zero, seen, 0, 0, 0)).ToArray();   // foreground, capture start, create, show, reorder
        loop = new(); there.Set(); Application.Run(loop);
        foreach (var h in hooks) UnhookWinEvent(h);
      }) { IsBackground = true, Priority = ThreadPriority.Highest }.Start();
      there.Wait();
    }
    public (long At, uint What, IntPtr Window, int Late)[] Since(long at) { lock (all) return [.. all.Where(e => e.At >= at)]; }
    public void Dispose() => loop?.ExitThread();
  }

  static int GameFronts(string how, int count, bool alone) {
    using var stage = new Form();
    _ = stage.Handle;
    new Thread(() => {
      try { GameFrontRun(stage, how == "new", count, alone); }
      catch (Exception e) { Is(false, "the checks ran to their end", e); }
      finally { stage.BeginInvoke(new Action(Application.ExitThread)); }
    }) { IsBackground = true }.Start();
    Application.Run();
    Console.WriteLine(bad == 0 ? "All checks passed" : $"{bad} check(s) failed");
    return bad == 0 ? 0 : 1;
  }

  /// `alone`: the keys go as messages to the game alone. A message carries no mark, so then every key that the other window hears counts, whoever sent it: the person of this check only clicks. The mouse
  /// has no such way, so there are no clicks of ours.
  static void GameFrontRun(Form stage, bool fresh, int count, bool alone) {
    using var target = new GameSeen("DENBOX target", 40);
    using var other = new GameSeen("DENBOX bystander", 560);
    other.Tell("place 260 160 no");   // the pointer stands where both are, so a click goes to the one in front
    var log = new ConcurrentQueue<string>();
    long mark = 0;
    using var talk = new GameTalk((contract, say) => new GamePlay(contract, say, SharedMemory.GetCurrentProcess, page => { mark = page.Mark; return new GameWindow(page.Mark, what => stage.BeginInvoke(what), _ => false, log.Enqueue); }, log.Enqueue, () => Net48.Start(Me, "--game-release")));
    var passed = new ConcurrentQueue<(long At, int Place)>();
    using var watcher = new GameEar(1, h => { if (h.Kind == "down") passed.Enqueue((GameClock.Now, h.Place)); }, () => { }, _ => true);
    Is(watcher.Ready(), "keys of this PC can be heard");
    using var signs = new GameSigns();
    var clicks = 0;
    bool There(IntPtr window) => GetForegroundWindow() == window;
    bool Front(GameSeen which) {
      for (var i = 0; i < 20 && !There(which.Window); i++) { (which == target ? other : target).Tell("allow"); which.Tell("front"); if (!There(which.Window)) Thread.Sleep(10); }
      if (There(which.Window)) return true;
      var sink = new GameSink(0) { Window = which.Window };   // the first time no program has the front, and Windows gives it only after a press of the person
      clicks++;
      sink.Point(.1, .4); sink.Press(256, true); sink.Press(256, false);
      return Within(2, () => There(which.Window));
    }
    talk.Open();
    Is(Front(target), "the target comes to the front");
    var row = talk.Ask("windows").GetProperty("windows").EnumerateArray().First(w => w.GetProperty("window").GetInt64() == (uint)(long)target.Window);
    Is(GameNo(talk.Ask("bind", new() { ["window"] = (long)(uint)(long)target.Window, ["pid"] = target.Id, ["started"] = row.GetProperty("started").GetInt64() })) == "", "it is taken");
    var ring = talk.Ask("watch", new() { ["fps"] = 60, ["w"] = 320, ["h"] = 200 });
    var at = MapViewOfFile(new IntPtr(long.Parse(ring.GetProperty("ring").GetString()!.Substring(7), CultureInfo.InvariantCulture)), 4, 0, 0, UIntPtr.Zero);
    var slot = ring.GetProperty("slot").GetInt32();
    var (revision, seq) = (0, 0L);
    var wrong = new List<string>();
    var turn = new object();
    var refused = new Dictionary<string, int>();
    static string Kind(int place) => place >= GameKeys.Mouse ? "clicks" : GameDoing.Any(k => GameKeys.Codes[k] == place) ? "keys that do something" : "keys that write";
    string Press(string key) {
      lock (turn) {
        var f = GameNewest(at, slot);
        var no = GameNo(talk.Ask("act", new() { ["lease"] = "l" + revision, ["revision"] = revision, ["seq"] = ++seq, ["basis"] = f?.Seq ?? 1, ["basis_ns"] = f?.At ?? 1, ["kind"] = "pulse", ["key"] = key, ["ms"] = 10 }, 2));
        var of = Kind(GameKeys.Codes[key]) + ", " + (no == "" ? "sent" : no);
        refused[of] = refused.TryGetValue(of, out var n) ? n + 1 : 1;
        return no;
      }
    }

    // How often it can happen at all: Windows gives the front only to a program that has a right to it.
    void Lease() {
      revision++;
      var no = "";
      for (var i = 0; i < 40; i++, Thread.Sleep(25)) if ((no = GameNo(talk.Ask("lease", GameLeaseOf("l" + revision, revision, [.. GamePlain, .. GameDoing], ("buttons", alone ? [] : new[] { "mouse_left" }), ("way", alone ? "app" : "session"))))) != "person") break;
      if (no != "") throw new InvalidOperationException($"no lease: {no}; {talk.Ask("status")}; heard {string.Join(" ", talk.News.Select(x => x.What))}\n        {string.Join("\n        ", wrong)}");
      var now = GameClock.Now;
      SpinWait.SpinUntil(() => GameNewest(at, slot) is { } p && p.At >= now, 2000);
    }
    new GameSink(0) { Window = target.Window }.Point(.7, .6); Thread.Sleep(320);
    Lease();
    int jumped = 0;
    for (var i = 0; i < 60; i++) { Press("w"); other.Tell("front"); Thread.Sleep(20); if (!There(target.Window)) { jumped++; Front(target); Lease(); } }
    Console.WriteLine($"        a program without leave asked for the front 60 times while keys were pressed, and got it {jumped} times");
    talk.Ask("revoke", new() { ["why"] = "done" });

    Console.WriteLine($"{count} times {(fresh ? "a new window" : "a window that was there already")} comes to the front, keys {(alone ? "as messages to the game alone" : "in the stream of all programs")}, seed 11");
    var dice = new Random(11);
    var (changes, withdrawn) = (0, 0);
    var pressed = new Dictionary<string, int>();
    List<double> told = [], created = [], shown = [], order = [];
    int Got(GameSeen of, string kind) => of.All.Count(x => x.What == "down" && Ours(x) && Kind(x.Place) == kind);
    bool Ours((long At, string What, int Place, long Mark, int X, int Y) x) => alone ? x.What is "down" or "up" or "repeat" && x.Place < GameKeys.Mouse : x.Mark == mark;
    string[] kinds = ["keys that write", "keys that do something", "clicks"];
    Thread.Sleep(300);
    var earlier = kinds.ToDictionary(k => k, k => Got(target, k));   // what came before the count begins
    var began = GameClock.Now;
    for (var n = 0; n < count && wrong.Count < 20; n++) {
      if (!Front(target)) { wrong.Add($"{n}: the target did not come back"); continue; }
      Lease();
      while (passed.TryDequeue(out _)) { }
      using var quit = new ManualResetEvent(false);
      var e = new Random(dice.Next());
      string Any() => e.Next(alone ? 2 : 3) switch { 0 => GamePlain[e.Next(GamePlain.Length)], 1 => GameDoing[e.Next(GameDoing.Length)], _ => "mouse_left" };
      var aimed = n % 2 == 1;
      var player = new Thread(() => { while (!quit.WaitOne(e.Next(5, 45))) Press(Any()); }) { IsBackground = true };
      if (!aimed) player.Start();
      Thread.Sleep(10 + dice.Next(0, 120));
      bool Gone() => GetForegroundWindow() is var w && w != target.Window && w != IntPtr.Zero;
      var start = GameClock.Now;
      // The next input takes the leave to come to the front back, so it is asked until the window really is there.
      for (var i = 0; i < 60 && !Gone(); i++) {
        if (i > 0) { withdrawn++; if (fresh) other.Tell("done"); }
        target.Tell("allow");
        start = GameClock.Now;
        other.Order(fresh ? "new" : "front");
        if (aimed) { var wait = GameClock.Now + dice.Next(0, fresh ? 30_000 : 2_000) * 1000L; while (GameClock.Now < wait) { } Press(Any()); }
        other.Answer();
      }
      if (!Gone()) { wrong.Add($"{n}: the other window did not come to the front"); quit.Set(); if (!aimed) player.Join(); talk.Ask("revoke", new() { ["why"] = "done" }); continue; }
      changes++;
      if (!SpinWait.SpinUntil(() => talk.News.Any(x => x.What.GetProperty("event").ValueEquals("released") && x.What.GetProperty("over").GetBoolean()), 2500)) { wrong.Add($"{n}: nobody was told, {(There(target.Window) ? "the target is in front again" : "the other window is in front")}; {talk.Ask("status")}; heard {string.Join(" ", talk.News.Select(x => x.What))}"); talk.Ask("revoke", new() { ["why"] = "done" }); }
      Thread.Sleep(5);
      quit.Set();
      if (!aimed) player.Join();
      if (Press("w") is not "over") wrong.Add($"{n}: pressed after the end");
      Thread.Sleep(15);
      foreach (var (_, place) in passed) { var k = Kind(place); pressed[k] = pressed.TryGetValue(k, out var m) ? m + 1 : 1; }
      var heard = signs.Since(start);
      if (heard.FirstOrDefault(x => x.What == 3 && x.Window != target.Window) is { At: > 0 } front) {
        told.Add(front.Late);
        if (heard.FirstOrDefault(x => x.What == 0x8000 && x.Window == front.Window) is { At: > 0 } c) created.Add((front.At - c.At) / (double)GameClock.Ms);
        if (heard.FirstOrDefault(x => x.What == 0x8002 && x.Window == front.Window) is { At: > 0 } s) shown.Add((front.At - s.At) / (double)GameClock.Ms);
        if (heard.FirstOrDefault(x => x.What == 0x8004 && x.At <= front.At) is { At: > 0 } o) order.Add((front.At - o.At) / (double)GameClock.Ms);
      }
      if (fresh) other.Tell("done");
      talk.Clear();
      if (GameClock.Now - began > 45L * 60_000 * GameClock.Ms) { Console.WriteLine($"        stopped after 45 minutes at {n + 1}"); break; }
    }
    talk.Close();
    Thread.Sleep(300);
    Is(wrong.Count == 0 && changes > 0, $"{changes} changes of the window in front, in {(GameClock.Now - began) / (60_000.0 * GameClock.Ms):0.0} minutes", string.Join("\n        ", wrong));
    Console.WriteLine($"        {withdrawn} more tries, in which Windows had taken the leave back; clicks to get the front: {clicks}");
    foreach (var (k, m) in refused.OrderBy(p => p.Key, StringComparer.Ordinal)) Console.WriteLine($"        asked: {k}: {m}");
    foreach (var k in kinds) {
      var all = pressed.TryGetValue(k, out var p) ? p : 0;
      var here = Got(target, k) - earlier[k];
      Console.WriteLine(alone ? $"        {k}: {here} reached the target, {Got(other, k)} REACHED THE OTHER WINDOW" : $"        {k}: {all} passed the ear, {here} reached the target, {all - here - Got(other, k)} reached neither, {Got(other, k)} REACHED THE OTHER WINDOW");
    }
    Console.WriteLine($"        presses and movements that our own ear held back: {GameEar.Late}");
    if (told.Count > 0) Console.WriteLine("        " + GameSpread("how late a change of the front is heard, by the clock of Windows", told));
    if (created.Count > 0) Console.WriteLine("        " + GameSpread("a new window is told before it is in front", created));
    if (shown.Count > 0) Console.WriteLine("        " + GameSpread("a window that appears is told before it is in front", shown));
    if (order.Count > 0) Console.WriteLine("        " + GameSpread("that windows change their order is told before", order));
    var strange = other.All.Where(x => Ours(x) && x.What != "up").ToArray();
    Is(strange.Length == 0, "the other window got no press of ours", string.Join("; ", strange.Take(20).Select(x => $"{x.What} {GameKeys.Name(x.Place)}")) + $", {strange.Length} in all");
    if (alone) {
      var ups = other.All.Count(x => Ours(x) && x.What == "up");
      Is(ups == 0, "it does not hear a key come up either", ups);
      var last = target.All.Where(Ours).GroupBy(x => x.Place).Where(g => g.Last().What != "up").Select(g => GameKeys.Name(g.Key)).ToArray();
      Is(target.All.Any(Ours) && last.Length == 0, "every key came up again in the target", string.Join(" ", last));
    }
    if (fresh) GameArrivals(signs, target); else GameBefore(target, other, () => { Front(target); Thread.Sleep(60); });
    foreach (var line in log.Distinct()) Console.WriteLine("        log: " + line);
  }

  /// A window that was there already comes to the front, and nothing is pressed: does Windows tell anything at all before it says that the front has changed?
  static void GameBefore(GameSeen target, GameSeen other, Action back) {
    using var signs = new GameSigns(true);
    var (found, times) = (new Dictionary<string, List<double>>(), 0);
    for (var i = 0; i < 60; i++) {
      back();
      target.Tell("allow");
      var start = GameClock.Now;
      other.Tell("front");
      Thread.Sleep(40);
      var heard = signs.Since(start);
      if (heard.FirstOrDefault(x => x.What == 3 && x.Window == other.Window) is not { At: > 0 } front) continue;
      times++;
      foreach (var x in heard.Where(x => x.At < front.At).GroupBy(x => $"0x{x.What:X} of {(x.Window == target.Window ? "the game" : x.Window == other.Window ? "the other window" : x.Window == IntPtr.Zero ? "none" : "something else")}")) {
        if (!found.TryGetValue(x.Key, out var all)) found[x.Key] = all = [];
        all.Add((front.At - x.Min(y => y.At)) / (double)GameClock.Ms);
      }
    }
    Console.WriteLine($"what Windows tells before a window that was there already is in front, in {times} changes: {(found.Count == 0 ? "nothing" : "")}");
    foreach (var (what, all) in found.OrderByDescending(p => p.Value.Count)) Console.WriteLine("        " + GameSpread("event " + what, all));
  }

  /// Programs of Windows itself are started, and nothing is pressed: how long before it is in front does a real program tell that its window is coming?
  static void GameArrivals(GameSigns signs, GameSeen target) {
    Console.WriteLine("real programs that come to the front, without any key");
    foreach (var (name, args) in new[] { ("notepad.exe", ""), ("charmap.exe", ""), ("winver.exe", ""), ("msinfo32.exe", ""), ("mspaint.exe", ""), ("taskmgr.exe", ""), ("explorer.exe", "C:\\Windows"), ("powershell.exe", "-NoProfile -Command \"Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show('A question', 'DENBOX test')\""), ("mshta.exe", "about:blank") })
      for (var again = 0; again < 3; again++) {
        var before = GetForegroundWindow();
        target.Tell("allow");
        var start = GameClock.Now;
        Process? p = null;
        try { p = Process.Start(new ProcessStartInfo(name, args) { UseShellExecute = false }); } catch (System.ComponentModel.Win32Exception) { Console.WriteLine($"        {name}: is not on this PC"); break; }
        SpinWait.SpinUntil(() => signs.Since(start).Any(x => x.What == 3), 8000); Thread.Sleep(700);
        var heard = signs.Since(start);
        foreach (var front in heard.Where(x => x.What == 3).Take(3)) {
          string Ago(uint what, bool last, bool same) { var some = heard.Where(x => x.What == what && x.At <= front.At && (!same || x.Window == front.Window)).ToArray(); return some.Length == 0 ? "never" : FormattableString.Invariant($"{(front.At - (last ? some[some.Length - 1] : some[0]).At) / (double)GameClock.Ms:0.0}"); }
          Console.WriteLine($"        {name}: this window was made {Ago(0x8000, false, true)} ms before and shown {Ago(0x8002, true, true)} ms before; the last sign of any window was {Ago(0x8000, true, false)} (made) and {Ago(0x8002, true, false)} (shown) ms before; heard {front.Late} ms late");
        }
        if (!heard.Any(x => x.What == 3)) Console.WriteLine($"        {name}: did not come to the front");
        try { if (p is { HasExited: false }) p.Kill(); } catch (Exception x) when (x is InvalidOperationException or System.ComponentModel.Win32Exception) { }
        p?.Dispose();
        Thread.Sleep(300);
      }
  }
}
