using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.Json;

namespace Denbox.Tests;

/// Card W34: a person chooses the checked model and gets answers from it, in the real window with the real engine in its container.
/// engines/window.ps1 starts this, only on GitHub's machine, as an ordinary user without a network:
///     Checks.exe --answer <app folder> <model> <the same model, owned by somebody else> <folder for pictures>
static partial class Checks {
  const string Cut = "*Stopped before this answer was finished.*";
  /// Questions with a long answer, also from a small model: the second is for when the first answer ends early. No sign that means a key to SendKeys.
  static readonly string[] Long = ["Write a long story about a lighthouse keeper and a whale. Write at least twenty paragraphs.", "Write a list of one hundred animals. Write two sentences about each animal."];
  static bool half;   // the window was closed while a long answer was being written

  static int Answer(string app, string model, string foreign, string pictures) {
    Console.OutputEncoding = Encoding.UTF8;
    var paths = new Paths(Path.GetFullPath(app), Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "denbox tést"));
    var before = Rights(model);
    Is(!before.Contains("S-1-15-2-"), "no container may read the model at first", before);
    void Left(string when) {
      Is(Within(20, () => Engines().Length == 0), when + ": no engine is left");
      Is(Within(20, () => Rights(model) == before) && !File.Exists(Record(paths)), when + ": the model file has the rights from before, and no record is left", Rights(model) == before ? "" : Rights(model));
    }
    try {
      Window("a real model in the real window", paths, (w, _) => Talk(w, paths, model, foreign, before, pictures, Left));
      Left("closed during an answer");
      Window("opened again", paths, async (w, _) => {
        if (!await Loaded(w)) return;
        var last = await w.View.CoreWebView2.ExecuteScriptAsync("rows.length?rows.at(-1)[2]:''");
        if (half) Is(last.Contains(Cut) && last.Length > Cut.Length + 20, "the half answer is there and marked", last.Length + " characters");
        await w.View.CoreWebView2.ExecuteScriptAsync("newChat()");   // an empty chat for the next part
        Is(await Until(async () => await w.View.CoreWebView2.ExecuteScriptAsync("rows.length") == "0"), "a new chat");
      });
      TheProgram(paths, app, model, pictures, Left);
    }
    finally { Console.WriteLine("the log of the app\n" + string.Join("\n", LogLines(paths.LogFile))); }
    Console.WriteLine(bad == 0 ? "All points passed" : $"{bad} point(s) failed");
    return bad == 0 ? 0 : 1;
  }

  [DllImport("user32.dll")] static extern nint SendMessageW(nint window, int message, nint what, nint more);
  static string Record(Paths paths) => Path.Combine(paths.Data, "opened-model.json");
  static string Rights(string file) => new FileInfo(file).GetAccessControl(AccessControlSections.Access).GetSecurityDescriptorSddlForm(AccessControlSections.Access);
  /// The app may be writing to its log at the same time.
  static string[] LogLines(string file) {
    try { using var text = new StreamReader(new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite)); return text.ReadToEnd().Split(['\n'], StringSplitOptions.RemoveEmptyEntries); }
    catch (IOException) { return []; }
  }
  static Process[] Engines() => Process.GetProcessesByName("llama-server");
  static bool Within(int seconds, Func<bool> ready) { for (var i = 0; i < seconds * 10; i++, Thread.Sleep(100)) if (ready()) return true; return false; }
  static async Task<bool> Wait(int seconds, Func<Task<bool>> ready) { for (var i = 0; i < seconds * 10; i++) { if (await ready()) return true; await Task.Delay(100); } return false; }

  /// Whether a program runs in an AppContainer: 1, 0, or -1 when Windows does not say.
  static int Boxed(int id) {
    var process = OpenProcess(0x1000, false, id);   // PROCESS_QUERY_LIMITED_INFORMATION
    if (process == 0) return -1;
    var asked = OpenProcessToken(process, 8, out var token);   // TOKEN_QUERY
    CloseHandle(process);
    if (!asked) return -1;
    var told = GetTokenInformation(token, 29, out var inside, 4, out _);   // TokenIsAppContainer
    CloseHandle(token);
    return told ? inside : -1;
  }
  [DllImport("kernel32.dll")] static extern nint OpenProcess(uint rights, bool inherit, int id);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(nint handle);
  [DllImport("advapi32.dll")] static extern bool OpenProcessToken(nint process, uint rights, out nint token);
  [DllImport("advapi32.dll")] static extern bool GetTokenInformation(nint token, int kind, out int value, int size, out int needed);
  [DllImport("user32.dll")] static extern nint GetForegroundWindow();
  [DllImport("user32.dll")] static extern bool SetForegroundWindow(nint window);

  /// Every file below the folder that holds this word as UTF-8 or UTF-16, and those that could not be read. Compressed text would not be found.
  static (string[] With, string[] Closed) Search(string folder, string word) {
    var found = new List<string>(); var closed = new List<string>();
    foreach (var file in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories)) {
      var name = file.Substring(folder.Length + 1);
      try {
        using var source = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        using var all = new MemoryStream();
        source.CopyTo(all);
        var raw = all.GetBuffer().AsSpan(0, (int)all.Length);
        if (raw.IndexOf(new ReadOnlySpan<byte>(Encoding.UTF8.GetBytes(word))) >= 0 || raw.IndexOf(new ReadOnlySpan<byte>(Encoding.Unicode.GetBytes(word))) >= 0) found.Add(name);
      }
      catch (Exception e) when (e is IOException or UnauthorizedAccessException) { closed.Add(name); }   // open in WebView2, or gone in between
    }
    return ([.. found], [.. closed]);
  }

  static async Task Talk(MainWindow window, Paths paths, string model, string foreign, string before, string pictures, Action<string> left) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    async Task<string> Text(string script) => JsonSerializer.Deserialize<string>(await Run(script)) ?? "";
    void Shot(string name) => Photo(window.Handle, Path.Combine(pictures, name + ".png"));
    // Notes when each state and the first word reached the page, in milliseconds after sending.
    await Run("window.seen=[];window.asked='';window.words=0;window.sent=0;window.was=receive;receive=v=>{const at=Math.round(performance.now()-sent);if(v.stream!==undefined&&!words++)seen.push('first words '+at);if(v.status)seen.push(v.status+' '+at);if(v.dev&&!asked)asked=v.dev.error?'no '+v.dev.error:v.dev.ok?.notice?'ok '+v.dev.ok.notice:'';was(v)}");
    /// With the button in Preferences, as a person does it.
    async Task<string> Take(string path) {
      const string Button = "[...modal.querySelectorAll('button')].find(b=>b.textContent.includes('Use a model file on this PC'))";
      await Run("settings('Model')");
      if (!await Until(async () => await Run($"!!{Button}") == "true")) return "there is no such button";
      await Task.Delay(1000);   // what the page asks while it is drawn has its answer by then
      await Run($"asked='';{Button}.click()");
      if (!await Choose("Choose a model", path)) return "the file window did not close";
      await Wait(120, async () => await Run("asked") != "\"\"");
      await Run("modal.close()");
      return await Text("asked");
    }
    var rows = 0;
    async Task Send(string text) {
      rows = int.Parse(await Run("rows.length"));
      await Run($"q.value={JsonSerializer.Serialize(text)};q.dispatchEvent(new Event('input',{{bubbles:true}}));seen.length=0;words=0;sent=performance.now();go.click()");
    }
    async Task<string> Done() {
      if (!await Wait(180, async () => await Run($"rows.length>{rows}&&rows.at(-1)[2]!==null&&!busy") == "true")) return "NO ANSWER after 3 minutes; the page says: " + await Text("notice.textContent+' / '+statusText.textContent");
      return await Text("rows.at(-1)[2]");
    }
    async Task Times(string what) => Console.WriteLine($"  time  {what}: {await Text("seen.join(' ms, ')")} ms, done after {await Run("Math.round(performance.now()-sent)")} ms, {await Text("rows.at(-1)[8]||''")}");
    // Whether words come and the answer is not over yet.
    async Task<bool> Writing() { await Wait(120, async () => await Run($"words>5||rows.length>{rows}&&rows.at(-1)[2]!==null&&!busy") == "true"); return await Run("words>5&&busy") == "true"; }
    // Whether a long answer is being written. If not, that is one point, and what depends on it is not checked.
    async Task<bool> Writes(string when) {
      foreach (var question in Long) {
        await Send(question);
        if (await Writing()) { Is(true, when + ": a long answer comes step by step"); return true; }
        Console.WriteLine($"  info  {when}: this answer ended early: {await Done()}");
      }
      Is(false, when + ": NO LONG ANSWER CAME, so nothing about a running answer was checked here");
      return false;
    }

    var said = await Take(foreign);
    Is(said.StartsWith("ok "), "the checked model of another user can be chosen", said);
    await Send("Hello from the Kranichsegel");
    said = await Done();
    Is(said.Contains("could not be opened for its protected place") && Engines().Length == 0, "but not opened, because this user may not change its rights. It says so, and starts nothing", said);
    said = await Take(model);
    Is(said.StartsWith("ok "), "the same model of this user is chosen in the file window", said);
    Is(await Until(async () => (await Text("statusText.textContent")).StartsWith("Qwen3-0.6B-Q8_0 ")), "the line below the message box names it", await Text("statusText.textContent"));

    await Send("What is the capital of France? Answer in one word.");
    said = await Done();
    Is(said.Contains("Paris"), "A TYPED QUESTION GETS A REAL ANSWER IN THE REAL WINDOW", said);
    Is((await Text("thread.textContent")).Contains(said.Trim()), "and it is drawn");
    await Times("first answer");
    var first = Engines();
    void Stays(string when) {
      var now = Engines();
      Is(now.Length == 1 && first.Length == 1 && now[0].Id == first[0].Id && Boxed(now[0].Id) == 1, when + ": the same engine is still loaded, in the container", string.Join(", ", now.Select(e => $"{e.Id}: {Boxed(e.Id)}")));
      Is(Rights(model).Contains("S-1-15-2-") && File.Exists(Record(paths)), when + ": its model is open for it, and that is on record");
    }
    Stays("after an answer");
    await Send("My favourite number is 4711. Please remember it.");
    await Done(); await Times("second answer");
    await Send("Which number is my favourite? Answer with the number only.");
    said = await Done();
    Is(said.Contains("4711"), "a question uses the one before", said);
    await Times("third answer");
    Shot("answered");

    // Files in a message. That they are read and reach the model are points; what the small model makes of them is only shown.
    async Task NewChat(string name) { await Run("newChat()"); Is(await Until(async () => await Run("rows.length") == "0"), name); }
    foreach (var (file, question, number, told) in new[] { ("mixed.pdf", "What is the rent in euros a month? Answer with the number only.", "1,250", "The rent is 1,250 euros a month"), ("receipt.png", "What is the receipt number? Answer with the number only.", "60417", "Receipt number") }) {
      await NewChat(file + ": a new chat");
      await Run("post('stage',{tokens:[]})");
      Is(await Choose("Attach files", Path.Combine(AppContext.BaseDirectory, "files", file)) && await Wait(130, async () => await Run("staged.length") == "1"), file + ": it is read and lies at the message", await Text("attachbar.textContent+' '+notice.textContent"));
      if (await Run("staged.length") != "1") { await Run("clearDraft()"); continue; }
      await Send(question);
      said = await Done();
      Is(said.Length > 0 && !said.Contains("NO ANSWER") && !said.Contains("Could not finish"), file + ": A QUESTION ABOUT A FILE GETS AN ANSWER OF THE REAL MODEL");
      var got = Extract(paths);
      Is(got.Contains(told), file + ": the model was given its text", got.Length + " characters");
      Console.WriteLine($"  info  {file}: the model got\n{got}\n  info  {file}: it was asked: {question}\n  info  {file}: the answer, with the remarks of the app below it\n{said}");
      Console.WriteLine($"  info  {file}: {(said.Replace(".", ",").Contains(number) || said.Contains(number.Replace(",", "")) ? "the number is right" : "the number is wrong or missing, as answers of this small model can be")}");
      await Times(file);
      Shot(Path.GetFileNameWithoutExtension(file));
    }
    Stays("after files");
    await NewChat("a new chat without files");

    if (await Writes("Stop")) {
      Shot("answering");
      var engines = Engines();
      Is(engines.Length == 1 && Boxed(engines[0].Id) == 1 && Boxed(Process.GetCurrentProcess().Id) == 0, "ONE ENGINE RUNS, IN THE CONTAINER, and this window outside of it", string.Join(", ", engines.Select(e => $"{e.Id}: {Boxed(e.Id)}")));
      Is(Rights(model).Contains("S-1-15-2-") && Rights(model) != before && File.Exists(Record(paths)), "meanwhile the container may read the model, and that is on record");
      var clock = Stopwatch.StartNew();
      Is(await Run("window.stopped=performance.now();window.running=busy;go.click();running") == "true", "it was still being written when Stop was pressed");
      said = await Done();
      Console.WriteLine($"  time  Stop: the page is ready again after {await Run("Math.round(performance.now()-stopped)")} ms");
      Is(said.Contains(Cut) && said.Length > Cut.Length + 5 && clock.ElapsedMilliseconds < 3000, "Stop keeps what was written and marks it", $"{said.Length} characters, {clock.ElapsedMilliseconds} ms");
      Shot("stopped");
      Stays("after Stop");
    }

    if (await Writes("sleep")) {
      var clock = Stopwatch.StartNew();
      SendMessageW(window.Handle, 0x218, 4, 0);   // as Windows does it
      Console.WriteLine($"  time  ready for sleep after {clock.ElapsedMilliseconds} ms");
      left("before the PC sleeps");
      said = await Done();
      Is(said.Contains(Cut), "the half answer is there and marked", $"{said.Length} characters");
    }

    if (await Writes("crash")) {
      window.Crash();
      Is(await Wait(30, async () => await Run($"rows.length>{rows}&&rows.at(-1)[2]!==null&&rows.at(-1)[2].includes('{Cut}')") == "true"), "the service is killed during it: the half answer is there and marked", await Text("notice.textContent"));
      left("after a crash of the service");
    }

    const string Word = "Zimtsternhaufen";
    await Run("newChat('',true)");
    Is(await Until(async () => await Run("rows.length===0&&thread.parentElement.textContent.includes('Temporary chat')") == "true"), "a temporary chat");
    await Send($"The secret word is {Word}. Write three sentences about the word {Word}.");
    Is(await Writing(), "its answer comes");
    Shot("temporary");
    void Nowhere(string when) { var (found, closed) = Search(paths.Root, Word); Is(found.Length == 0, when + ": its words are in no file of the app", string.Join(", ", found)); Console.WriteLine($"  info  not readable while open: {string.Join(", ", closed)}"); }
    Nowhere("during the answer");
    said = await Done();
    Console.WriteLine($"  info  the model wrote {(said.Contains(Word) ? "the word, too" : "without the word")}: {said}");
    Nowhere("after the answer");
    await Run($"q.value='{Word}, typed and not sent';q.dispatchEvent(new Event('input',{{bubbles:true}}))");
    await Task.Delay(2500);
    Nowhere("typed and not sent");
    Is(Search(paths.Root, "Kranichsegel").With.Any(f => f.EndsWith("history.db")), "the same search finds a word of an ordinary chat");
    await Run("newChat()");
    Is(await Until(async () => await Run($"rows.length===0&&!all.some(r=>r[1]==='Temporary chat')") == "true"), "it is left");
    left("the temporary chat is left");
    Nowhere("left");
    half = await Writes("the window is closed");
  }

  /// What the model was given of the files of the last message, as the service has written it down.
  static string Extract(Paths paths) {
    using var p = Process.Start(With(Net48.Start(paths.Python, "-I", "-B", "-X", "utf8", "-c", "import sqlite3,sys;print((sqlite3.connect(sys.argv[1],timeout=20).execute('select extract from turns order by id desc limit 1').fetchone() or [''])[0] or '')", Path.Combine(paths.Data, "history.db"))))!;
    var said = p.StandardOutput.ReadToEnd(); p.WaitForExit();
    return said.Trim();
  }

  /// The program itself, with keys as from a keyboard. Then it is ended by force during an answer, as in Task Manager.
  static void TheProgram(Paths paths, string app, string model, string pictures, Action<string> left) {
    Console.WriteLine("the program itself");
    string[] Last() {
      var start = With(Net48.Start(paths.Python, "-I", "-B", "-X", "utf8", "-c", "import json,sqlite3,sys;print(json.dumps([t or '' for t in sqlite3.connect(sys.argv[1],timeout=20).execute('select question,response,partial from turns order by id desc limit 1').fetchone() or ['']*3]))", Path.Combine(paths.Data, "history.db")));
      using var p = Process.Start(start)!;
      var said = p.StandardOutput.ReadToEnd(); p.WaitForExit();
      return JsonSerializer.Deserialize<string[]>(said)!;
    }
    Process Open() {
      var lines = LogLines(paths.LogFile).Length;
      var start = new ProcessStartInfo(Path.Combine(app, "DENBOX AI.exe")) { UseShellExecute = false }; start.Environment["DENBOX_DATA"] = paths.Root;
      var p = Process.Start(start)!;
      Is(Within(60, () => LogLines(paths.LogFile).Skip(lines).Any(l => l.EndsWith("page has the chats"))), "it opens and has the chats");
      Thread.Sleep(1000); p.Refresh(); SetForegroundWindow(p.MainWindowHandle); Thread.Sleep(500);
      return p;
    }
    void Type(string text) { SendKeys.SendWait(text); Thread.Sleep(300); SendKeys.SendWait("{ENTER}"); }

    string? asked;
    using (var one = Open()) {
      Is(GetForegroundWindow() == (nint)one.MainWindowHandle, "it is in front");
      Type("What is the capital of Italy? Answer in one word.");
      Is(Within(120, () => Last() is [var q, var a, _] && q.Contains("Italy") && a != "") && !Last()[1].Contains("Could not finish"), "a question typed with keys gets an answer", Last()[1]);
      Console.WriteLine($"  info  the answer is {(Last()[1].Contains("Rome") ? "right" : "wrong, as answers of this small model often are")}");
      Photo(one.MainWindowHandle, Path.Combine(pictures, "program.png"));
      asked = Long.FirstOrDefault(question => {
        Type(question);
        Within(120, () => Last() is [var q, var a, var part] && q == question && (a != "" || part.Length > 40));
        return Last() is [var now, "", var some] && now == question && some.Length > 40;
      });
      Is(asked != null, asked != null ? "a long answer is on its way, and half of it is saved" : "NO LONG ANSWER CAME, so the end by force during an answer was not checked");
      one.Kill();   // this one process only
      one.WaitForExit();
    }
    Is(Within(20, () => Engines().Length == 0), "ended by force during it: no engine is left");
    if (asked != null) Is(Rights(model).Contains("S-1-15-2-") && File.Exists(Record(paths)), "the rights are still changed, and that is on record");
    using var two = Open();
    left("started again");
    if (asked != null) Is(Last() is [var last, var kept, ""] && last == asked && kept.Contains(Cut) && kept.Length > Cut.Length + 40, "the half answer is there and marked", Last()[1].Length + " characters");
    two.CloseMainWindow();
    Is(two.WaitForExit(15000) && two.ExitCode == 0, "it closes in order");
  }
}
