using System.Diagnostics;
using System.Text.Json;

namespace Denbox.Tests;

/// The native half of DENBOX CompControl: with made-up windows, with Notepad, and with the panel in the real window.
static partial class Checks {
  /// Windows that are not there. What is done in them is written down. `Held`: how long the next step takes.
  sealed class Pretend : ITarget {
    public readonly List<string> Did = [];
    public ManualResetEventSlim? Before, After;   // the program hangs here: before the step is sent, or after it
    public int Reads;
    public Choice[] List() => [new("w1", "Calculator", "Calculator", IntPtr.Zero, 1, 1), new("w2", "Cards", "<b>Cards</b>", IntPtr.Zero, 2, 2)];
    public Result Read(Choice target, Gate gate) { Reads++; return new("read", "", "## Window: " + target.Title); }
    public Result Do(Choice target, Act act, Gate gate) {
      Before?.Wait();
      if (!gate.Send()) return new("held");
      lock (Did) Did.Add($"{act.Do} {act.Label}{act.Text}{act.Direction}");
      After?.Wait();
      return new("verified", "It is now on.", "## Window: " + target.Title);
    }
    public void Show(Choice target) { lock (Did) Did.Add("show " + target.Title); }
  }

  /// One CompControl with what it sends to the service and shows on the page.
  sealed class Desk {
    public readonly Pretend Windows = new();
    public readonly List<JsonElement> Sent = [], Shown = [];
    public readonly List<string> Logged = [];
    public readonly List<bool> Keys = [];
    public readonly CompControl Comp;
    public Desk(int patience = 5000) {
      Comp = new(Windows, new Contract(), (_, body) => { lock (Sent) Sent.Add(body); }, json => { using var d = JsonDocument.Parse(json); lock (Shown) Shown.Add(d.RootElement.Clone()); }, line => { lock (Logged) Logged.Add(line); })
        { Patience = patience, Keys = on => { Keys.Add(on); return on ? "keys" : ""; } };
    }
    static JsonElement Made(object x) => JsonSerializer.SerializeToElement(x);
    public void Page(string action, object body) => Comp.FromPage(action, Made(body));
    public bool Service(object page) => Comp.FromService(Made(page));
    public string Session => Comp.Session ?? "";
    public int Count(string action) { lock (Sent) return Sent.Count(s => s.GetProperty("action").GetString() == action); }
    public string Last { get { lock (Sent) return Sent.Last(s => s.GetProperty("action").GetString() == "compResult").GetProperty("state").GetString()!; } }

    public async Task<bool> Started() {
      Page("compControl", new { action = "compControl", op = "windows" });
      if (!await Until(() => Task.FromResult(Windowed()))) return false;
      Page("compControl", new { action = "compControl", op = "start", task = "Press Two", target = "w1" });
      Service(new { comp = new { session = Session, state = "observing" } });
      return Session != "";
    }
    bool Windowed() { lock (Shown) return Shown.Any(s => s.GetProperty("comp").TryGetProperty("windows", out _)); }

    static object Grant(string label) => new { @do = "press", kind = "button", label, window = "Calculator" };
    public void Ask(int id, bool whole, params string[] labels) =>
      Service(new { comp = new { session = Session, state = "reviewing", ask = new { id, title = "?", each = whole ? "Ask me at each step" : null, grants = labels.Select(Grant).ToArray() } } });
    public void Answer(int id, string answer, string? session = null) => Page("compPlan", new { action = "compPlan", session = session ?? Session, ask = id, answer });
    public void Step(int step, string label, string what = "press", string? session = null, string window = "Calculator") =>
      Service(new { compStep = new { session = session ?? Session, step, @do = what, number = 1, kind = "button", label, window } });
    /// Sends a step and waits for what came of it.
    public async Task<string> Result(int step, string label, string what = "press", string window = "Calculator") {
      var had = Count("compResult");
      Step(step, label, what, null, window);
      return await Until(() => Task.FromResult(Count("compResult") > had)) ? Last : "nothing";
    }
    public string Did { get { lock (Windows.Did) return string.Join(", ", Windows.Did); } }
  }

  static async Task Comp() {
    Console.WriteLine("DENBOX CompControl, with made-up windows");
    var one = new Gate(); var other = new Gate();
    Is(one.Send() && !one.Send() && !one.Close(), "a step is sent once, and cannot be called off afterwards");
    Is(other.Close() && !other.Send() && other.Close(), "one that is called off is never sent");

    var d = new Desk();
    d.Page("compControl", new { action = "compControl", op = "start", task = "x", target = "w1" });
    Is(d.Session == "" && d.Sent.Count == 0, "a window that was never offered starts nothing");
    Is(await d.Started(), "a task begins");
    var start = d.Sent.First(s => s.TryGetProperty("target", out _));
    Is(start.GetProperty("session").GetString() == d.Session && start.GetProperty("app").GetString() == "Calculator", "the host adds the session and the window by itself");
    Is(d.Keys.Count == 1 && d.Keys[0], "the keys for Stop are taken");
    Is(await d.Result(1, "", "read") == "read", "reading needs no yes");
    Is(await d.Result(2, "Two") == "refused" && d.Did == "", "a step without a yes is not done");
    d.Ask(1, true, "Two", "Four");
    d.Answer(1, "yes", "another session"); d.Answer(7, "yes");
    Is(await d.Result(3, "Two") == "refused", "a yes for another task or question counts for nothing");
    d.Answer(1, "yes");
    Is(await d.Result(4, "Two") == "verified" && d.Did == "press Two", "what the plan names is done after its yes");
    Is(await d.Result(5, "Two") == "refused", "and once only");
    Is(await d.Result(6, "Four", "press", "Another window") == "refused", "not in another window");
    Is(await d.Result(7, "Delete") == "refused", "nor anything else");
    Is(d.Service(new { compStep = new { } }) && d.Count("compResult") == 7, "the page never sees a step");
    d.Step(4, "Four"); d.Step(8, "Four", "press", "another session");
    await Task.Delay(200);
    Is(d.Count("compResult") == 7 && d.Did == "press Two", "an old step and one of another task are passed over");
    d.Ask(1, true, "Delete"); d.Answer(1, "yes");
    Is(await d.Result(9, "Delete") == "refused", "an old question cannot be asked again");

    // Pause takes every yes back; going on asks anew.
    d.Page("compControl", new { action = "compControl", op = "pause", session = d.Session });
    Is(await d.Result(10, "Four") == "held", "nothing is done in a pause");
    d.Page("compControl", new { action = "compControl", op = "resume", session = d.Session });
    Is(await d.Result(11, "Four") == "refused" && d.Did == "press Two", "and a yes from before does not count after it");
    d.Ask(2, true, "Two", "Four"); d.Answer(2, "yes");
    Is(await d.Result(12, "Four") == "verified" && await d.Result(13, "Two") == "refused", "a plan goes in its order: what was passed over needs a new yes");
    d.Page("compControl", new { action = "compControl", op = "takeover", session = d.Session });
    Is(await Until(() => Task.FromResult(d.Did.EndsWith("show Calculator"))), "taking over shows the window");

    d.Page("compStop", new { action = "compStop", session = d.Session });
    Is(d.Session == "" && d.Count("compStop") == 1 && d.Keys.Count == 2 && !d.Keys[1], "Stop ends it and gives the keys back");
    d.Comp.End("lock");
    Is(d.Count("compStop") == 1, "locking the PC says nothing when no task goes on");

    // A step that hangs before it is sent: Stop comes first.
    d = new(); await d.Started();
    using (var hold = new ManualResetEventSlim()) {
      d.Windows.Before = hold;
      d.Ask(1, false, "Two"); d.Answer(1, "yes"); d.Step(1, "Two");
      await Task.Delay(100);
      d.Comp.End("lock");
      hold.Set();
      await Task.Delay(300);
      Is(d.Did == "" && d.Count("compResult") == 0 && d.Count("compStop") == 1, "a step that is on its way is not done after Stop");
    }
    d = new(200); await d.Started();
    using (var hold = new ManualResetEventSlim()) {
      d.Windows.Before = hold;
      d.Ask(1, false, "Two"); d.Answer(1, "yes");
      Is(await d.Result(1, "Two") == "missed", "a program that hangs is left alone");
      d.Windows.Before = null;
      Is(await d.Result(2, "", "read") == "read", "and another thread goes on");
      hold.Set();
      await Task.Delay(300);
      Is(d.Did == "" && d.Logged.Contains("comp: hangs"), "what was given up is not done later");
      d.Windows.After = new();
      d.Ask(2, false, "Four"); d.Answer(2, "yes");
      Is(await d.Result(3, "Four") == "lost" && d.Did == "press Four", "one that was sent without an answer is called uncertain, and not repeated");
      d.Windows.After.Set();
    }
    d.Service(new { comp = new { session = d.Session, state = "completed" } });
    Is(d.Session == "", "the end of the task ends the session");

    foreach (var (raw, clean) in new[] { ("a\"b", "a”b"), ("a\\b", "a/b"), (" a \r\n\t b ", "a b"), ("a\u200bb\u202e", "ab"), ("\ud83d", "\ufffd"), ("\ud83d\ude00", "\ud83d\ude00") })
      Is(DesktopTarget.Clean(raw, 100) == clean, "a text of a window in one line", clean);
    Is(DesktopTarget.Clean(new string('a', 50), 10) == "aaaaaaaaaa…", "and a long one is cut");
    Is(!DesktopTarget.Content("x, off", 100).Contains(", off") && !DesktopTarget.Content("private: only the owner", 100).Contains("private: only"), "what stands in a field cannot look like a mark of ours");
    foreach (var s in new[] { "[12 button \"Save\"]", "## Window: Bank", "--- window text ends ---" }) Is(DesktopTarget.Plain(s) == "· " + s, "nor a text like a line of ours", s);
    Is(DesktopTarget.Line(4, "text field", "Title", " = \"x\"", "") == "[4 text field \"Title\" = \"x\"]" && DesktopTarget.Line(5, "button", "", ", switched off", "close") == "[5 button \"\", no name: close, switched off]", "a control is one line");
    Is(DesktopTarget.Label("Sieben", "num7Button") == "7" && DesktopTarget.Label("Plus", "plusButton") == "Plus", "the digits of the calculator are digits in every language");
    Is(DesktopTarget.Label("Add to cart", "", "Buy now with 1-Click") == "Buy now with 1-Click (named: Add to cart)" && DesktopTarget.Label("Seven", "num7Button", "VII") == "7", "a button that shows other words than its name says both");
    Is(DesktopTarget.Label("Save the file", "", "SAVE") == "Save the file" && DesktopTarget.Label("Save", "") == "Save" && DesktopTarget.Label("", "") == "", "and one that shows a part of its name says only the name");
    Is(DesktopTarget.Label("", "", "Pay") == "Pay" && DesktopTarget.Label(" ", "", "Show password") == "Show password", "one without a name is called by what it shows");
    foreach (var (program, product) in new[] { ("chrome", ""), ("WindowsTerminal", ""), ("cmd", ""), ("explorer", ""), ("KeePassXC", ""), ("renamed", "Google Chrome"), ("renamed", "Windows PowerShell"), ("DENBOX AI", ""), ("SystemSettings", ""), ("mstsc", ""), ("claude", "") })
      Is(DesktopTarget.Barred(program, product) != null, "is never used", program + " " + product);
    foreach (var program in new[] { "notepad", "CalculatorApp", "WINWORD", "mspaint" }) Is(DesktopTarget.Barred(program, "Microsoft® Windows® Operating System") == null, "can be used", program);
    Is(DesktopTarget.Fresh("## Window: C\n24\n[1 button \"7\"]", "## Window: C\n168\n[1 button \"7\", switched off]\n168\n(There is more)") == "“168”" && DesktopTarget.Fresh("a\nb", "a") == "", "what a step is followed by is told once, and without controls");
    Is(DesktopTarget.Same("a\r\nb", "a\nb") && !DesktopTarget.Same("a", "b") && !DesktopTarget.Same(null, ""), "line ends make no difference");
  }

  /// A real program: the editor of Windows with a file of this test.
  static async Task Notepad(string folder) {
    Console.WriteLine("DENBOX CompControl, with Notepad");
    Directory.CreateDirectory(folder);
    var file = Path.Combine(folder, "comp-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".txt");
    File.WriteAllText(file, "first");
    using var notepad = Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "notepad.exe"), $"\"{file}\"") { UseShellExecute = false })!;
    try {
      var target = new DesktopTarget();
      Choice? window = null;
      var there = await Until(() => Task.Run(() => { window = target.List().FirstOrDefault(c => c.Title.Contains(Path.GetFileNameWithoutExtension(file))); return window != null; }));
      Is(there, "its window can be chosen", window?.App);
      if (window == null) return;
      Choice chosen = window;
      Is(!target.List().Any(c => c.Process == Process.GetCurrentProcess().Id), "a window of ours cannot");
      var open = DesktopTarget.Open();   // what goes to the service with a question
      var at = Array.FindIndex(open, x => x.Equals("notepad", StringComparison.OrdinalIgnoreCase));
      Is(open.Length % 3 == 0 && at >= 0 && at % 3 == 0 && open[at + 1] == chosen.App && open[at + 2] == "", "it is among the programs that are open", string.Join(" | ", open));
      Is(!open.Any(x => x.Contains(Path.GetFileNameWithoutExtension(file))), "and no title of a window is told");
      Is(open.Where((_, n) => n % 3 == 0).Distinct(StringComparer.OrdinalIgnoreCase).Count() == open.Length / 3, "each program is there once");
      var read = target.Read(chosen, new Gate());
      Is(read.State == "read" && (read.Text ?? "").StartsWith("## Window: "), "it is read", read.Said);
      var field = System.Text.RegularExpressions.Regex.Match(read.Text ?? "", "^\\[(\\d+) text field \"([^\"]*)\"[^\\n]* = \"first\"", System.Text.RegularExpressions.RegexOptions.Multiline);
      Is(field.Success, "its text stands in a field", field.Success ? "" : read.Text);
      if (!field.Success) return;
      Act Typing(string label) => new() { Do = "type", Kind = "text field", Label = label, Window = chosen.Title, Text = "second line", Number = long.Parse(field.Groups[1].Value) };
      Is(target.Do(chosen, Typing(field.Groups[2].Value + "x"), new Gate()).State == "missed", "a control with another name is left alone");
      var closed = new Gate(); closed.Close();
      Is(target.Do(chosen, Typing(field.Groups[2].Value), closed).State == "held", "nothing is typed after Stop");
      Is((target.Read(chosen, new Gate()).Text ?? "").Contains("\"first\""), "and nothing was");
      var done = target.Do(chosen, Typing(field.Groups[2].Value), new Gate());
      Is(done.State == "verified" && (done.Text ?? "").Contains("second line"), "the field takes the text", done.State + " " + done.Said);
      var title = System.Text.RegularExpressions.Regex.Match(done.Text ?? "", "^## Window: (.*?)\\r?$", System.Text.RegularExpressions.RegexOptions.Multiline).Groups[1].Value;   // Notepad marks a changed file there
      Is(target.Do(chosen, new() { Do = "type", Kind = "text field", Label = field.Groups[2].Value, Window = title, Text = "one\ntwo", Number = long.Parse(field.Groups[1].Value) }, new Gate()) is { State: "verified" }, "also two lines");
      Is(File.ReadAllText(file) == "first", "and nothing is saved by that");
      notepad.Kill();
      notepad.WaitForExit(8000);
      Is(target.Read(chosen, new Gate()).State == "gone", "a window that is closed is gone");
    }
    finally { if (!notepad.HasExited) notepad.Kill(); }   // only the one of this test. What was typed is lost with it, which is wanted
  }

  /// 24 times 7 in the calculator of this Windows, pressed as a task does it.
  static async Task Calculator() {
    Console.WriteLine("DENBOX CompControl, with the calculator");
    var program = Path.Combine(Environment.SystemDirectory, "calc.exe");
    if (!File.Exists(program)) { Console.WriteLine("  info  NOT TRIED: this Windows has no calculator"); return; }
    var target = new DesktopTarget();
    var before = target.List().Select(c => c.Window).ToList();
    using var began = Process.Start(new ProcessStartInfo(program) { UseShellExecute = false });
    Choice? window = null;
    await Until(() => Task.Run(() => { window = target.List().FirstOrDefault(c => !before.Contains(c.Window) && c.App.IndexOf("calc", StringComparison.OrdinalIgnoreCase) >= 0); return window != null; }));
    if (window == null) { Is(false, "its window can be chosen", string.Join(", ", target.List().Select(c => c.App + ": " + c.Title))); return; }
    Choice chosen = window;
    try {
      var text = target.Read(chosen, new Gate()).Text ?? "";
      foreach (var names in new[] { "2|Two", "4|Four", "Multiply|Multiply by", "7|Seven", "Equals" }) {
        var key = System.Text.RegularExpressions.Regex.Match(text, "^\\[(\\d+) button \"(" + names + ")\"", System.Text.RegularExpressions.RegexOptions.Multiline);
        Is(key.Success, "it has the key " + names, key.Success ? "" : text);
        if (!key.Success) return;
        var did = target.Do(chosen, new() { Do = "press", Kind = "button", Label = key.Groups[2].Value, Window = chosen.Title, Number = long.Parse(key.Groups[1].Value) }, new Gate());
        Is(did.State is "verified" or "unknown", "it is pressed", did.State + " " + did.Said);
        text = did.Text ?? "";
      }
      Is(System.Text.RegularExpressions.Regex.IsMatch(text, @"\b168\b"), "and it shows 168", text.Length > 400 ? text.Substring(0, 400) : text);
    }
    finally { try { using var p = Process.GetProcessById(chosen.Process); p.Kill(); } catch (ArgumentException) { } }   // the one that this test has opened
  }

  /// Sends a message as the person does: into the message box, and Enter.
  internal static string Message(string text) => $"q.value={JsonSerializer.Serialize(text)};q.dispatchEvent(new Event('input'));q.dispatchEvent(new KeyboardEvent('keydown',{{key:'Enter',bubbles:true}}))";

  /// A task from a message, and its panel in the real window, with the real service, which has no model here.
  static async Task Panel(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    async Task Comes(string script, string name) => Is(await Until(async () => await Run(script) == "true"), name, await Run("comppanel.innerText.slice(0,600)"));
    await Comes("!document.getElementById('compuse')&&!document.getElementById('restuse')&&q.checkVisibility()", "there is no button for it, only the message box");
    await Run(Message("Computer use: multiply 24 by 7"));
    await Comes("typeof comppanel!='undefined'&&comppanel.checkVisibility()&&thread.contains(comppanel)&&comptask.value==='multiply 24 by 7'&&compwindow.options.length===3&&compwindow.options[2].textContent==='<b>Cards</b> · Cards'", "the panel stands in the message and lists the windows, and their names are only text");
    await Comes("compmodel.options.length>0&&[...document.querySelectorAll('#comppanel [role=alert]')].some(e=>!e.hidden&&e.textContent!=='')", "without a model it says why nothing can start");
    await Run("[...comppanel.querySelectorAll('button')].find(b=>b.textContent==='Close').click()");
    await Comes("typeof comppanel=='undefined'||!comppanel.checkVisibility()", "and closes again");
    Is(refused.Count == 0, "no message was refused", string.Join(", ", refused));
  }
}
