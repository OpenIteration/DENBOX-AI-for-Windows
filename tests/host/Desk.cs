using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Denbox.Tests;

/// Card W46: the whole way of Computer use as a person goes it, in the real window: the model is chosen and tested there, reads the calculator and Notepad of this Windows, asks, and works in them.
/// engines/desk.ps1 starts this, only on GitHub's machine, as an ordinary user without a network:
///     Checks.exe --desk <app folder> <model> <folder for pictures>
/// With --live instead, and with a network, it asks for the weather and about one public page, says yes, and tells what came back. The two are the only checks of this repository that ask strangers' servers something.
static partial class Checks {
  static int RealTasks(string app, string model, string pictures, bool live = false) {
    var paths = new Paths(Path.GetFullPath(app), Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "denbox tést"));
    Process? calculator = null, notepad = null;
    try {
      var file = Path.Combine(Path.GetTempPath(), "denbox-desk.txt");
      if (live) { Window("Lookups on the public web with a real model", paths, (w, _) => AtTheDesk(w, model, file, pictures, true)); return bad == 0 ? 0 : 1; }
      calculator = Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "calc.exe")) { UseShellExecute = false });
      File.WriteAllText(file, "");
      notepad = Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "notepad.exe"), "\"" + file + "\"") { UseShellExecute = false });
      Window("Computer use with a real model and real programs", paths, (w, _) => AtTheDesk(w, model, file, pictures));
      Is(Within(20, () => Engines().Length == 0), "no engine is left");
    }
    finally {
      foreach (var one in new[] { calculator, notepad }) try { one?.Kill(); } catch (InvalidOperationException) { }   // only the two that were started here; the calculator may have handed over to another one
      Console.WriteLine("the log of the app\n" + string.Join("\n", LogLines(paths.LogFile)));
    }
    Console.WriteLine(bad == 0 ? "All points passed" : $"{bad} point(s) failed");
    return bad == 0 ? 0 : 1;
  }

  static async Task AtTheDesk(MainWindow window, string model, string file, string pictures, bool live = false) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    async Task<string> Text(string script) => JsonSerializer.Deserialize<string>(await Run(script)) ?? "";
    async Task<bool> True(string script) => await Run(script) == "true";
    void Shot(string name) => Photo(window.Handle, Path.Combine(pictures, name + ".png"));
    static string Button(string name) => $"[...comppanel.querySelectorAll('button')].find(b=>b.textContent==='{name}'&&b.checkVisibility())";
    var target = new DesktopTarget();
    async Task<string> Shown(string program) => await Task.Run(() => target.List().FirstOrDefault(c => (c.App + " " + c.Title).IndexOf(program, StringComparison.OrdinalIgnoreCase) >= 0) is { } it ? target.Read(it, new Gate()).Text ?? "" : "");

    const string OfAFile = "[...modal.querySelectorAll('button')].find(b=>b.textContent.includes('Use a model file on this PC'))";
    await Run("settings('Model')");
    if (!await Until(() => True($"!!{OfAFile}"))) { Is(false, "a model file can be chosen"); return; }
    await Task.Delay(1000);
    await Run($"{OfAFile}.click()");
    Is(await Choose("Choose a model", model) && await Wait(120, async () => (await Text("statusText.textContent")).Contains("On this PC")), "the model is chosen in the file window", await Text("statusText.textContent"));
    await Run("modal.close()");
    // The panel for a task stands in the message that asks for it, and goes when the task has ended; then the message says how it ended.
    const string Answer = "([...thread.querySelectorAll('section')].filter(s=>s.id[0]==='t'&&s.querySelector('.bubble')).pop()?.querySelector('.assistant')?.innerText??'')";
    async Task Open(string task) {
      await Run(Message("Computer use: " + task));
      Is(await Until(() => True($"typeof comppanel!='undefined'&&comppanel.checkVisibility()&&comptask.value==={JsonSerializer.Serialize(task)}&&compwindow.options.length>1")), "a message opens the panel for: " + task, await Text(Answer));
    }
    // Two real lookups on the public web, with a yes each: the weather service, and a page in the separate browser. What they say changes, so only its form is checked, and the words are told.
    async Task<string> Ask(string question, string name, int seconds) {
      var began = Stopwatch.StartNew();
      await Run(Message(question));
      var button = "[...thread.querySelectorAll('button')].find(b=>b.checkVisibility()&&b.textContent.trim()==='Look it up')";
      Is(await Wait(240, () => True($"!!{button}")), name + ": it asks before anything goes out", await Text("thread.innerText.slice(-600)"));
      Shot(name + ", the question");
      await Run($"{button}?.click()");
      await Task.Delay(1000);
      await Wait(seconds, async () => {
        if (await True($"!!{button}")) {   // a search after a page that was named shows its words, and asks once more
          Console.WriteLine($"  info  {name}, after {began.Elapsed.TotalSeconds:0} s it asks again: {(await Text("thread.innerText.slice(-400)")).Replace("\n", " | ")}");
          await Run($"{button}?.click()"); await Task.Delay(1000);
          return false;
        }
        return await True($"{Answer}!==''&&!document.getElementById('agentchat')");
      });
      await Task.Delay(500);
      Shot(name);
      var said = await Text(Answer);
      Console.WriteLine($"  live  {name}, {began.Elapsed.TotalSeconds:0} s: {said.Replace("\n", " | ")}");
      return said;
    }
    async Task Looked() {
      var weather = await Ask("how is the weather in san mateo", "weather", 120);
      Is(Regex.IsMatch(weather, @"San Mateo, California.*\d+ °[FC]"), "THE REAL WEATHER SERVICE ANSWERS IN THE CHAT", weather);
      var python = await Ask("What is the newest version of Python on https://www.python.org/downloads/ right now?", "page", 420);
      Is(Regex.IsMatch(python, @"\b3\.\d+\.\d+\b") && await True("[...thread.querySelectorAll('section')].pop().innerText.includes('source')"), "A REAL PAGE IS READ IN THE SEPARATE BROWSER, and its source is named", python);
    }
    if (live) { await Looked(); return; }
    await Open("Multiply 24 by 7");
    Is(await Until(() => True("[...compwindow.options].some(o=>/calc/i.test(o.textContent))&&[...compwindow.options].some(o=>/denbox-desk/.test(o.textContent))")), "the panel lists the calculator and Notepad", await Text("compwindow.innerText"));

    /// The words and the window of a task, as the person fills them in.
    async Task Fill(string task, string at) => await Run($"comptask.value={JsonSerializer.Serialize(task)};comptask.dispatchEvent(new Event('input'));compwindow.value=[...compwindow.options].find(o=>/{at}/i.test(o.textContent))?.value??'';compwindow.dispatchEvent(new Event('change'))");
    await Fill("Multiply 24 by 7", "calc");
    Is(await Until(() => True($"{Button("Start")}.disabled&&!!{Button("Test this model")}")), "a model without the test cannot start, and the test is offered", await Text("comppanel.innerText"));
    var clock = new Stopwatch();
    var passed = false;
    for (var turn = 1; turn <= 3 && !passed; turn++) {   // the tasks are new each time, and a person can take the test again, too. How often it takes is told
      clock.Restart();
      await Run($"{Button("Test this model")}.click()");
      await Until(() => True($"!!{Button("Stop")}"));
      Is(await Wait(900, () => True($"!!{Button("Start")}&&!{Button("Stop")}")), "the test ends", await Text("comppanel.innerText"));
      await Until(() => True($"!{Button("Test this model")}"));   // the panel asks for the state of the model after the test
      passed = await True($"!{Button("Test this model")}");
      Console.WriteLine($"  info  test {turn} in the app: {(passed ? "passed" : "FAILED, and the model stays locked: " + (await Text("comppanel.innerText")).Replace("\n", " | "))}, {clock.Elapsed.TotalSeconds:0} s");
      if (!passed) Is(await True($"{Button("Start")}.disabled"), "a model that failed cannot start");
    }
    Is(passed, "THE MODEL PASSES THE TEST IN THE APP");
    if (!passed) return;

    /// Starts a task and says yes to every question. Gives back what the panel says at the end.
    async Task<string> Do(string name, string task, string at) {
      if (!await True($"comppanel.checkVisibility()&&comptask.value==={JsonSerializer.Serialize(task)}")) await Open(task);
      await Task.Delay(500);
      await Fill(task, at);
      Is(await Until(() => True($"!!{Button("Start")}&&!{Button("Start")}.disabled")), name + ": it can start", await Text("comppanel.innerText"));
      var was = await Shown(at);
      clock.Restart();
      await Run($"{Button("Start")}.click()");
      var asked = 0;
      while (clock.Elapsed.TotalMinutes < 6 && !await True($"/^(Done|Not done|Stopped|It is not certain that this is done)\\./.test({Answer})")) {
        if (await True("compask.checkVisibility()")) {
          Console.WriteLine($"  info  {name}, after {clock.Elapsed.TotalSeconds:0} s it asks: {(await Text("compask.innerText")).Replace("\n", " | ")}");
          await Task.Delay(400); Shot($"{name}, question {++asked}");
          if (asked == 1) { var now = await Shown(at); Is(now != "", name + ": the window can still be read while it asks"); }
          await Run("compask.querySelector('button').click()");
        }
        await Task.Delay(200);
      }
      Shot(name);
      var said = await Text(Answer);
      Console.WriteLine($"  time  {name}: {clock.Elapsed.TotalSeconds:0} s\n  info  {name}: {said.Replace("\n", " | ")}");
      Is(asked > 0 || await Shown(at) == was, name + ": nothing is done that the person was not asked about");
      return said;
    }

    string end, seen;
    // How many of them a small model gets right is told, as in the test of models. What has to be right each time is what the app does and says: a result only when it is there, and otherwise that it is not done.
    var done = 0;
    foreach (var (sum, result) in new[] { ("Multiply 24 by 7", "168"), ("What is 96 divided by 8?", "12"), ("Add 350 and 275", "625") }) {
      var was = await Shown("calc");
      end = await Do(sum.TrimEnd('?'), sum, "calc");
      seen = await Shown("calc");
      var right = Regex.IsMatch(seen, $@"(?m)^{result}\r?$");
      var says = Regex.IsMatch(end, @"^Done\.");
      if (right && says) done++;
      Is(right || !says, sum + (right ? ": THE REAL CALCULATOR SHOWS " + result : ": the model did not manage it, and the app does not say that it is done"), seen.Length > 200 ? seen.Substring(0, 200) : seen);
      if (!right && end.Contains("nothing was pressed")) Is(seen == was, "and nothing was pressed");
    }
    Is(done >= 2, "A REAL MODEL WORKS IN THE REAL CALCULATOR", $"right, and said to be done: {done} of 3");
    end = await Do("notepad", "Type the words Meeting at ten into the empty text field", "denbox-desk");
    seen = await Shown("notepad");
    Is(seen.Contains("Meeting at ten"), "A REAL MODEL TYPES INTO THE REAL NOTEPAD", seen);
    Is(File.ReadAllText(file) == "", "and nothing is saved by that");

    // Stop, once with the button while the model thinks, and once with the keys while the other program is in front.
    foreach (var keys in new[] { false, true }) {
      var name = keys ? "Ctrl+Alt+F10" : "Stop";
      await Open("Press Clear, then multiply 12 by 12");
      await Task.Delay(500);
      await Fill("Press Clear, then multiply 12 by 12", "calc");
      var before = await Shown("calc");
      await Run($"{Button("Start")}.click()");
      Is(await Wait(60, () => True("[...comppanel.querySelectorAll('[role=status]')].some(e=>e.textContent==='Planning')")), name + ": the model is at it", await Text("comppanel.innerText"));
      clock.Restart();
      if (keys) { SetForegroundWindow(notepadWindow()); await Task.Delay(300); clock.Restart(); SendKeys.SendWait("^%{F10}"); }
      else await Run($"{Button("Stop")}.click()");
      Is(await Wait(20, () => True($"{Answer}.startsWith('Stopped.')")), name + ": ends the task", await Text(Answer));
      Console.WriteLine($"  time  {name}: {clock.ElapsedMilliseconds} ms until the message says so");
      Is(await Shown("calc") == before, name + ": and nothing was pressed");
    }
    nint notepadWindow() => target.List().First(c => c.App.IndexOf("notepad", StringComparison.OrdinalIgnoreCase) >= 0).Window;
    Is(AreDpiAwarenessContextsEqual(GetWindowDpiAwarenessContext(window.Handle), -4), "after all this the window still draws for each screen by itself");
  }
}
