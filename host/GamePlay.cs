using System.Collections.Concurrent;
using System.ComponentModel;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Denbox;

/// Everything about games that has to do with this PC. The real one is in GameWindow.cs; the tests have a made-up one.
interface IGameWorld : IDisposable {
  IGameSink Sink { get; }
  void Attach(GameHands hands, GameEyes eyes, Action<Said> tell);
  Said Status();
  List<Said> Windows();
  /// Why this window cannot be taken, with a few words about it, or the answer.
  (string Why, string Last, Said Said) Bind(long window, int process, long started);
  void Leave();
  /// Asked right before each act, and with null before a lease: "" or front, gone, locked, covered, outside.
  string Ready(GameAct? act);
  /// Whether the person's own keys can be noticed. From here on they are, until Quiet.
  bool Listens();
  void Quiet();
  HashSet<int> Down();
  bool Touched();
  /// A lease began or ended.
  void Playing();
  void Away(string why);
  string Watch(int fps);
  void Unwatch();
  (Bitmap Image, long Seq, long Ns)? Whole();
}

static class GameMessages {
  /// A text of at most so many characters without half of a pair, which no other program could read.
  public static string Short(string text, int most) {
    var s = text.Length > most ? text.Substring(0, most) : text;
    return Regex.Replace(s, @"[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]", s.Length < text.Length && char.IsHighSurrogate(s[s.Length - 1]) ? "" : "\ufffd");
  }
}

/// The part of the app that watches one approved game window and presses only the keys of a short lease, as DENBOX Game does on the Mac (docs/GAME_INPUT.md). The service asks with gameStep and hears
/// with gameSaid. Letting go never waits behind reading text or anything else that is slow. There is one link at a time, and when it ends, every key goes up.
sealed class GamePlay : IDisposable {
  const int Waiting = 8;   // requests that take their time and have not ended yet

  /// What is made when the service first asks for a game, and then stays until the app ends.
  sealed class Parts(GamePage page, IGameWorld world, GameEyes eyes) {
    public GamePage Page => page;
    public IGameWorld World => world;
    public GameEyes Eyes => eyes;
    public GameHands Hands = null!;
    public GameBackup Backup = null!;
  }

  readonly object gate = new();
  readonly Contract contract;
  readonly Action<long, string> say;
  readonly Func<IntPtr> reader;
  readonly Func<GamePage, IGameWorld> make;
  readonly Action<string> log;
  readonly Func<System.Diagnostics.ProcessStartInfo>? release;
  readonly BlockingCollection<(long Link, Said Said)> box = new();
  readonly BlockingCollection<Action> work = new(), reading = new();
  volatile Parts? parts;
  long link;
  int waiting;
  volatile bool bound, closed;

  /// `say`: gives a line to the service. `reader`: the process that may look at the pictures. `make`: this PC, or a made-up one. `release`: how the second process is started, for the tests.
  public GamePlay(Contract contract, Action<long, string> say, Func<IntPtr> reader, Func<GamePage, IGameWorld> make, Action<string> log, Func<System.Diagnostics.ProcessStartInfo>? release = null) {
    this.contract = contract; this.say = say; this.reader = reader; this.make = make; this.log = log; this.release = release;
    new Thread(Voice) { IsBackground = true, Name = "game voice", Priority = ThreadPriority.AboveNormal }.Start();
    // Reading text has a line of its own: Windows gets its recognition ready the first time, and that can take seconds.
    foreach (var (jobs, name) in new[] { (work, "game work"), (reading, "game reading") })
      new Thread(() => { foreach (var job in jobs.GetConsumingEnumerable()) job(); }) { IsBackground = true, Name = name }.Start();
  }

  /// For the tests: the second process.
  internal int Second => parts?.Backup.Id ?? 0;

  Parts Made() {
    if (parts != null) return parts;
    var bytes = new byte[4];
    using (var any = System.Security.Cryptography.RandomNumberGenerator.Create()) any.GetBytes(bytes);
    // The mark of our own events: another number in each run. It has 31 bits, because Windows hands on no more than 32 of an event of the mouse, though the field is wider, and all of an event of the keyboard.
    var page = new GamePage((BitConverter.ToInt32(bytes, 0) & 0x3FFFFFFFL) | 1L << 30);
    var world = make(page);
    GameHands hands = null!;
    var eyes = new GameEyes(Tell, (seq, ns) => hands.Saw(seq, ns));
    var made = new Parts(page, world, eyes);
    hands = made.Hands = new(world.Sink, page, Tell);
    made.Backup = new(page, () => hands.End("backup"), release);
    world.Attach(hands, eyes, Tell);
    hands.Rouse = made.Backup.Rouse;
    hands.Changed = _ => world.Playing();
    return parts = made;
  }

  /// Puts a line into the box. Quick, because it is also called while keys go up.
  void Tell(Said said) => Put(Interlocked.Read(ref link), said);
  void Put(long to, Said said) { if (to > 0) try { box.Add((to, said)); } catch (InvalidOperationException) { } }

  void Voice() {
    foreach (var (to, said) in box.GetConsumingEnumerable()) {
      try {
        var line = Contract.Text(said);
        try { contract.GameSaid(line); }
        catch (Fault e) {
          log($"game: a line of ours does not fit, {e.Code}: {(said.TryGetValue("event", out var name) ? name : "answer")}");
          if (!said.TryGetValue("id", out var id)) continue;
          line = Contract.Text(new Said { ["id"] = id, ["refused"] = "form" });
        }
        say(to, line);
      }
      catch (Exception e) when (e is Fault or InvalidOperationException) { log("game: a line was not sent"); }   // the service is closing or stuck. It takes silence for the end of the link
    }
  }

  // ---- what the service asks. Called on the thread that reads its lines, so that nothing in a chat or in the window can hold up a key that goes up

  public void Take(string name, long number, string line) {
    lock (gate) {
      if (closed) return;
      switch (name) {
        case "gameOpen":
          End();
          try { Made(); } catch (Exception e) when (e is Win32Exception or InvalidOperationException) { log("game: could not begin, " + e.GetType().Name); return; }
          Interlocked.Exchange(ref link, number);
          return;
        case "gameClose": if (number == Interlocked.Read(ref link)) End(); return;
        case "gameStep": if (number == Interlocked.Read(ref link) && parts is { } p) Ask(p, number, line); return;
      }
    }
  }

  /// The service ended, or was started again.
  public void Drop() { lock (gate) End(); }

  /// The keys go up first, whatever else takes its time.
  void End() {
    var was = Interlocked.Read(ref link);
    if (parts is not { } p || was == 0) return;
    p.Hands.End("revoke");
    p.Hands.Unmind();
    Interlocked.Exchange(ref link, 0);
    bound = false;
    // The window and its pictures are given back in the line of the work, because a picture that is just being taken is waited for.
    // What a new link asks for stands behind it in the same line.
    Later(work, () => { p.World.Leave(); p.Eyes.Close(); p.Hands.Forget(); p.World.Playing(); });
  }

  static void Later(BlockingCollection<Action> jobs, Action job) { try { jobs.Add(job); } catch (InvalidOperationException) { } }

  void Ask(Parts p, long to, string line) {
    var (id, op, q) = contract.GameAsk(line);
    p.Hands.HeardHost();
    void Reply(Said said) { said["id"] = id; Put(to, said); }
    void No(string why) => Reply(new() { ["refused"] = why });
    if (op == "") { No("form"); return; }
    switch (op) {   // what must never wait
      case "beat": Reply(new() { ["now_ns"] = GameClock.Now }); return;
      case "act": var a = Act(q); Reply(p.Hands.Act(a, () => bound ? p.World.Ready(a) : "gone")); return;
      case "neutral": Reply(p.Hands.Neutral()); return;
      case "revoke": Reply(p.Hands.End("revoke")); return;
      case "lease": Reply(Lease(p, q)); return;
    }
    if (Interlocked.Increment(ref waiting) > Waiting) { Interlocked.Decrement(ref waiting); No("busy"); return; }
    Later(op == "ocr" ? reading : work, () => {
      try { if (Interlocked.Read(ref link) == to) Slow(p, to, op, q, Reply, No); }
      catch (Exception e) { log($"game: {op} failed, {e.GetType().Name}"); No(op is "look" or "ocr" ? "unread" : op == "watch" ? "capture" : "form"); }
      finally { Interlocked.Decrement(ref waiting); }
    });
  }

  static string Text(JsonElement q, string k) => q.TryGetProperty(k, out var v) ? v.GetString()! : "";
  static long Whole(JsonElement q, string k) => q.TryGetProperty(k, out var v) ? v.GetInt64() : 0;
  static double Real(JsonElement q, string k) => q.TryGetProperty(k, out var v) ? v.GetDouble() : 0;
  static string[] Words(JsonElement q, string k) => q.TryGetProperty(k, out var v) ? [.. v.EnumerateArray().Select(x => x.GetString()!)] : [];

  static GameAct Act(JsonElement q) => new() {
    Lease = Text(q, "lease"), Revision = (int)Whole(q, "revision"), Seq = Whole(q, "seq"), Basis = Whole(q, "basis"), BasisNs = Whole(q, "basis_ns"), Kind = Text(q, "kind"), Key = Text(q, "key"),
    Ms = (int)Whole(q, "ms"), Dx = (int)Whole(q, "dx"), Dy = (int)Whole(q, "dy"), X = Real(q, "x"), Y = Real(q, "y")
  };

  /// Whether keys may go into the stream that all programs share. They do not: when another window comes to the front, a press now and then still gets there, and none may (docs/GAME_INPUT.md). Only the
  /// checks switch it on, to count again.
  internal static bool Shared;

  /// `way`: app gives the keys to the approved window alone, as messages, and nothing of the mouse. session is the stream that all programs share.
  Said Lease(Parts p, JsonElement q) {
    static Said No(string why) => new() { ["refused"] = why };
    static HashSet<int> Places(JsonElement q, params string[] of) => [.. of.SelectMany(k => Words(q, k)).Select(n => GameKeys.Codes[n])];
    if (!bound) return No("unbound");
    var alone = Text(q, "way") != "session";
    if (!alone && !Shared) return new() { ["refused"] = "barred", ["last"] = "keys for all programs are switched off" };
    if (p.Hands.Live) return No("second");
    if (!p.Backup.Ready()) return No("backup");
    if (p.World.Ready(null) is { Length: > 0 } bar) return No(bar);
    if (p.World.Touched()) return No("person");
    if (!p.World.Listens()) { p.Hands.End("deaf"); p.World.Quiet(); return No("deaf"); }
    var r = p.Hands.Begin(new() {
      Id = Text(q, "lease"), Task = Text(q, "task"), Revision = (int)Whole(q, "revision"), Keys = Places(q, "keys", "buttons"), Long = Places(q, "long"), Axes = [.. Words(q, "axes")], Theirs = Places(q, "theirs"),
      TheirMouse = Whole(q, "their_mouse") == 1, Alone = alone, Until = Whole(q, "until_ns"), Hold = Whole(q, "hold_ms") * GameClock.Ms, Rate = (int)Whole(q, "rate"), Step = (int)Whole(q, "step")
    }, p.World.Down());
    if (!p.Hands.Minds) p.World.Quiet();
    return r;
  }

  void Slow(Parts p, long to, string op, JsonElement q, Action<Said> reply, Action<string> no) {
    switch (op) {
      case "status": {
        var v = p.World.Status();
        var (lease, held) = p.Hands.State;
        v["lease"] = lease; v["held"] = held; v["now_ns"] = GameClock.Now; v["bound"] = bound;
        reply(v);
        return;
      }
      case "ask": reply(new() { ["ok"] = true }); return;   // Windows has no question for this
      case "windows": reply(new() { ["windows"] = p.World.Windows() }); return;
      case "barred": {
        var (_, wrong) = Text(q, "path") is { Length: > 0 } path && File.Exists(path) ? GameWho.Judge(path, false) : ("", "");
        reply(new() {
          ["barred"] = wrong == "barred" || DesktopTarget.Barred(Path.GetFileNameWithoutExtension(Text(q, "bundle")), Text(q, "name")) != null, ["launcher"] = wrong == "launcher" || GameWho.Launchers.IsMatch(Text(q, "bundle")) || GameWho.Launchers.IsMatch(Text(q, "name")),
          ["guarded"] = Text(q, "path") is { Length: > 0 } at && GameWho.Guarded(at), ["other"] = wrong == "ordinary" || GameWho.Other(Path.GetFileNameWithoutExtension(Text(q, "bundle")), Text(q, "name")),
          ["game"] = wrong == "" && GameWho.Game(Text(q, "path"))
        });
        return;
      }
      case "bind": {
        if (p.Hands.Live) { no("second"); return; }
        bound = false;
        p.World.Leave(); p.Eyes.Close(); p.Hands.Forget(); p.Hands.Unmind(); p.World.Playing();
        var (why, last, v) = p.World.Bind(Whole(q, "window"), (int)Whole(q, "pid"), Whole(q, "started"));
        if (why != "") { var refused = new Said { ["refused"] = why }; if (last != "") refused["last"] = last; reply(refused); return; }
        lock (gate) {   // the link can have ended meanwhile, and what it asked for is then given back again
          if (Interlocked.Read(ref link) != to) { p.World.Leave(); return; }
          bound = true;
        }
        p.Backup.Start();   // now, so that a lease need not wait for it
        reply(v);
        return;
      }
      case "watch": {
        if (!bound) { no("unbound"); return; }
        int w = (int)Whole(q, "w"), h = (int)Whole(q, "h");
        p.World.Unwatch(); p.Hands.Forget();
        long handle;
        try { handle = p.Eyes.Open(w, h, reader()); } catch (Exception e) when (e is Win32Exception or InvalidOperationException) { no("memory"); return; }
        var why = p.World.Watch((int)Whole(q, "fps"));
        if (why != "") { p.Eyes.Close(); no(why); return; }
        reply(new() { ["ring"] = "handle:" + handle.ToString(System.Globalization.CultureInfo.InvariantCulture), ["slots"] = GameEyes.Slots, ["slot"] = p.Eyes.Stride, ["w"] = w, ["h"] = h });
        return;
      }
      case "unwatch": p.World.Unwatch(); p.Eyes.Close(); reply(new() { ["ok"] = true }); return;
      case "look": {
        if (p.World.Whole() is not { } last) { no("blind"); return; }
        using var image = last.Image;
        if (GameEyes.Part(image.Size, Real(q, "x"), Real(q, "y"), Real(q, "w"), Real(q, "h")) is not { } part || GameEyes.Png(image, part, (int)Whole(q, "most")) is not { } png) { no("form"); return; }
        reply(new() { ["png"] = Convert.ToBase64String(png.Raw), ["w"] = png.W, ["h"] = png.H, ["seq"] = last.Seq, ["captured_ns"] = last.Ns });
        return;
      }
      case "ocr": {
        if (p.World.Whole() is not { } last) { no("blind"); return; }
        using var image = last.Image;
        double[][] regions = [.. q.GetProperty("regions").EnumerateArray().Select(r => r.EnumerateArray().Select(n => n.GetDouble()).ToArray())];
        if (GameReader.Read(image, regions, Words(q, "langs")) is not { } lines) { no("unread"); return; }
        reply(new() { ["lines"] = lines, ["seq"] = last.Seq, ["captured_ns"] = last.Ns });
        return;
      }
      default: no("form"); return;   // known: on the Mac it says whose helper this is. Here the service is a child of this program and nobody else can ask
    }
  }

  // ---- what Windows says to the window of DENBOX
  public void Away(string why) => parts?.World.Away(why);
  public void Stop() { if (parts is { } p && p.Hands.Live) p.Hands.Stop(); }

  public void Dispose() {
    Parts? p;
    lock (gate) {
      if (closed) return;
      closed = true;
      p = parts;
      Interlocked.Exchange(ref link, 0);
    }
    var clean = p == null || p.Hands.Close();
    box.CompleteAdding(); work.CompleteAdding(); reading.CompleteAdding();
    if (p == null) return;
    p.World.Dispose();
    p.Eyes.Close();
    if (clean) p.Backup.Dispose();   // otherwise it is left to it: it sees that this program is gone, and lets go
  }
}
