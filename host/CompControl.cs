using System.Collections.Concurrent;
using System.Text.Json;

namespace Denbox;

/// A thread for UI Automation. When the program behind it hangs, it is left alone and another one is made.
sealed class Worker {
  readonly BlockingCollection<Action> todo = new();

  public Worker() {
    var thread = new Thread(() => { foreach (var what in todo.GetConsumingEnumerable()) what(); }) { IsBackground = true, Name = "other windows" };
    thread.SetApartmentState(ApartmentState.MTA);
    thread.Start();
  }

  public Task<T> Do<T>(Func<T> what) {
    var done = new TaskCompletionSource<T>(TaskCreationOptions.RunContinuationsAsynchronously);
    todo.Add(() => { try { done.SetResult(what()); } catch (Exception x) { done.SetException(x); } });   // every program answers in its own way, and none may end this thread
    return done.Task;
  }

  /// It ends when it is done with what it is at.
  public void Leave() => todo.CompleteAdding();
}

/// The half of DENBOX CompControl that can do something (docs/COMPCONTROL.md). The service says what is to be done and what the person has to be asked. This side knows the window, sees the
/// person's answers itself, and does a step only for the session that is open, once, and only with a yes that covers exactly this step. No text of a page, a window or a model can stand in for that.
/// All of it runs on the thread of the window; only the work in other windows runs on a Worker.
sealed class CompControl(ITarget target, Contract contract, Action<string, JsonElement> send, Action<string> show, Action<string> log) : IDisposable {
  /// How long one reading and one step may take before the program counts as hanging. The service waits longer than both together.
  internal int Patience = 12_000;
  /// Called when a session begins (true) and ends (false): the window takes the keys for Stop and gives them back. Says the name of the keys, or "" when another program has them.
  internal Func<bool, string>? Keys;
  readonly Dictionary<string, Choice> choices = [];
  Worker? worker;
  string? session;
  Choice? window;
  bool begun, paused, plan;   // `plan`: the open question is about a whole plan, so a yes to it takes the place of every one before
  long ask, seen, last;   // the question that is open, or 0; the newest one that came, and the newest step
  Gate? gate;       // of the step that is under way
  readonly List<Grant> offered = [], granted = [];   // what a yes to the open question covers, and what the person has said yes to

  internal string? Session => session;

  /// One thing the person can agree to.
  sealed class Grant(JsonElement x) {
    readonly string all = string.Join("\0", Text(x, "do"), Text(x, "kind"), Text(x, "label"), Text(x, "window"), Text(x, "text") ?? "\u0001");
    public bool Covers(Act act) => all == string.Join("\0", act.Do, act.Kind, act.Label, act.Window, (act.Do == "adjust" ? act.Direction : act.Text) ?? "\u0001");
  }

  static string? Text(JsonElement x, string name) => x.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
  static long Number(JsonElement x, string name) => x.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt64(out var n) ? n : 0;

  void Tell(object comp) => show(JsonSerializer.Serialize(new { comp }));

  // ---- what the person does on the page

  /// A checked message of the page: compControl, compPlan or compStop.
  public void FromPage(string action, JsonElement body) {
    if (action == "compStop") { Stop(Text(body, "why") ?? "stop"); return; }
    if (action == "compPlan") {
      if (session == null || Text(body, "session") != session || ask == 0 || Number(body, "ask") != ask || paused) return;   // late, or no question
      var answer = Text(body, "answer");
      if (plan || answer == "no") granted.Clear();
      if (answer == "yes") granted.InsertRange(0, offered);   // in the order in which they are to be done: a single step comes before what is left of a plan
      offered.Clear();
      ask = 0;
      send(action, body);
      return;
    }
    var op = Text(body, "op");
    if (op is "open" or "windows") Windows();
    if (op == "windows") return;
    if (op == "start") { Begin(action, body); return; }
    if (op is "pause" or "takeover" or "resume") {
      if (session == null || Text(body, "session") != session) return;
      paused = op != "resume";
      if (paused) { Forget(); gate?.Close(); }   // a step that is not sent yet is not sent any more
      if (op == "takeover" && window is { } its) _ = Run(() => { target.Show(its); return new Result("read"); }, new Gate());
    }
    send(action, body);
  }

  /// Looks which windows there are. The page gets their names and a key for each, never a handle or a path.
  async void Windows() {
    var found = await Run(target.List, null);
    choices.Clear();
    foreach (var c in found ?? []) choices[c.Key] = c;
    Tell(new { windows = choices.Values.Select(c => new { key = c.Key, app = c.App, title = c.Title }).ToArray(), trouble = found == null ? "Windows did not say which windows are open. Try it again." : "" });
  }

  void Begin(string action, JsonElement body) {
    if (session != null) { Tell(new { refused = "A task is going on already. Stop it first." }); return; }
    if (!choices.TryGetValue(Text(body, "target") ?? "", out var chosen)) { Tell(new { refused = "Choose the window for the task." }); return; }
    session = Guid.NewGuid().ToString("N");
    window = chosen;
    begun = paused = false;
    try { send(action, contract.Added(body, ("session", session), ("app", chosen.App), ("title", chosen.Title))); }
    catch (Fault) { Drop(); throw; }   // the service did not get it
  }

  /// Ends the session at once, on this side first. The service hears why, and tells the page what was done until then.
  public void Stop(string why) {
    var was = session;
    Drop();
    // Also without a session here: the test of a model has none, and Stop is for that, too.
    send("compStop", JsonSerializer.SerializeToElement(was == null ? new Dictionary<string, string> { ["action"] = "compStop", ["why"] = why } : new Dictionary<string, string> { ["action"] = "compStop", ["session"] = was, ["why"] = why }));
  }

  /// Only when a task goes on: the PC is locked or sleeps.
  public void End(string why) { if (session != null) Stop(why); }

  /// Forgets the session without a word, as when the page is new or the service is gone. From here on no step of it is done, also not one that is on its way.
  public void Drop() {
    if (session != null && begun) Keys?.Invoke(false);
    session = null; window = null; begun = paused = false;
    gate?.Close();
    gate = null;
    Forget();
  }

  void Forget() { ask = 0; offered.Clear(); granted.Clear(); }

  // ---- what the service says

  /// Looks at a page before the window gets it. True: it was for this side alone, and the page does not see it.
  public bool FromService(JsonElement page) {
    if (page.TryGetProperty("compStep", out var step)) { Step(step); return true; }
    if (!page.TryGetProperty("comp", out var comp) || comp.ValueKind != JsonValueKind.Object || session == null) return false;
    if (!begun && comp.TryGetProperty("refused", out _)) { Drop(); return false; }
    if (Text(comp, "session") != session) return false;
    if (!begun) { begun = true; Tell(new { session, stopKeys = Keys?.Invoke(true) ?? "" }); }
    if (Text(comp, "state") is "completed" or "cancelled" or "blocked" or "failed") { Drop(); return false; }
    if (paused || !comp.TryGetProperty("ask", out var asked) || asked.ValueKind != JsonValueKind.Object) return false;
    var id = Number(asked, "id");
    if (id <= seen) return false;   // the same question once more, perhaps after its answer
    ask = seen = id;
    plan = Text(asked, "each") != null;
    offered.Clear();
    if (asked.TryGetProperty("grants", out var grants) && grants.ValueKind == JsonValueKind.Array) foreach (var g in grants.EnumerateArray()) if (g.ValueKind == JsonValueKind.Object) offered.Add(new(g));
    return false;
  }

  /// Does the one step that the service asks for, and says what came of it.
  async void Step(JsonElement x) {
    var its = session;
    var number = Number(x, "step");
    if (its == null || window is not { } where || Text(x, "session") != its || number <= last) return;   // of a session that is over, or done already
    last = number;
    var act = new Act { Do = Text(x, "do") ?? "", Kind = Text(x, "kind") ?? "", Label = Text(x, "label") ?? "", Window = Text(x, "window") ?? "", Text = Text(x, "text"), Direction = Text(x, "direction"), Number = Number(x, "number") };
    Result came;
    if (paused) came = new("held");
    else if (act.Do == "read") {
      var one = gate = new Gate();
      came = await Run(() => target.Read(where, one), one) ?? new Result("missed", Slow);
    }
    else if (act.Do == "scroll" || Allowed(act)) {
      var one = gate = new Gate();
      var done = await Run(() => target.Do(where, act, one), one);
      came = done ?? new Result(!one.Close() ? "lost" : paused ? "held" : "missed", Slow);
      if (came.State == "lost" && session == its) {   // what the window shows now, seen by another thread
        var look = new Gate();
        came = new("lost", Slow, (await Run(() => target.Read(where, look), look))?.Text);
      }
    }
    else came = new("refused", "Nobody has said yes to this step, so it was not done.");
    if (session != its) return;   // stopped in the meantime
    if (came.State is not ("read" or "held" or "verified" or "unknown" or "missed") || act.Do == "type" && came.State == "unknown") granted.Clear();   // a plan that breaks off is over
    gate = null;
    Reply(its, number, came);
  }

  /// Takes the yes for this step, if there is one. A plan goes in its order, so what came before this step and was left out does not count any more.
  bool Allowed(Act act) {
    var at = granted.FindIndex(g => g.Covers(act));
    if (at < 0) return false;
    granted.RemoveRange(0, at + 1);
    return true;
  }

  const string Slow = "The program did not answer in time.";

  void Reply(string its, long step, Result came) {
    var said = new Dictionary<string, object> { ["action"] = "compResult", ["session"] = its, ["step"] = step, ["state"] = came.State, ["said"] = came.Said };
    if (came.Text != null) said["text"] = came.Text;
    try { send("compResult", JsonSerializer.SerializeToElement(said)); }
    catch (Fault) { Drop(); Tell(new { session = its, state = "failed", result = new { met = "no", said = "DENBOX AI could not go on with this task." } }); }   // nothing is waiting any more; the service ends the task by itself
  }

  /// Works in another window without ever holding up ours. Null: it took too long or went wrong, and it is left alone. `its`: the gate of the work, so that it changes nothing afterwards.
  async Task<T?> Run<T>(Func<T> what, Gate? its) where T : class {
    var on = worker ??= new Worker();
    var work = on.Do(what);
    if (await Task.WhenAny(work, Task.Delay(Patience)) == work) {
      try { return await work; }
      catch (Exception x) { log("comp: " + x.GetType().Name); return null; }   // only the kind: the words could be of the window
    }
    its?.Leave();
    if (worker == on) worker = null;
    on.Leave();
    log("comp: hangs");
    return null;
  }

  public void Dispose() { Drop(); worker?.Leave(); worker = null; }
}
