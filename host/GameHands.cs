using System.Diagnostics;
using System.Text.RegularExpressions;

namespace Denbox;

/// Where keys and movements go. False: the event could not be made; nothing was sent. The real one is in GameWindow.cs, and the tests have a list in its place, so nothing here touches this PC.
interface IGameSink {
  /// The window that alone gets the keys, as messages to it, and the thread that it belongs to. Zero: they go into the stream that all programs share.
  (IntPtr Window, uint Thread) Only { get; set; }
  /// The part of the approved window that has the keyboard, or zero when there is none.
  (IntPtr Window, uint Thread) Part();
  bool Press(int place, bool down);
  bool Move(int dx, int dy);
  bool Point(double x, double y);
  bool Wheel(int dx, int dy);
}

/// The right to press these keys for a while.
sealed class GameLease {
  public string Id = "", Task = "";
  public int Revision, Rate, Step;
  public HashSet<int> Keys = [], Long = [], Theirs = [];
  public HashSet<string> Axes = [];
  public bool TheirMouse, Alone;
  public long Until, Hold, Since, Seq;
}

/// One act, as the service asks for it. Basis is the picture it rests on.
sealed class GameAct {
  public string Lease = "", Kind = "", Key = "";
  public int Revision, Ms, Dx, Dy;
  public long Seq, Basis, BasisNs;
  public double X, Y;
}

/// What the person did, or another program: an event without our mark. Kind: down, up, move or wheel.
readonly struct GameHeard(string kind, int place = -1, int counts = 0) {
  public string Kind => kind;
  public int Place => place;
  public int Counts => counts;
}

/// What may be pressed, for how long, and how it is let go. The same rules as in game/hands.swift of the Mac app.
sealed class GameHands : IDisposable {
  public const long Silent = 500 * GameClock.Ms, Idle = 2000 * GameClock.Ms, Stale = 400 * GameClock.Ms, Hung = 1000 * GameClock.Ms, Longest = 900_000 * GameClock.Ms;
  const int LongPress = 1500, Nudge = 4;

  sealed class Held(long until, bool pulse, long since, int tries = 0) {
    public long Until = until;
    public bool Pulse => pulse;
    public long Since => since;
    public int Tries => tries;
  }

  readonly object gate = new();
  readonly AutoResetEvent bell = new(false);
  readonly IGameSink sink;
  readonly GamePage page;
  readonly Action<Said> tell;
  readonly Thread guardian;
  GameLease? lease;
  /// The last lease that DENBOX gave back itself. Until the window is given up the person is noticed as during it: a key of theirs between two leases of one yes is a takeover too.
  GameLease? watched;
  readonly Dictionary<int, Held> held = [];
  readonly List<int> order = [];
  readonly List<long> sent = [];
  readonly List<(long Seq, long Ns)> frames = [];
  readonly List<(long At, int Counts)> drift = [];
  readonly Dictionary<string, int> again = [];   // task: the revision after which a new yes is needed
  readonly List<string> used = [], tasks = [];
  HashSet<int> theirs = [];
  string last = "none";
  string? caret;
  long word, theirTime;
  int shiftRun;
  bool closed;

  /// Called with the lock held, just before the first key goes down: the second process looks from then on.
  public Action Rouse = () => { };
  /// Called without the lock when a lease began (true), or it or the time after it ended.
  public Action<bool> Changed = _ => { };

  /// `tell` is called with the lock held, so it may only put the event into a box.
  public GameHands(IGameSink sink, GamePage page, Action<Said> tell) {
    this.sink = sink; this.page = page; this.tell = tell;
    guardian = new Thread(Guard) { IsBackground = true, Name = "game watchdog", Priority = ThreadPriority.Highest };
    guardian.Start();
  }

  public bool Live { get { lock (gate) return lease != null; } }
  /// Whether a lease runs, or one of the same yes can follow.
  public bool Minds { get { lock (gate) return lease != null || watched != null; } }
  /// The window is given up, and with it whoever is noticed for it.
  public void Unmind() { lock (gate) if (lease == null) watched = null; }
  public (string Lease, string[] Held) State { get { lock (gate) return (lease?.Id ?? "", [.. order.Select(GameKeys.Name)]); } }
  public void HeardHost() { lock (gate) word = GameClock.Now; }
  public void Saw(long seq, long ns) { lock (gate) { frames.Add((seq, ns)); if (frames.Count > 64) frames.RemoveAt(0); } }
  public void Forget() { lock (gate) frames.Clear(); }

  static Said No(string why) => new() { ["refused"] = why };

  // ---- the lease

  /// `down`: what the person holds at this moment. It is theirs from the start.
  public Said Begin(GameLease l, HashSet<int> down) {
    lock (gate) {
      var now = word = GameClock.Now;
      if (closed) return No("over");
      if (lease != null) return No("second");
      if (held.Count > 0) return No("stuck");
      if (used.Contains(l.Id) || again.TryGetValue(l.Task, out var after) && l.Revision <= after) return No("again");
      if (l.Until <= now || l.Until > now + Longest) return No("time");
      if (!l.Long.IsSubsetOf(l.Keys) || l.Keys.Overlaps(l.Theirs) || l.TheirMouse && (l.Axes.Count > 0 || l.Keys.Any(k => k >= GameKeys.Mouse))) return No("shared");
      if (l.Alone && (l.Axes.Count > 0 || l.Keys.Any(k => k >= GameKeys.Mouse))) return new() { ["refused"] = "shared", ["last"] = "the mouse is switched off" };   // it cannot go to one window alone
      if (theirTime != 0 && now < theirTime + 250 * GameClock.Ms) return No("person");
      var only = l.Alone ? sink.Part() : default;
      if (l.Alone && only.Window == IntPtr.Zero) return No("front");
      page.Only = sink.Only = only;   // nothing is down now, so every key comes up where it went down
      l.Since = now;
      (lease, watched, last, caret, shiftRun) = (l, null, "", null, 0);
      used.Add(l.Id);
      if (used.Count > 256) used.RemoveAt(0);
      sent.Clear(); drift.Clear();
      theirs = [.. down];
      for (var p = 0; p < GameKeys.Places; p++) page.SetTheirs(p, down.Contains(p));
      page.Beat = now;
      page.Dead = false;
    }
    bell.Set();
    Changed(true);
    return new() { ["ok"] = true, ["since_ns"] = l.Since, ["held"] = Told(down) };
  }

  static string[] Told(IEnumerable<int> places) => [.. places.Select(GameKeys.Name).Distinct().OrderBy(n => n, StringComparer.Ordinal)];

  /// Ends the lease. Everything is let go in the same breath, before anybody is told.
  public Said End(string why, Said? then = null) {
    bool was;
    Said said;
    lock (gate) (was, said) = Finish(why, then);
    if (was) Changed(false);
    return said;
  }

  (bool Was, Said Said) Finish(string why, Said? then = null) {
    var (asked, was, own) = (GameClock.Now, lease, why is "revoke" or "closed");
    var of = was ?? (own ? null : watched);
    lease = null;
    var r = LetGo([.. order]);
    r["why"] = why; r["asked_ns"] = asked; r["over"] = true; r["lease"] = of?.Id ?? "";
    if (why != "revoke") watched = null; else if (was != null) watched = was;
    if (of != null) {
      last = why;
      // DENBOX gave it back itself: it can take another one of the same yes. After every other end a new yes of the person is needed, which DENBOX shows by a higher revision.
      if (!own) {
        if (!again.ContainsKey(of.Task)) tasks.Add(of.Task);
        again[of.Task] = again.TryGetValue(of.Task, out var before) ? Math.Max(before, of.Revision) : of.Revision;
        if (tasks.Count > 1024) { again.Remove(tasks[0]); tasks.RemoveAt(0); }
      }
    }
    if (then != null) tell(then);   // first: it says best why it ended
    if (of != null || ((string[])r["keys"]).Length > 0) tell(Event("released", r));
    return (of != null, r);
  }

  static Said Event(string name, Said said) => new(said) { ["event"] = name };

  public Said Neutral() {
    lock (gate) {
      var asked = word = GameClock.Now;
      var r = LetGo([.. order]);
      r["asked_ns"] = asked;
      return r;
    }
  }

  // ---- letting go. Can be called as often as one likes: what is up already is not sent again

  Said LetGo(int[] which) {
    List<string> gone = [], left = [], stuck = [];
    foreach (var p in Enumerable.Reverse(which)) {
      if (!held.TryGetValue(p, out var h)) continue;
      if (theirs.Contains(p)) left.Add(GameKeys.Name(p));   // the person presses the same key now. It stays down for them, and their own finger ends it
      else if (page.IsDown(p) && !sink.Press(p, false)) {
        stuck.Add(GameKeys.Name(p));
        held[p] = new(GameClock.Now + Math.Min(100, 5 * (h.Tries + 1)) * GameClock.Ms, true, h.Since, h.Tries + 1);
        bell.Set();
        continue;
      }
      else gone.Add(GameKeys.Name(p));
      page.SetDown(p, false);
      held.Remove(p);
      order.Remove(p);
    }
    return new() { ["keys"] = gone.ToArray(), ["left"] = left.ToArray(), ["stuck"] = stuck.ToArray(), ["done_ns"] = GameClock.Now };
  }

  /// First written down, then sent: whoever cleans up later may find one key too many, never one too few.
  bool Press(int p, long until, bool pulse) {
    var first = held.Count == 0;
    if (first) page.Beat = GameClock.Now;
    page.SetDown(p, true);
    if (first) Rouse();
    held[p] = new(until, pulse, GameClock.Now);
    order.Add(p);
    var went = sink.Press(p, true);
    // The second process may have cleaned up while this one stood still between the two lines above.
    if (page.Dead) page.SetDown(p, true);
    if (!went || page.Dead) { LetGo([p]); return false; }
    bell.Set();
    return true;
  }

  // ---- one act

  /// `ready` is asked before the lock is taken: whether the approved window is in front at this moment.
  public Said Act(GameAct a, Func<string> ready) {
    var bar = a.Kind == "up" ? "" : ready();
    var over = false;
    Said said;
    lock (gate) said = Do(a, bar, ref over);
    if (over) Changed(false);
    return said;
  }

  Said Do(GameAct a, string bar, ref bool over) {
    var now = word = GameClock.Now;
    if (lease is not { } l) return new() { ["refused"] = "over", ["last"] = last };
    if (a.Lease != l.Id) return No("over");
    if (a.Revision != l.Revision) return No("revision");
    var place = GameKeys.Codes.TryGetValue(a.Key, out var code) ? code : -1;
    var named = l.Keys.Contains(place);
    if (a.Kind == "up") {
      if (!named) return No("key");
      l.Seq = Math.Max(l.Seq, a.Seq);
      var r = LetGo([place]);
      Note(r);
      return ((string[])r["stuck"]).Length == 0 ? new() { ["sent_ns"] = r["done_ns"] } : No("unsent");
    }
    if (a.Seq <= l.Seq) return No("order");
    l.Seq = a.Seq;   // a number is good once, also when the act is refused below
    if (now >= l.Until) { over = Finish("time").Was; return No("over"); }
    if (page.Dead) { over = Finish("backup").Was; return No("over"); }
    if (bar != "") {
      if (bar is "front" or "gone" or "locked") over = Finish(bar).Was;
      return No(bar);
    }
    if (!frames.Contains((a.Basis, a.BasisNs)) || a.BasisNs > now || now - a.BasisNs > Stale || a.BasisNs < l.Since) return No("stale");
    if (caret != null) return No(caret);
    switch (a.Kind) {
      case "keep": {
        if (!named) return No("key");
        if (!held.TryGetValue(place, out var h) || h.Pulse) return No("loose");
        if (place == GameKeys.RightShift && now - h.Since > 6000 * GameClock.Ms) return No("long");   // after eight seconds Windows asks whether to filter the keys
        h.Until = Math.Min(now + l.Hold, l.Until);
        return new() { ["sent_ns"] = now, ["until_ns"] = h.Until };
      }
      case "down" or "pulse" or "button": {
        if (!named || a.Kind == "button" && place < GameKeys.Mouse) return No("key");
        if (held.ContainsKey(place)) return No("held");
        if (theirs.Contains(place)) return No("theirs");
        var hold = a.Kind == "down";
        var ns = a.Ms == 0 ? hold ? l.Hold : Math.Min(l.Hold, 60 * GameClock.Ms) : a.Ms * GameClock.Ms;
        if (ns > (!hold && l.Long.Contains(place) ? LongPress * GameClock.Ms : l.Hold)) return No("long");
        if (GameKeys.IsOrder([.. order, .. theirs.Where(GameKeys.Modifier), place])) return No("chord");
        var shift = GameKeys.Shifts.Contains(place);
        if (shift && shiftRun >= 4) return No("chord");   // Shift five times and nothing else between is the question of Windows about sticky keys
        if (!Room(now, hold ? 1 : 2, l.Rate)) return No("rate");
        if (!Press(place, Math.Min(now + ns, l.Until), !hold)) return No("unsent");
        if (place < GameKeys.Mouse) shiftRun = shift ? shiftRun + 1 : 0;
        break;
      }
      case "move":
        if (a.Dx != 0 && !l.Axes.Contains("mouse_x") || a.Dy != 0 && !l.Axes.Contains("mouse_y")) return No("key");
        if (Math.Abs(a.Dx) > l.Step || Math.Abs(a.Dy) > l.Step) return No("step");
        if (!Room(now, 1, l.Rate)) return No("rate");
        if (!sink.Move(a.Dx, a.Dy)) return No("unsent");
        break;
      case "wheel":
        if (!l.Axes.Contains("wheel")) return No("key");
        if (Math.Abs(a.Dx) > Math.Min(l.Step, 10) || Math.Abs(a.Dy) > Math.Min(l.Step, 10)) return No("step");
        if (!Room(now, 1, l.Rate)) return No("rate");
        if (!sink.Wheel(a.Dx, a.Dy)) return No("unsent");
        break;
      case "point":
        if (!l.Axes.Contains("pointer")) return No("key");
        if (!Room(now, 1, l.Rate)) return No("rate");
        if (!sink.Point(a.X, a.Y)) return No("unsent");
        break;
      default: return No("form");
    }
    return new() { ["sent_ns"] = GameClock.Now };
  }

  bool Room(long now, int n, int rate) {
    sent.RemoveAll(t => now - t >= 1000 * GameClock.Ms);
    if (sent.Count + n > rate) return false;
    for (var i = 0; i < n; i++) sent.Add(now);
    return true;
  }
  void Note(Said r) { if (((string[])r["keys"]).Length > 0) sent.Add(GameClock.Now); }

  // ---- the person

  /// What the ear reports, for every event that does not carry our mark.
  public void Heard(GameHeard h) {
    bool was;
    lock (gate) was = Took(h);
    if (was) Changed(false);
  }

  bool Took(GameHeard h) {
    var now = GameClock.Now;
    var kind = h.Kind;
    if (kind == "down" && !theirs.Add(h.Place)) kind = "repeat";   // Windows sends a key that is held again and again
    if (kind == "up") theirs.Remove(h.Place);
    if (h.Place is >= 0 and < GameKeys.Places) page.SetTheirs(h.Place, theirs.Contains(h.Place));
    if (kind is not ("up" or "repeat")) theirTime = now;
    if (kind == "down" && h.Place == GameKeys.F10 && theirs.Overlaps(GameKeys.Ctrls) && theirs.Overlaps(GameKeys.Alts)) return Finish("stop", new() { ["event"] = "stop", ["at"] = now }).Was;
    if ((lease ?? watched) is not { } l) return false;
    var mouse = h.Place >= GameKeys.Mouse;
    string by, what;
    switch (kind) {
      case "down":
        if (l.Theirs.Contains(h.Place) || mouse && l.TheirMouse) return false;
        // Which other key it was is nobody's business: it could be a letter of a password.
        (by, what) = (mouse ? "mouse" : "key", mouse || l.Keys.Contains(h.Place) ? GameKeys.Name(h.Place) : "another key");
        break;
      case "move":
        if (l.TheirMouse) return false;
        // A bumped table is no hand on the mouse: four counts within a fifth of a second are.
        drift.RemoveAll(d => now - d.At > 200 * GameClock.Ms);
        drift.Add((now, h.Counts));
        if (drift.Sum(d => d.Counts) < Nudge) return false;
        (by, what) = ("mouse", "move");
        break;
      case "wheel":
        if (l.TheirMouse) return false;
        (by, what) = ("mouse", "wheel");
        break;
      default: return false;   // a key that comes up, or repeats because it was held from before
    }
    return Finish("taken", new() { ["event"] = "taken", ["by"] = by, ["name"] = what, ["at"] = now }).Was;
  }

  public void Stop() => End("stop", new() { ["event"] = "stop", ["at"] = GameClock.Now });

  /// A text field has the caret (caret, secret), or it cannot be told (unsure). What is down is let go, and nothing is typed until it is gone.
  public void Caret(string? why) {
    lock (gate) {
      if (caret == why) return;
      caret = why;
      if (why == null || lease == null || order.Count == 0) return;
      var asked = GameClock.Now;
      var r = LetGo([.. order]);
      r["why"] = why; r["asked_ns"] = asked; r["over"] = false; r["lease"] = lease.Id;
      tell(Event("released", r));
    }
  }

  // ---- the watchdog: a thread of its own, and nothing of DENBOX, of the model or of the window can hold it up

  void Guard() {
    while (true) {
      var ended = false;
      long next;
      lock (gate) {
        if (closed && held.Count == 0) return;
        var now = GameClock.Now;
        next = lease?.Until ?? long.MaxValue;
        if (lease != null && page.Dead) ended = Finish("backup").Was;
        else if (lease != null && now >= lease.Until) ended = Finish("time").Was;
        else if (lease != null && now - word >= (held.Count > 0 ? Silent : Idle)) ended = Finish("silent").Was;
        int[] due = [.. order.Where(p => held[p].Until <= now)];
        if (due.Length > 0) {
          var asked = due.Min(p => held[p].Until);
          var kind = due.Any(p => held[p].Tries > 0) ? "retry" : due.Any(p => !held[p].Pulse) ? "hold" : "pulse";
          var r = LetGo(due);
          if (kind == "hold") Note(r);   // both ends of a pulse were counted when it began
          r["why"] = kind; r["asked_ns"] = asked; r["over"] = false; r["lease"] = lease?.Id ?? "";
          if (((string[])r["keys"]).Length > 0 || ((string[])r["left"]).Length > 0) tell(Event("released", r));
        }
        if (held.Count > 0) {
          page.Beat = now;
          next = Math.Min(next, Math.Min(now + 50 * GameClock.Ms, held.Values.Min(h => h.Until)));
          if (lease != null) next = Math.Min(next, word + Silent);
        }
        else if (lease != null) next = Math.Min(next, word + Idle);
      }
      if (ended) Changed(false);
      if (next == long.MaxValue) { bell.WaitOne(); continue; }
      var left = next - GameClock.Now;
      if (left > 0) bell.WaitOne((int)Math.Min(60_000, (left + GameClock.Ms - 1) / GameClock.Ms));
    }
  }

  /// Lets go of everything and ends the watchdog. False: a key could not be let go in time, and the second process is left to it.
  public bool Close() {
    bool was;
    lock (gate) { was = Finish("closed").Was; closed = true; }
    bell.Set();
    if (was) Changed(false);
    return guardian.Join(1000);
  }
  public void Dispose() => Close();
}

/// The host's side of the second process: the same program, started before the first key goes down. It is a child of the host and not of the service, because all that the service starts ends
/// together with the host (Job.cs), and this one has to outlive it.
sealed class GameBackup(GamePage page, Action gone, Func<ProcessStartInfo>? how = null) : IDisposable {
  readonly object gate = new();
  readonly AutoResetEvent bell = new(false);
  readonly ManualResetEventSlim there = new(false);
  Process? child;

  public int Id { get { lock (gate) return child?.Id ?? 0; } }

  /// Starts it if it is not there. Does not wait for it.
  public void Start() {
    lock (gate) {
      if (child != null) return;
      there.Reset();
      Net48.NoMark();
      var start = how?.Invoke() ?? Net48.Start(Application.ExecutablePath, "--game-release");
      start.CreateNoWindow = start.RedirectStandardInput = start.RedirectStandardOutput = true;
      var p = new Process { StartInfo = start, EnableRaisingEvents = true };
      p.Exited += (_, _) => { lock (gate) { if (child != p) return; child = null; there.Reset(); } p.Dispose(); gone(); };
      try { p.Start(); }
      catch (Exception e) when (e is System.ComponentModel.Win32Exception or FileNotFoundException) { p.Dispose(); return; }
      child = p;
      try {
        // Three handles and nothing else: the page, this process so that its end is noticed, and the bell.
        const uint wait = 0x100000, ring = 2;   // SYNCHRONIZE, EVENT_MODIFY_STATE
        var line = System.Text.Encoding.ASCII.GetBytes($"{page.Give(p.Handle)} {SharedMemory.Give(SharedMemory.GetCurrentProcess(), p.Handle, wait)} {SharedMemory.Give(bell.SafeWaitHandle.DangerousGetHandle(), p.Handle, wait | ring)}\n");
        p.StandardInput.BaseStream.Write(line, 0, line.Length);
        p.StandardInput.BaseStream.Flush();
      }
      catch (Exception e) when (e is System.ComponentModel.Win32Exception or IOException or InvalidOperationException) { try { p.Kill(); } catch (Exception x) when (x is System.ComponentModel.Win32Exception or InvalidOperationException) { } return; }
      _ = Task.Run(() => {
        try { if (p.StandardOutput.ReadLine() == "ready") lock (gate) if (child == p) there.Set(); }
        catch (Exception e) when (e is IOException or InvalidOperationException) { }
      });
    }
  }

  /// Whether it is there and looks at the page. Waits a moment for one that was just started.
  public bool Ready() { Start(); return there.Wait(2000); }
  public void Rouse() => bell.Set();

  public void Dispose() {
    Process? p;
    lock (gate) { p = child; child = null; there.Reset(); }
    if (p == null) return;
    try { p.Kill(); } catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException) { }
    p.Dispose();
  }
}

/// The second process itself: DENBOX AI.exe --game-release. It lets go of the keys if the host dies or stands still. It has no window, reads one line and then only looks at the page.
static class GameRelease {
  public static int Run(Func<GamePage, IGameSink>? made = null) {
    GamePage page;
    WaitHandle host, bell;
    try {
      using var input = Console.OpenStandardInput();
      var line = new Lines(input, 200).Next();
      if (line == null || Regex.Match(System.Text.Encoding.ASCII.GetString(line), @"\A(\d{1,18}) (\d{1,18}) (\d{1,18})\r?\z") is not { Success: true } m) return 2;
      IntPtr Handle(int n) => new(long.Parse(m.Groups[n].Value, System.Globalization.CultureInfo.InvariantCulture));
      page = new(Handle(1));
      (host, bell) = (On(Handle(2)), On(Handle(3)));
      using var output = Console.OpenStandardOutput();
      output.Write(System.Text.Encoding.ASCII.GetBytes("ready\n"), 0, 6);
      output.Flush();
    }
    catch (Exception e) when (e is IOException or System.ComponentModel.Win32Exception or InvalidOperationException or Fault) { return 3; }
    try { using var me = Process.GetCurrentProcess(); me.PriorityClass = ProcessPriorityClass.High; } catch (System.ComponentModel.Win32Exception) { }
    Watch(page, host, bell, made?.Invoke(page) ?? new GameSink(page.Mark));
    return 0;
  }

  static WaitHandle On(IntPtr handle) => new ManualResetEvent(false) { SafeWaitHandle = new(handle, true) };

  static void Watch(GamePage page, WaitHandle host, WaitHandle bell, IGameSink sink) {
    while (true) {
      var said = WaitHandle.WaitAny([host, bell], page.Down().Length > 0 ? 100 : Timeout.Infinite);
      if (said == 0) { Clean(page, sink); return; }
      if (said == 1) continue;
      // The host lives but its watchdog does not move. From here on its lease is dead.
      if (page.Down().Length > 0 && GameClock.Now - page.Beat > GameHands.Hung) { page.Dead = true; Clean(page, sink); }
    }
  }

  /// Modifiers last, as fingers do. A key that the person holds stays theirs.
  internal static void Clean(GamePage page, IGameSink sink) {
    sink.Only = page.Only;
    for (var n = 0; n < 50; n++) {
      var all = page.Down();
      if (all.Length == 0) return;
      if (n > 0) Thread.Sleep(10);
      foreach (var p in all.OrderBy(p => GameKeys.Modifier(p) ? 1 : 0)) if (page.IsTheirs(p) || sink.Press(p, false)) page.SetDown(p, false);
    }
  }
}
