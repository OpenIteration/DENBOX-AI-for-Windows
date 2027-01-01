using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;

namespace Denbox.Tests;

/// Checks the parts of the host against the shared cases, the real service, and the real WebView2.   Checks.exe <app folder> <cases.json>
static partial class Checks {
  static int bad;
  static void Is(bool ok, string name, object? got = null) { Console.WriteLine($"  {(ok ? "ok  " : "FAIL")}  {name}  {got}"); if (!ok) bad++; }
  static string Me => Process.GetCurrentProcess().MainModule!.FileName;
  /// What the program says is read; with `input` it can also be told something.
  static ProcessStartInfo With(ProcessStartInfo start, bool input = false) { start.RedirectStandardOutput = start.CreateNoWindow = true; start.RedirectStandardInput = input; start.StandardOutputEncoding = Encoding.UTF8; return start; }
  static string Outcome(Action what) { try { what(); return "ok"; } catch (Fault e) { return e.Code; } }

  [STAThread]
  static int Main(string[] a) {
    Application.EnableVisualStyles();   // first, as in host/Program.cs
    Console.OutputEncoding = Encoding.UTF8;
    var folder = Path.Combine(Path.GetTempPath(), "denbox tést " + Guid.NewGuid().ToString("N")[..8]);
    if (a.Length == 0) { File.WriteAllText("opened.txt", "without a switch"); return 0; }   // it plays PerfLimiter, see Files()
    if (a[0] == "--pages") return PagesWindow.Run(Environment.GetEnvironmentVariable("DENBOX_BROWSER_TEST"));   // the browser window, which may open pages of this PC only here
    if (a[0] == "--hold") return Hold(a[1], a[2]);
    if (a[0] == "--answer") return Answer(a[1], a[2], a[3], a[4]);
    if (a[0] is "--desk" or "--live") return RealTasks(a[1], a[2], a[3], a[0] == "--live");
    if (a[0] == "--download") return Fetch(a[1], a[2], a[3], a[4]);
    if (a[0] == "--installer") {   // only what the installer relies on, for installer/check.ps1
      Uninstalling(Path.Combine(folder, "uninstalling"));
      Fit(Path.GetFullPath(a[1]), Path.Combine(folder, "fit"));
      return bad == 0 ? 0 : 1;
    }
    Environment.SetEnvironmentVariable("DENBOX_NO_NET", "1");   // these checks send messages without a model, and no message may download one here
    using var cases = JsonDocument.Parse(File.ReadAllText(a[1]));
    var paths = new Paths(Path.GetFullPath(a[0]), folder);
    var log = new Log(paths.LogFile);
    Shared(cases.RootElement);
    Silence(cases.RootElement.GetProperty("watch"));
    Addresses();
    PageRules();
    Task.Run(PageGate).GetAwaiter().GetResult();   // away from the thread for windows
    Older();
    Runtime();
    CRuntime(paths, Path.Combine(folder, "c"), log);
    Crashes(paths);
    Copies(Path.Combine(folder, "copies"));
    LongLines();
    PageProgram(Path.Combine(folder, "pages"));
    Tab(Path.GetFullPath(a[0]), Path.Combine(folder, "tab"));   // before Trips(), after which Windows' .NET puts a mark before the first words for a program
    Trips(cases.RootElement.GetProperty("trips"), paths, log);
    Flood(new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "flood")));
    Killed(a[0], Path.Combine(folder, "killed"));
    Uninstalling(Path.Combine(folder, "uninstalling"));
    Fit(Path.GetFullPath(a[0]), Path.Combine(folder, "fit"));
    Window("the real window", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "window")), Attack);
    OneCopy.Open = true;   // as on a disk without rights; a real one was not tried
    Window("a folder that is open to others", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "open")), async (window, _) =>
      Is(await Loaded(window) && await Until(async () => (await window.View.CoreWebView2.ExecuteScriptAsync("notice.textContent")).Contains("may be able to open your chats")), "the person is told"));
    OneCopy.Open = false;
    // These use UI Automation, which settles how a program draws if it had no window until then. In the app a window always comes first, so here, too; and the other scalings come after them.
    Task.Run(Comp).GetAwaiter().GetResult();   // away from the thread for windows
    Task.Run(() => Notepad(Path.Combine(folder, "notepad"))).GetAwaiter().GetResult();
    Task.Run(Calculator).GetAwaiter().GetResult();
    Window("other scalings", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "scales")), Scales);
    Window("the keys", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "keys")), KeyPresses);
    Window("what the page shows on Windows", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "shown")), AsShown);
    MainWindow.Windows = () => new Pretend();
    Window("Computer use in the window", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "comp")), Panel);
    MainWindow.Windows = () => new DesktopTarget();
    Window("a foreign page in the window", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "foreign")), Foreign);
    Window("the line about an answer", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "replies")), Replies);
    Window("a service that crashes", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "crash")), Crash, fails: true);
    Window("a service that stands still", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "hang")), Hang);
    Window("a page that crashes", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "page")), PageCrash);
    Window("a service of another version", Older(Path.GetFullPath(a[0]), Path.Combine(folder, "older")), async (_, _) => Is(await CloseBox(), "is refused in a message"), fails: true);
    Is(!File.ReadAllText(Path.Combine(folder, "older", "data", "host.log")).Contains("started again"), "and at once, without trying it again");
    Window("the file windows", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "files")), Files);
    var chat = new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "chat"));
    var texts = Fill(chat);
    Window("documents and the 3D workspace", new Paths(Path.GetFullPath(a[0]), Path.Combine(folder, "making")), Making);
    Window("a chat with hostile text", chat, (window, _) => Hostile(window, texts));
    Window("the page of the DENBOX engine", chat, OwnEngine);
    Window("the same page after a new start", chat, async (window, _) => {
      if (!await Loaded(window)) return;
      await window.View.CoreWebView2.ExecuteScriptAsync("settings('DENBOX engine')");
      Is(await Until(async () => await window.View.CoreWebView2.ExecuteScriptAsync(Allowed("true")) == "true"), "the switch that was set is still on, and no other is there");
    });
    Is(!Directory.EnumerateDirectories(folder, "models", SearchOption.AllDirectories).Any(), "no check has begun to download a model");
    Is(Freed(folder), "every file is let go in the end");
    Console.WriteLine(bad == 0 ? "All host checks passed" : $"{bad} host check(s) failed");
    return bad == 0 ? 0 : 1;
  }

  static void Shared(JsonElement cases) {
    Console.WriteLine("shared cases");
    var contract = new Contract();
    foreach (var (kind, field) in new[] { ("page", "text"), ("answer", "line") }) {
      var n = 0;
      foreach (var c in cases.GetProperty(kind).EnumerateArray()) {
        var text = c.GetProperty(field).GetString()!.Replace("%PAD%", new string('a', c.TryGetProperty("pad", out var p) ? p.GetInt32() : 0));
        var got = Outcome(() => { if (kind == "page") contract.Page(text); else contract.Answer(Encoding.UTF8.GetBytes(text)); });
        var want = c.GetProperty("expect").GetString();
        if (got != want) Is(false, $"{kind}: {c.GetProperty("name")}", $"{got}, expected {want}");
        n++;
      }
      Is(n > 5, $"{kind}: {n} cases read");
    }
  }

  /// When a silent service is asked, spoken of and ended. tests/test_replies.py plays the same cases with its copy of the rules.
  static void Silence(JsonElement cases) {
    Console.WriteLine("a service that is silent");
    foreach (var c in cases.EnumerateArray()) {
      var watch = new Watch();
      var wrong = "";
      foreach (var l in c.GetProperty("looks").EnumerateArray()) {
        var got = watch.Next(l[0].GetInt64(), l[1].GetInt64(), [.. l[2].EnumerateArray().Select(a => a.GetString()!)], l[3].GetBoolean()).ToString().ToLowerInvariant();
        if (got != l[4].GetString() && wrong == "") wrong = $"at {l[0]}: {got}, expected {l[4]}";
      }
      Is(wrong == "", c.GetProperty("name").GetString()!, wrong);
    }
  }

  /// A service that stands still is ended by the window and comes back with its chats, and what was typed stays. Its program is stopped with the debugging interface of Windows.
  static async Task Hang(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    await Run("window.testBack=0;window.testWas=receive;receive=v=>{if(v.rooms)testBack++;testWas(v)};q.value='typed before it hangs';q.dispatchEvent(new Event('input',{bubbles:true}))");
    await Task.Delay(1500);
    await Run("testBack=0");
    using (var p = Process.GetProcessById(window.ServiceId)) Is(NtSuspendProcess(p.Handle) == 0, "the service stands still");
    await Run("webkit.messageHandlers.bridge.postMessage('{\"action\":\"stop\"}')");
    var until = Net48.Now + 60_000;
    while (await Run("testBack>0") != "true" && Net48.Now < until) await Task.Delay(500);
    Is(await Run("testBack>0") == "true", "it was ended and started again, and the chats are there");
    Is(await Run("q.value") == "\"typed before it hangs\"", "the typed text stays", await Run("q.value"));
  }


  static void Addresses() {
    Console.WriteLine("addresses");
    foreach (var s in new[] { Policy.Page, Policy.Page + "#part" }) Is(Policy.IsPage(s), s);
    foreach (var s in new[] { null, "", "https://example.com/", "https://app.denbox.example/", "https://app.denbox.example/index.html?x", "https://app.denbox.example.evil.example/index.html",
      "https://app.denbox.example@evil.example/index.html", "http://app.denbox.example/index.html", "https://app.denbox.example:444/index.html", "file:///C:/index.html", "javascript:alert(1)", "data:text/html,x" })
      Is(!Policy.IsPage(s), "not the page: " + s);
    Is(Policy.Frame("data:text/html,x") && Policy.Frame("about:srcdoc"), "previews may open in a frame");
    foreach (var s in new[] { "https://example.com/", Policy.Page, "file:///C:/", "about:settings" }) Is(!Policy.Frame(s), "no frame: " + s);
    Is(Policy.Resource("data:font/woff2;base64," + new string('A', 200000)), "a long font inside the page");
    foreach (var s in new[] { "http://app.denbox.example/x", "https://example.com/x", "https://app.denbox.example:8443/x", "file:///C:/x", "ws://127.0.0.1/" }) Is(!Policy.Resource(s), "no file from: " + s);
    Is(Policy.Resource("https://app.denbox.example/page.js"), "the page's own files");
    foreach (var s in new[] { "https://www.python.org/downloads/", "http://example.com/a?b=c#d", "https://example.com:443/" }) Is(Policy.Link(s), "a source to open: " + s);
    foreach (var s in new[] { null, "", "example.com", "file:///C:/Windows/notepad.exe", "C:\\Windows\\notepad.exe", "\\\\server\\share\\a.exe", "javascript:alert(1)", "ms-settings:", "https://a:b@example.com/", "https://example.com:8443/", "http://127.0.0.1/", "http://localhost/", "https://[::1]/",
      "https://example.com/\" --x", "https://example.com/\r\nx", " https://example.com/\t", "https://example.com/" + new string('a', 2000) }) Is(!Policy.Link(s), "never opened: " + (s is { Length: > 60 } ? "a very long one" : s));
  }

  /// The parts of host/Net48.cs that newer .NET brings itself.
  static void Older() {
    Console.WriteLine("what .NET Framework lacks");
    foreach (var (given, want) in new[] { ("a b", "\"a b\""), ("", "\"\""), ("C:\\x y\\", "\"C:\\x y\\\\\""), ("a\"b", "\"a\\\"b\""), ("a\\\"b", "\"a\\\\\\\"b\""), ("a\\b", "\"a\\b\"") }) Is(Net48.Quoted(given) == want, "quoted: " + given, Net48.Quoted(given));
    foreach (var s in new[] { @"C:\x", "d:/x", @"\\server\share" }) Is(Net48.Full(s), "a whole path: " + s);
    foreach (var s in new[] { null, "", "x", @"\x", "C:x", @"\\" }) Is(!Net48.Full(s), "not a whole path: " + s);
    Is(Net48.Hex([]) == "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855", "the hash of nothing");
  }

  /// What Reports.cs asks of Windows holds in a program that is started from here, too, and a crash there ends it at once.
  /// Whether Windows would have made a report without that is not shown here: this machine may have its reports switched off.
  static void Crashes(Paths paths) {
    Console.WriteLine("crash reports of Windows");
    (int, string) Python(string text) {
      using var p = Process.Start(new ProcessStartInfo(paths.Python, $"-I -B -c \"{text}\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true })!;
      var said = p.StandardOutput.ReadToEndAsync();
      if (!p.WaitForExit(30000)) { p.Kill(); return (0, "did not end"); }
      return (p.ExitCode, said.Result.Trim());
    }
    const string start = "import ctypes; k = ctypes.windll.kernel32; ";
    Console.WriteLine($"  info  before: {Python(start + "print(k.GetErrorMode() & 3)").Item2}");
    Reports.Off();
    var (_, mode) = Python(start + "print(k.GetErrorMode() & 3)");
    Is((Reports.GetErrorMode() & 3) == 3 && mode == "3", "the setting holds here and in the programs started from here", mode);
    var clock = Stopwatch.StartNew();
    var (code, said) = Python(start + "k.CreateThread(None, ctypes.c_size_t(0), ctypes.cast(k.DebugBreak, ctypes.c_void_p), None, 0, None); k.Sleep(60000)");
    Is((uint)code == 0x80000003, "a crash there ends it at once", $"code {code:X8}, {clock.ElapsedMilliseconds} ms {said}");
  }

  /// With and without Microsoft's C++ runtime, in made-up folders. Nothing in Windows is touched.
  static void CRuntime(Paths paths, string folder, Log log) {
    Console.WriteLine("the Visual C++ runtime");
    var python = Path.GetDirectoryName(paths.Python)!; var windows = Environment.SystemDirectory;
    var empty = Directory.CreateDirectory(Path.Combine(folder, "empty")).FullName; var other = Directory.CreateDirectory(Path.Combine(folder, "other")).FullName;
    var brought = Directory.GetFiles(Path.GetDirectoryName(python)!, "*.dll", SearchOption.AllDirectories).Where(f => new[] { "vcruntime", "msvcp", "concrt", "vccorlib", "vcomp", "vcamp" }.Any(n => Path.GetFileName(f).StartsWith(n, StringComparison.OrdinalIgnoreCase))).ToArray();
    Is(brought.Length == 0, "Python brings no file of Microsoft's C++ runtime", string.Join(", ", brought));
    var (wrong, _, from) = VisualC.Look(python, windows);
    Is(wrong == null && from.StartsWith("in Windows, 14."), "the one of this Windows is found and new enough", wrong ?? from);
    Is(VisualC.Look(python, empty) is ("vcruntime140.dll missing", false, _), "it is missing where Windows does not have it");
    foreach (var name in new[] { "vcruntime140.dll", "vcruntime140_1.dll" }) File.WriteAllText(Path.Combine(other, name), "no version");
    Is(VisualC.Look(empty, other).Old, "a file without a good version is too old", VisualC.Look(empty, other).Wrong);
    // The message itself: "Try again" while it is still missing asks again, once the files are there it goes on; closing it ends the app.
    foreach (var (name, press, want) in new[] { ("try again", true, true), ("close", false, false) }) {
      var installed = Directory.CreateDirectory(Path.Combine(folder, name)).FullName; var asked = 0;
      using var done = new ManualResetEventSlim();
      var person = new Thread(() => {
        nint before = 0;
        for (var i = 0; i < 300 && !done.IsSet; i++, Thread.Sleep(100)) {
          var message = FindWindowW("#32770", "DENBOX AI");
          if (message == 0 || message == before) continue;
          before = message; asked++; Thread.Sleep(700);
          if (press && asked == 1) Photo(message, @"out\evidence\no-visual-c.png");
          if (press && asked == 2) foreach (var f in new[] { "vcruntime140.dll", "vcruntime140_1.dll" }) File.Copy(Path.Combine(windows, f), Path.Combine(installed, f));   // as Microsoft's installer would
          PostMessageW(message, press ? 0x466u : 0x10u, press ? 100 : 0, 0);   // TDM_CLICK_BUTTON with the first own button, or WM_CLOSE
        }
      });
      person.Start();
      var ready = VisualC.Ready(log, python, installed);
      done.Set(); person.Join();
      Is(ready == want && asked == (press ? 2 : 1), $"the message, {name}", $"asked {asked} times, goes on: {ready}");
    }
  }

  static void Photo(nint window, string file) {
    if (!GetWindowRect(window, out var b)) return;
    using var image = new Bitmap(b.Width - b.X, b.Height - b.Y);
    using (var g = Graphics.FromImage(image)) g.CopyFromScreen(b.X, b.Y, 0, 0, image.Size);
    Directory.CreateDirectory(Path.GetDirectoryName(file)!); image.Save(file);
  }

  static void Runtime() {
    Console.WriteLine("WebView2");
    Is(WebView.Enough(WebView.Version()), "is there and new enough", WebView.Version());
    foreach (var s in new[] { null, "109.0.1518.140", "122.0.2365.45" }) Is(!WebView.Enough(s), "not enough: " + (s ?? "missing"));
    foreach (var s in new[] { "122.0.2365.46", "1000.0.1.1" }) Is(WebView.Enough(s), "enough: " + s);
  }

  static void Copies(string folder) {
    Console.WriteLine("one copy at a time");
    using (var first = new OneCopy(folder)) {
      Is(first.Take(0) == Start.First, "the first may work");
      var rules = new DirectoryInfo(folder).GetAccessControl().GetAccessRules(true, true, typeof(System.Security.Principal.SecurityIdentifier)).Cast<System.Security.AccessControl.FileSystemAccessRule>().ToArray();
      using var me = System.Security.Principal.WindowsIdentity.GetCurrent();
      var who = rules.Select(r => r.IdentityReference.Value).Distinct().OrderBy(s => s).ToArray();
      Is(who.SequenceEqual(new[] { me.User!.Value, "S-1-5-18", "S-1-5-32-544" }.Distinct().OrderBy(s => s)) && !rules.Any(r => r.IsInherited), "its folder is open to its owner, Windows and administrators only", string.Join(", ", who));
      var chats = Path.Combine(folder, "data", "history.db");
      File.WriteAllText(chats, "");
      var data = new DirectoryInfo(Path.GetDirectoryName(chats)!);
      var wide = data.GetAccessControl();
      wide.AddAccessRule(new(new System.Security.Principal.SecurityIdentifier("S-1-5-32-545"), System.Security.AccessControl.FileSystemRights.Read, System.Security.AccessControl.InheritanceFlags.ObjectInherit, 0, 0));
      data.SetAccessControl(wide);
      bool Others() => new FileInfo(chats).GetAccessControl().GetAccessRules(true, true, typeof(System.Security.Principal.SecurityIdentifier)).Cast<System.Security.AccessControl.FileSystemAccessRule>().Any(r => r.IdentityReference.Value == "S-1-5-32-545");
      Is(Others(), "the test opens the chats to all users");
      using var second = new OneCopy(folder);
      Is(!Others() && !OneCopy.Open, "the next start closes them again");
      Is(OneCopy.Keeps(folder) && !OneCopy.Keeps(@"\\.\no such disk\x"), "this disk keeps rights, and one that does not answer counts as one that keeps none");
      Is(second.Take(1) == Start.Silent, "a second one is not let in while the first does not answer");
      using var other = new OneCopy(folder + " 2");
      Is(other.Take(0) == Start.First, "another folder is free");
    }
    using (var next = new OneCopy(folder)) Is(next.Take(0) == Start.First, "free again after the first has ended");
    // Windows asks every window whether it may end. Another program says no, so all stay open.
    using var one = new OneCopy(folder);
    using var form = new Form { ShowInTaskbar = false };
    form.Shown += async (_, _) => {
      one.Take(0);
      one.Listen(form, new Log(Path.Combine(folder, "host.log")));
      SendMessageW(form.Handle, 0x11, 0, 0);   // WM_QUERYENDSESSION
      SendMessageW(form.Handle, 0x16, 0, 0);   // WM_ENDSESSION: it does not end
      Is(await Task.Run(() => { using var again = new OneCopy(folder); return again.Take(5); }) == Start.Shown, "after a shutdown that somebody else has stopped, a second start is still heard");
      form.Close();
    };
    Application.Run(form);
  }

  static void LongLines() {
    Console.WriteLine("lines");
    var lines = new Lines(new MemoryStream(Encoding.UTF8.GetBytes("one\n\n" + new string('x', 70000) + "\nend\nhalf")), 80000);
    Is(lines.Next()!.Length == 3 && lines.Next()!.Length == 0 && lines.Next()!.Length == 70000 && lines.Next()!.Length == 3, "are cut at the line end");
    Is(lines.Next() == null, "half a line of a service that stopped is no message");
    Is(Outcome(() => new Lines(new MemoryStream(new byte[200000]), 100000).Next()) == "too_large", "an endless line is refused");
  }

  /// WebView2 ends its programs a moment after the window is closed.
  static bool Freed(string folder) {
    for (var i = 0; ; i++) {
      try {
        // Knowledge keeps its copies as files that may only be read, and Windows deletes no such file. A file that is still open is not let go by this.
        foreach (var file in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories)) if ((File.GetAttributes(file) & FileAttributes.ReadOnly) != 0) File.SetAttributes(file, FileAttributes.Normal);
        Directory.Delete(folder, true); return true;
      }
      catch (Exception e) when (e is IOException or UnauthorizedAccessException) { if (i == 100) { Console.WriteLine("  info  " + e.Message); return false; } Thread.Sleep(100); }
    }
  }

  static bool Gone(int id) { try { using var p = Process.GetProcessById(id); return p.WaitForExit(8000); } catch (ArgumentException) { return true; } }

  /// Every shared trip through the real service: the request the host builds, and what the page gets back.
  static void Trips(JsonElement trips, Paths paths, Log log) {
    Console.WriteLine("the real service");
    Console.InputEncoding = Encoding.UTF8;   // as on a Windows that uses UTF-8 everywhere, see Net48.NoMark
    var contract = new Contract();
    var service = new Service(paths, contract, log);
    var got = new System.Collections.Concurrent.BlockingCollection<JsonElement[]>();
    string? ended = null;
    service.Pages += got.Add; service.Ended += why => ended = why;
    service.Start();
    var number = 0L;
    foreach (var trip in trips.EnumerateArray()) {
      var name = trip.GetProperty("name").GetString()!;
      var (action, _, body) = contract.Page(trip.GetProperty("page").GetString()!);
      using var want = JsonDocument.Parse(trip.GetProperty("request").GetString()!);
      using var built = JsonDocument.Parse(contract.Request(++number, body));
      Is(JsonElement.DeepEquals(want.RootElement, built.RootElement), name + ": the request");
      using var answer = JsonDocument.Parse(trip.GetProperty("answer").GetString()!);
      var pages = answer.RootElement.GetProperty("pages").EnumerateArray().ToArray();
      service.Send(action, body);
      if (pages.Length == 0) continue;
      Is(got.TryTake(out var back, 20000) && back.Length == pages.Length && back.Zip(pages, JsonElement.DeepEquals).All(same => same), name + ": the answer");
    }
    using (var near = JsonDocument.Parse(contract.Added(contract.Page("{\"action\":\"ask\",\"q\":\"x\"}").Body, "apps", ["notepad", "Notepad", ""]).GetRawText()))
      Is(near.RootElement.GetProperty("q").GetString() == "x" && near.RootElement.GetProperty("apps").EnumerateArray().Select(x => x.GetString()).SequenceEqual(new[] { "notepad", "Notepad", "" }), "a question takes along which programs are open");
    var id = service.Id;
    var clock = Stopwatch.StartNew();
    service.Dispose();
    Is(Gone(id) && clock.ElapsedMilliseconds < 5000 && ended == null, "ends in order", clock.ElapsedMilliseconds + " ms");
  }

  /// More searches than may wait, sent at once. The newest is always answered, nothing else is lost, and the service goes on.
  static void Flood(Paths paths) {
    Console.WriteLine("a flood of searches");
    var contract = new Contract();
    using var service = new Service(paths, contract, new Log(paths.LogFile));
    var got = new System.Collections.Concurrent.BlockingCollection<JsonElement[]>();
    string? ended = null;
    service.Pages += got.Add; service.Ended += why => ended = why;
    service.Start();
    void Send(string page) { var (action, _, body) = contract.Page(page); service.Send(action, body); }
    int sent = 0, busy = 0;
    for (var i = 1; i <= 2000; i++) try { Send($"{{\"action\":\"find\",\"term\":\"zebra\",\"request\":{i},\"archive\":false}}"); sent = i; } catch (Fault e) when (e.Code == "busy") { busy++; }
    Is(busy > 0, "too many at once are refused", busy);
    var last = 0;
    while (last != sent && got.TryTake(out var pages, 20000)) last = pages[0].GetProperty("request").GetInt32();
    Is(last == sent, "the newest accepted search is answered", last);
    Send("{\"action\":\"load\"}");
    Is(got.TryTake(out var load, 20000) && load[0].TryGetProperty("rooms", out var rooms) && rooms.GetArrayLength() == 1 && ended == null, "still works afterwards", ended);
  }

  /// A second copy of this program stands for the host. It is killed, and the service must be gone.
  static void Killed(string app, string root) {
    Console.WriteLine("a killed host");
    using var host = Process.Start(With(Net48.Start(Me, "--hold", app, root)))!;
    var ids = host.StandardOutput.ReadLine()!.Split(' ').Select(int.Parse).ToArray();
    Is(ids.Length == 3 && ids.All(id => !Process.GetProcessById(id).HasExited), "the service, a worker and the worker's own program run", string.Join(" ", ids));
    using (var waiting = new OneCopy(root)) Is(waiting.Take(0) == Start.Silent, "its folder is taken");
    Is(!OneCopy.Close(root, Path.GetFullPath(app), 1), "a copy without a window does not close, and the installer is told");
    var clock = Stopwatch.StartNew();
    host.Kill();   // this one process only, as Task Manager does
    Is(ids.All(Gone), "leaves none of them", clock.ElapsedMilliseconds + " ms");
    Is(OneCopy.Close(root, Path.GetFullPath(app), 5), "now the installer may go on");
    var never = root + " never used";
    Is(OneCopy.Close(never, Path.GetFullPath(app), 5) && !Directory.Exists(never), "and also where the app was never opened, which makes no folder");
    using var next = new OneCopy(root);
    Is(next.Take(2) == Start.First, "leaves its folder free");
    var paths = new Paths(Path.GetFullPath(app), root);
    var contract = new Contract();
    using var service = new Service(paths, contract, new Log(paths.LogFile));
    using var got = new ManualResetEventSlim();
    service.Pages += _ => got.Set();
    service.Start();
    var (action, _, body) = contract.Page("{\"action\":\"load\"}");
    service.Send(action, body);
    Is(got.Wait(20000), "a new start on the same folder works");
  }

  /// Without the files beside it, as inside a ZIP, the app names the way out.
  static void Fit(string app, string folder) {
    Console.WriteLine("the folder of the app");
    var empty = Directory.CreateDirectory(Path.Combine(folder, "alone")).FullName;
    Is(Program.Unfit(new Paths(empty, folder), empty) is { } why && why.Contains("Extract All"), "without its files it says so");
    Is(Program.Unfit(new Paths(app, folder), app) == null, "with them it goes on", Program.Unfit(new Paths(app, folder), app));
    // A made-up packed app, whose list names files that the start needs and some that it does not.
    foreach (var name in new[] { "runtime/python.exe", "service/denbox_service.py", "web/index.html", "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "System.Text.Json.dll", "upstream/store.py" }) {
      Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(empty, name))!);
      File.WriteAllText(Path.Combine(empty, name), "");
    }
    void List(params string[] names) => File.WriteAllLines(Path.Combine(empty, "SHA256SUMS.txt"), names.Select(name => new string('0', 64) + "  " + name));
    List("System.Text.Json.dll", "upstream/store.py", "engine/llama-server.exe", "licences/a.txt");
    Is(Program.Unfit(new Paths(empty, folder), empty) == null, "without an engine or a text of the list it goes on", Program.Unfit(new Paths(empty, folder), empty));
    foreach (var name in new[] { "System.Text.Json.dll", "upstream/store.py" }) {
      File.Delete(Path.Combine(empty, name));
      Is(Program.Unfit(new Paths(empty, folder), empty) is { } which && which.Contains("run the installer"), "without " + name + " it names the installer");
      File.WriteAllText(Path.Combine(empty, name), "");
    }
  }

  /// The uninstaller runs from the folder of the app while it asks whether the app is open. A copy of a 32-bit program of Windows, as the real one is, stands for it.
  static void Uninstalling(string folder) {
    Console.WriteLine("an uninstaller that asks");
    var app = Directory.CreateDirectory(Path.Combine(folder, "app")).FullName;
    Net48.NoMark();   // else a console in UTF-8 puts a mark into the pipe, and cmd takes it for the line it waits for
    foreach (var (name, closed) in new[] { ("unins000.exe", true), ("other.exe", false) }) {
      File.Copy(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.SystemX86), "cmd.exe"), Path.Combine(app, name));
      using var p = Process.Start(new ProcessStartInfo(Path.Combine(app, name), "/d /c set /p x=") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true })!;
      Thread.Sleep(500);
      Is(!p.HasExited && OneCopy.Close(Path.Combine(folder, "no data"), app + "\\", 1) == closed && !p.HasExited, closed ? "does not count as an open app" : "any other program there does", name);
      if (!p.HasExited) p.Kill(); p.WaitForExit(5000);
    }
  }

  static int Hold(string app, string root) {
    var paths = new Paths(Path.GetFullPath(app), root);
    using var one = new OneCopy(root);
    if (one.Take(0) != Start.First) return 1;
    var service = new Service(paths, new Contract(), new Log(paths.LogFile));
    service.Start();
    // Stands for a model program that starts another one itself.
    using var job = new Job();
    var script = "import subprocess,sys,time;sys.stdin.readline();p=subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(90)']);print(p.pid,flush=True);time.sleep(90)";
    using var worker = Process.Start(With(Net48.Start(paths.Python, "-I", "-B", "-c", script), input: true))!;
    job.Add(worker);
    worker.StandardInput.WriteLine();   // only now, so that its program is in the job, too
    Console.WriteLine($"{service.Id} {worker.Id} {worker.StandardOutput.ReadLine()}");
    Thread.Sleep(60000);
    GC.KeepAlive(service);
    return 0;
  }

  static void Window(string name, Paths paths, Func<MainWindow, List<string>, Task> check, bool fails = false) {
    Console.WriteLine(name);
    var refused = new List<string>();
    using var window = new MainWindow(paths, new Log(paths.LogFile));
    window.Refused += refused.Add;
    window.Shown += async (_, _) => {
      try { await check(window, refused); }
      catch (Exception e) { Is(false, "the window check ran", e.GetType().Name + ": " + e.Message); }
      window.Close();
    };
    Application.Run(window);
    Is(window.Failed == fails, fails ? "gives up in the end" : "closes without a failure");
  }

  static async Task<bool> Until(Func<Task<bool>> ready) { for (var i = 0; i < 150; i++) { if (await ready()) return true; await Task.Delay(100); } return false; }

  static async Task<bool> Loaded(MainWindow window) {
    // The app itself sets no time for this and says "Opening DENBOX AI…" meanwhile. On the rented machine WebView2 alone has needed more than 15 seconds, so a slow start is told, and one that hangs fails.
    var clock = Stopwatch.StartNew();
    var ok = false;
    while (!ok && clock.ElapsedMilliseconds < 90_000 && !window.Failed) {
      ok = window.View.CoreWebView2 is { } core && Policy.IsPage(core.Source) && await core.ExecuteScriptAsync("typeof all!='undefined'&&all.length>0") == "true";
      if (!ok) await Task.Delay(100);
    }
    if (!ok || clock.ElapsedMilliseconds > 10_000) {
      Console.WriteLine($"  info  the page needed {clock.ElapsedMilliseconds} ms; the log of this start:");
      using var file = new FileStream(window.LogFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
      using var reader = new StreamReader(file);
      var lines = (await reader.ReadToEndAsync()).TrimEnd().Split('\n');
      foreach (var line in lines.Skip(Math.Max(0, lines.Length - 8))) Console.WriteLine("        " + line.TrimEnd());
    }
    if (!ok) Is(false, "the page loads", $"at {window.View.CoreWebView2?.Source ?? "no page yet"}, gave up: {window.Failed}, without an answer: {window.Unanswered}, chats: {(window.View.CoreWebView2 is { } it ? await it.ExecuteScriptAsync("typeof all=='undefined'?'no script':all.length+' '+document.readyState") : "none")}");
    return ok;
  }

  /// What Windows says when the window comes to a screen with another scaling. This machine has one screen, so the test says it, and the page itself keeps the size
  /// that this screen gives it.
  static async Task Scales(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Is(AreDpiAwarenessContextsEqual(GetWindowDpiAwarenessContext(window.Handle), -4), "the window draws for each screen by itself, and Windows stretches nothing");   // PER_MONITOR_AWARE_V2
    Console.WriteLine($"  info  this screen: {Screen.PrimaryScreen.Bounds.Size}, {window.DeviceDpi * 100 / 96} %");
    foreach (var percent in new[] { 150, 200, 100 }) {
      var dots = 96 * percent / 100;
      var box = new Rectangle(10, 10, 910, 710);   // the right and the lower edge
      SendMessageW(window.Handle, 0x2E0, dots << 16 | dots, ref box);   // WM_DPICHANGED
      await Task.Delay(300);
      Is(window.DeviceDpi == dots && window.View.Size == window.ClientSize, percent + " %: the window takes it, and the page fills it", $"{window.DeviceDpi}, {window.Size}, {window.View.Size} of {window.ClientSize}");
      var most = Screen.FromHandle(window.Handle).WorkingArea.Size;
      // Windows Forms takes 2 off a size that does not fit on the screen from where the window stands.
      static bool Fits(int got, int wanted, int screen) => got == Math.Min(wanted, screen) || (wanted > screen - 2 && got == screen - 2);
      Is(Fits(window.MinimumSize.Width, 760 * percent / 100, most.Width) && Fits(window.MinimumSize.Height, 540 * percent / 100, most.Height), percent + " %: the smallest size goes along, and is never more than the screen", $"{window.MinimumSize} on {most}");
      Is(await window.View.CoreWebView2.ExecuteScriptAsync("innerWidth>300&&all.length>0") == "true", percent + " %: the page goes on");
    }
  }

  /// The keys that the page shows, pressed as on a keyboard, so that Windows and the browser part get them before the page does.
  /// What host/adapter.js and words.json change in the page, looked at in the real window.
  static async Task AsShown(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    async Task Comes(string script, string name) => Is(await Until(async () => await Run(script) == "true"), name, await Run("(modal.open?modal.innerText:notice.textContent).slice(0,600)"));
    await Run("window.made=document.createElement('div');made.className='assistant';thread.append(made);renderText(made,'[Python site](https://python.org) [mail](mailto:a@b.example) [paper](https://doi.org/10.1/x) [page](www.python.org/downloads) https://example.com/x\\n\\n```\\ncode\\n```')");
    const string Line = "Python site (https://python.org) mail (a@b.example) paper (https://doi.org/10.1/x) page (www.python.org/downloads) https://example.com/x";
    var line = await Run("made.querySelector('p').textContent");
    Is(line == JsonSerializer.Serialize(Line), "every address stands once behind the words of its link, also one without https://", line);
    await Comes("made.querySelectorAll('a[href]').length===0&&made.querySelector('a').title==='https://python.org'", "no link can be opened, and its address can be read on hovering");
    await Comes("(b=>!!b&&getComputedStyle(b).display==='none')(made.querySelector('[title=\"Open as a new file in Code\"]'))", "a code block does not offer the workspace for code");
    await Run("notice.textContent='';loadFile('Harbor-1.pdf',1,false)");
    await Comes("notice.textContent===''&&right.hidden", "a file of a chat is not opened by itself");
    await Run("loadFile('Harbor-1.pdf',1)");
    await Comes("notice.textContent.includes('cannot be opened on Windows yet')&&right.hidden", "and a press on it says that it cannot be opened here");
    await Comes("setupLook({key:'k',state:'INSTALLED',broken:true,message:'A part is missing.'}).text==='The AI model is on this PC, but it could not be tried. A part is missing.'", "a model that could not be tried has not failed its test");
    await Comes("(was=>{hubState={first:{key:'k',state:'DOWNLOADING',lost:'Hugging Face is busy at the moment.',total:2,done:1}};const w=setupWords();hubState=was;return !!w&&w[0].endsWith('waiting for Hugging Face')})(hubState)", "a busy site is not called a lost connection");
    await Run("receive({ownEngine:{state:'working',why:'What you ask goes first.'}})");
    await Comes("(b=>!b.hidden&&b.textContent.includes('A check runs in the background')&&b.title==='What you ask goes first.'&&b.closest('[role=status]')!==null&&!busy)(document.getElementById('inBack'))", "a check of the built-in engine is said below the message box, and nothing is blocked by it");
    await Run("receive({ownEngine:{state:'resting',why:null}})");
    await Comes("(b=>b.hidden&&b.textContent==='')(document.getElementById('inBack'))", "and the words go with it");
    await Run("helpOpen()");
    await Comes("modal.open&&modal.innerText.includes('What Windows cannot do yet')&&!modal.innerText.includes('What DENBOX sees now')", "Help has no look at this PC");
    await Run("settings('Setup')");
    await Comes("(p=>p.length>0&&[...p].every(e=>getComputedStyle(e).display==='none'))(modal.querySelectorAll('.perms .perm, .perms > h3'))", "no permissions of the Mac are shown");
    await Run("settings('Model')");
    await Comes("modal.innerText.includes('Cloud models are not part of this version')&&![...modal.querySelectorAll('h3')].some(h=>h.textContent==='Cloud AI (optional)')&&!modal.innerText.includes('Save token')", "the page Model offers no cloud models and asks for no token of them");
    await Run("settings('Privacy')");
    await Comes("modal.open&&[...modal.querySelectorAll('.websearch')].every(e=>getComputedStyle(e).display==='none')", "no search service is asked for, because tasks that DENBOX does alone are not on Windows");
    await Run("modal.close()");
    Is(refused.Count == 0, "nothing was opened", string.Join(", ", refused));
  }

  /// "Make something" and the 3D workspace as a person uses them: two files are attached, a value is changed, a document is saved, a scene is opened, saved and opened again.
  /// No model is here, so the documents come from what the files say. This machine has no graphics card: how fast a scene is drawn on a PC is not shown by this.
  static async Task Making(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    var core = window.View.CoreWebView2;
    Task<string> Run(string script) => core.ExecuteScriptAsync(script);
    async Task<bool> Comes(string script, string name) { var ok = await Until(async () => await Run(script) == "true"); Is(ok, name, ok ? "" : await Run("(notice.textContent+' | '+(modal.open?modal.innerText:'')+' | '+document.getElementById('linked').innerText+' | '+document.getElementById('scene').innerText).slice(0,900)")); return ok; }
    async Task Picture(string name) {
      Directory.CreateDirectory(@"out\evidence");
      using var file = File.Create($@"out\evidence\{name}.png");
      await core.CapturePreviewAsync(Microsoft.Web.WebView2.Core.CoreWebView2CapturePreviewImageFormat.Png, file);
    }
    await Run("window.faults=[];addEventListener('error',e=>faults.push(e.message));addEventListener('unhandledrejection',e=>faults.push(String(e.reason&&e.reason.stack||e.reason)));document.addEventListener('securitypolicyviolation',e=>faults.push('policy: '+e.violatedDirective+' '+e.blockedURI))");
    var own = Path.Combine(Path.GetTempPath(), "denbox making " + Guid.NewGuid().ToString("N")[..8]);
    Directory.CreateDirectory(own);
    try {
      string brief = Path.Combine(own, "brief.txt"), costs = Path.Combine(own, "costs.csv"), budget = Path.Combine(own, "My budget.xlsx");
      File.Copy(@"upstream\tests\linked\a\brief.txt", brief); File.Copy(@"upstream\tests\linked\a\costs.csv", costs);
      await Run("post('stage',{tokens:[]})");
      Is(await Choose("Attach files", $"\"{brief}\" \"{costs}\""), "a brief and a table of costs are attached");
      if (await Comes("(b=>!!b&&!b.disabled)(document.getElementById('linkedmake'))", "Make something is offered when both are read")) {
        await Run("document.getElementById('linkedmake').click()");
        await Comes("document.getElementById('linked').innerText.includes('Moonrise Supper')", "the documents are made from the two files, without a model");
        await Picture("documents");
        await Run("document.querySelector('#linked [data-k=tabBudget]').click()");
        await Comes("!document.querySelector('#linked [data-k=\"budget.xlsx\"]').disabled", "the budget can be saved");
        await Run("document.querySelector('#linked [data-k=\"budget.xlsx\"]').click()");
        Is(await Choose("Save the document", budget) && await Until(() => Task.FromResult(File.Exists(budget) && new FileInfo(budget).Length > 2000)), "and is an Excel file where the person typed", await Run("notice.textContent"));
        await Run("document.querySelector('#linked [data-k=\"close\"]').click()");
      }
      await Run("window.isReady=()=>document.querySelector('#scene .sc-root')?.dataset.ready==='1'");
      await Comes("!!document.getElementById('sceneopen')&&document.getElementById('sceneopen').checkVisibility()", "the 3D workspace is offered");
      await Run("document.getElementById('sceneopen').click()");
      if (await Comes("isReady()", "it opens and draws its first picture")) {
        Console.WriteLine("  info  drawn by " + await Run("(g=>g?g.getParameter(g.getExtension('WEBGL_debug_renderer_info')?.UNMASKED_RENDERER_WEBGL||g.RENDERER):'no WebGL 2')(document.createElement('canvas').getContext('webgl2'))"));
        await Task.Delay(1500);
        await Picture("workspace");
        await Run("document.querySelector('#scene [data-k=save]').click()");
        await Comes("document.querySelector('#scene .sc-title').innerText.includes('Saved')", "a scene is saved");
        await Run("document.querySelector('#scene [data-k=close]').click()");
        await Comes("document.getElementById('scene').hidden", "and closed");
        await Run("document.getElementById('sceneopen').click()");
        await Comes("isReady()&&document.querySelector('#scene .sc-title').innerText.includes('Saved')||isReady()&&document.querySelector('#scene .sc-title').innerText.includes('Nothing')", "and comes back as it was saved");
        await Run("document.querySelector('#scene [data-k=close]').click()");
        await Comes("document.getElementById('scene').hidden", "and is closed again");
      }
      var faults = await Run("faults");
      Is(faults == "[]", "without a fault or a refused script in the page", faults);
    }
    finally { Directory.Delete(own, true); }
  }

  static async Task KeyPresses(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    window.Activate();
    window.View.Focus();
    Is(await Until(() => Task.FromResult(GetForegroundWindow() == (nint)window.Handle)), "the window is in front");
    await Run("document.querySelectorAll('dialog[open]').forEach(d=>d.close());q.focus()");
    // With `slow` the page gets every answer 400 ms later. They always come in their order, as in the app: none overtakes one that is still held back.
    await Run("window.was=receive;window.slow=false;window.heldBack=0;window.late=[];receive=v=>{if(!slow&&!heldBack)return was(v);heldBack++;setTimeout(()=>{heldBack--;const p=v.prefs&&{left:v.prefs.left,send:v.prefs.send};was(v);if(p)late.push({...p,hidden:side.hidden,at:document.activeElement?.id})},400)}");
    // For a failure: the last calls and answers, by name only, and what the service has not answered.
    var calls = new List<string>();
    window.View.CoreWebView2.WebMessageReceived += (_, e) => { using var m = JsonDocument.Parse(e.TryGetWebMessageAsString()); calls.Add($"{DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() % 100000} {m.RootElement.GetProperty("action")}"); };
    await Run("window.heard=[];chrome.webview.addEventListener('message',e=>heard.push(Date.now()%100000+' '+(e.data.rows?'chat '+e.data.current:Object.keys(e.data).join('+'))))");
    async Task Shown(bool ok, string name, string got) {
      Is(ok, name, got);
      if (!ok) Console.WriteLine($"        calls: {string.Join(", ", calls.Skip(calls.Count - 10))}; answers: {await Run("heard.slice(-10).join(', ')")}; without an answer: {window.Unanswered}; the page: {await Run("'chat '+current+', held back '+heldBack+', at '+Date.now()%100000")}");
    }
    async Task Press(string keys, string name, string done) {
      await Task.Run(() => SendKeys.SendWait(keys));
      await Shown(await Until(async () => await Run(done) == "true"), name, await Run("(modal.open?modal.querySelector('h2').textContent:'no dialog')+', '+document.activeElement?.id"));
    }
    const string Closed = "!modal.open", Temporary = "all.find(r=>r[0]===current)?.[7]";
    await Press("^k", "Ctrl+K opens Commands", "modal.open&&modal.querySelector('h2').textContent==='Commands'");
    Is(await Run("['Voice chat','Coding agent','New legal case'].some(t=>modal.innerText.includes(t))||!modal.innerText.includes('New project')") == "false", "and they offer nothing that Windows cannot do yet", await Run("modal.innerText"));
    await Press("{ESC}", "Escape closes them", Closed);
    await Press("^,", "Ctrl+, opens Preferences", "modal.open&&modal.querySelector('h2').textContent==='Preferences'");
    await Press("{ESC}", "Escape closes them", Closed);
    await Press("{F1}", "F1 opens Help", "modal.open&&modal.querySelector('.pages .selected')?.dataset.page==='Help'");
    await Press("{ESC}", "Escape closes it", Closed);
    var hidden = await Run("side.hidden");
    await Press("^b", "Ctrl+B changes the sidebar", $"side.hidden!=={hidden}");
    await Press("^b", "and changes it back", $"side.hidden==={hidden}");
    await Press("^f", "Ctrl+F goes to the search", "document.activeElement?.id==='find'");
    // The same faster than the service answers: its first answer still says that the list is closed. The answer to the last call says that all are through.
    await Run("slow=true;setPref('left','off');setPref('left','on');searchChats();setPref('send','Command Enter')");
    var came = await Until(async () => await Run("late.some(p=>p.send==='Command Enter')") == "true");
    await Shown(came && await Run("late.some(p=>p.left==='off')&&late.every(p=>!p.hidden&&p.at==='find')&&!side.hidden&&document.activeElement===find") == "true", "a late answer does not undo a newer press", await Run("JSON.stringify(late)"));
    await Run("slow=false;window.old=current");
    await Press("^+n", "Ctrl+Shift+N opens a temporary chat", $"current!==old&&{Temporary}===1");
    await Run("old=current");
    await Press("^n", "Ctrl+N opens a chat that stays", $"current!==old&&{Temporary}===0");
    await Run("slow=true;old=current");
    await Press("^+nearly", "what is typed before the new chat is there goes into it", $"current!==old&&{Temporary}===1&&q.value==='early'");
    await Run("slow=false;window.temporary=current");
    await Press("^n", "and is not saved with the chat before it", $"current!==temporary&&{Temporary}===0&&q.value===''&&all.some(r=>r[0]===old&&!r[10])");
    await Press("one{ENTER}two", "Enter makes a line when Ctrl Enter sends", "q.value==='one\\ntwo'");
    await Press("^{ENTER}", "Ctrl+Enter sends", "waits?.q==='one\\ntwo'&&setupLine.textContent.includes('Going online is switched off')");   // no model is there, and none is downloaded
    var menu = new List<string>();
    var asked = 0;
    var core = window.View.CoreWebView2;
    core.ContextMenuRequested += (_, e) => { asked++; menu.AddRange(e.MenuItems.Select(m => m.Name)); e.Handled = true; };   // after the one of the window; no menu opens in the test
    await Run("fill('some words');q.focus();q.select()");
    foreach (var place in new[] { "q", "document.body" }) {
      var at = JsonDocument.Parse(await Run($"(r=>({{x:r.left+20,y:r.top+12}}))({place}.getBoundingClientRect())")).RootElement;
      foreach (var type in new[] { "mousePressed", "mouseReleased" })
        await core.CallDevToolsProtocolMethodAsync("Input.dispatchMouseEvent", JsonSerializer.Serialize(new { type, x = at.GetProperty("x").GetDouble(), y = at.GetProperty("y").GetDouble(), button = "right", clickCount = 1 }));
      await Task.Delay(700);
    }
    Is(asked > 0 && menu.Contains("copy") && !menu.Any(n => n is "reload" or "back" or "saveAs" or "print"), "the menu of the right mouse button is only for text", $"{asked}: {string.Join(", ", menu)}");
    await Run("window.before=1;q.value='not sent yet';q.dispatchEvent(new Event('input',{bubbles:true}));setTimeout(()=>location.reload(),50)");
    Is(await Until(async () => await Run("window.before===undefined&&typeof all!='undefined'&&all.length>0&&q.value==='not sent yet'") == "true"), "a page that is loaded again has what was typed", await Run("q.value"));
    await Run("q.focus();window.usual=devicePixelRatio");
    await Press("^{+}", "Ctrl+Plus makes everything larger", "prefs.zoom==='110 %'&&Math.abs(devicePixelRatio/usual-1.1)<.02");
    await Press("^-", "Ctrl+Minus makes it smaller again", "prefs.zoom==='100 %'&&devicePixelRatio===usual");
    Is(refused.Count == 0, "no key opened anything else", string.Join(", ", refused));
  }

  /// The app with a service that still speaks version 1, as after half an update.
  static Paths Older(string app, string folder) {
    var made = Path.Combine(folder, "app");
    Directory.CreateDirectory(Path.Combine(made, "service"));
    foreach (var part in new[] { "runtime", "upstream", "web" }) if (!CreateSymbolicLinkW(Path.Combine(made, part), Path.Combine(app, part), 1)) throw new System.ComponentModel.Win32Exception();
    File.WriteAllText(Path.Combine(made, "service", "denbox_service.py"), "import sys\nprint('{\"v\":1,\"type\":\"ready\",\"python\":\"3\"}', flush=True)\nsys.stdin.read()\n");
    return new(made, Path.Combine(folder, "data"));
  }

  /// Fills a new data folder with the chat of tests/hostile.py and returns its texts as JSON.
  static string Fill(Paths paths) {
    Directory.CreateDirectory(paths.Data);
    var start = With(Net48.Start(paths.Python, "-I", "-B", "-X", "utf8", Path.GetFullPath(@"tests\hostile.py"), paths.Store));
    start.WorkingDirectory = paths.Data;
    using var p = Process.Start(start)!;
    var texts = p.StandardOutput.ReadToEnd();
    p.WaitForExit();
    if (p.ExitCode != 0) throw new InvalidOperationException("tests/hostile.py failed");
    return texts;
  }

  /// Hostile text, first as the page draws it, then put into the page past its cleaner, so that only the policy for scripts is left.
  /// tests/host/calls.js notes from the first moment on what the page sends, and tells the page's own calls from others by their origin.
  static async Task Hostile(MainWindow window, string texts) {
    if (!await Loaded(window)) return;
    var core = window.View.CoreWebView2;
    Task<string> Run(string script) => core.ExecuteScriptAsync(script);
    await core.AddScriptToExecuteOnDocumentCreatedAsync(File.ReadAllText(Path.GetFullPath(@"tests\host\calls.js")));
    core.Reload();
    Is(await Until(async () => await Run("typeof testCalls!='undefined'&&all.length>0") == "true"), "the page loads again and its calls are noted");
    async Task Quiet(string name) {
      var others = await Run("testCalls.filter(c=>!c.own)");
      Is(others == "[]", name, others == "[]" ? "" : others);
    }
    await Run($"window.testTexts={texts}");
    const string Missing = "testTexts.map((_,n)=>n).filter(n=>!thread.textContent.includes('SEEN'+n)||!thread.textContent.includes('END'+n))";   // an answer is shown as written, so none loses its end
    Is(await Until(async () => await Run(Missing + ".length") == "0"), "every answer is drawn, from its first word to its last", $"{await Run("testTexts.length")}, not whole: {await Run(Missing)}");
    var left = await Run("[...thread.querySelectorAll('script,iframe,form,meta,base,style,object,embed')].length");
    Is(left == "0", "nothing active is left in the answers", left);
    await Quiet("drawing them called nothing");
    await Run("webkit.messageHandlers.bridge.postMessage('{\"action\":\"load\"}')");
    Is(await Run("testCalls.filter(c=>!c.own).map(c=>c.action).join()") == "\"load\"", "a call would be noticed");
    var before = await Run("testCalls.filter(c=>c.own).map(c=>c.action).join()");
    await Run("testCalls=testCalls.filter(c=>c.own);thread.querySelectorAll('a').forEach(a=>a.click())");
    await Task.Delay(1000);
    await Quiet("none of it called the app, also when clicked");
    Is(await Run("window.hit===undefined&&all.length===1") == "true", "and none of it ran");
    await Run("{const box=document.createElement('div');box.id='raw';document.body.append(box);box.innerHTML=testTexts.join('');box.querySelectorAll('script').forEach(s=>{const c=document.createElement('script');c.textContent=s.textContent;s.replaceWith(c)})}");
    await Task.Delay(1500);
    await Quiet("the policy alone keeps it from calling the app, too");
    Is(await Run("window.hit===undefined&&!!document.getElementById('raw')") == "true", "and from running");
    Console.WriteLine($"  info  the page's own calls: {before} before the clicks, {await Run("testCalls.filter(c=>c.own).map(c=>c.action+' '+c.at+' ms').join(', ')")} in all");
    Is(Policy.IsPage(core.Source), "the page is still the app's");
  }

  /// The switches in the page. Of looking up, an AI outside and learning only the first one is there, because this app can use no other.
  static string Allowed(string want) => $"[...modal.querySelectorAll('#engineweb input,#engineout>label input,#enginetrain input')].map(i=>i.checked).join()==='{want}'&&!modal.querySelector('#engineweb input').disabled";

  /// The page of the built-in engine with the real service. No engine works here: what it decides is tried by engines/demos.py.
  static async Task OwnEngine(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    async Task Comes(string script, string name) => Is(await Until(async () => await Run(script) == "true"), name, await Run("(modal.open?modal.innerText:notice.textContent).slice(0,600)"));
    await Run("{const b=webkit.messageHandlers.bridge,p=b.postMessage;window.told=[];b.postMessage=t=>{told.push(JSON.parse(t));p(t)}}");
    const string Drawn = "told.some(m=>m.op==='drawn'&&m.args.turn===rows.at(-1)[0]&&m.args.chars===[...rows.at(-1)[2]].length&&!dev.waiting.has(m.id))";
    await Run("drawnAsk([[rows.at(-1)[0],1]])");
    await Comes(Drawn, "an answer that the app waits for is confirmed after it was drawn, with its true length");
    window.WindowState = FormWindowState.Minimized;
    await Task.Delay(1000);
    Console.WriteLine($"  info  in the taskbar the page itself says hidden: {await Run("document.hidden")}");
    await Run("told.length=0;drawnAsk([[rows.at(-1)[0],2]]);1");
    await Task.Delay(1500);
    Is(await Run(Drawn) == "false", "nothing is confirmed while the window lies in the taskbar");
    window.WindowState = FormWindowState.Normal;
    await Comes(Drawn, "and it is as soon as the window is back");
    await Run("settings('DENBOX engine')");
    await Comes("!!engineUI.view&&!engineUI.view.trouble&&engineUI.view.rules.length>20&&!!modal.querySelector('[data-part=rules]')", "its page in Preferences shows what the service says");
    await Comes(Allowed("false"), "one switch is there, and it is off at the start");
    await Run("modal.querySelector('#engineweb input').click()");
    await Comes("engineUI.view.allowed.research===true&&" + Allowed("true"), "it can be switched on, and no other appears");
    await Run("window.saved='';engineAsk('export').then(v=>saved=JSON.stringify(v),e=>saved='error '+e.message)");
    Is(await Choose("Save what DENBOX remembers", null) && await Until(async () => await Run("saved") != "\"\""), "the window for saving can be cancelled, and the page is told", await Run("saved"));
    Is(await Run("saved") == "\"{\\\"saved\\\":false}\"", "nothing was saved then", await Run("saved"));
    await Run("modal.close()");
    Is(refused.Count == 0, "nothing was opened", string.Join(", ", refused));
  }

  /// The line about an answer and the receipt of a message, in the real page. What the service would say of a slow model is put in here; the question about the app goes to the real one.
  static async Task Replies(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    const string Line = "document.getElementById('replyLine')", Mid = "'m'+'0123456789abcdef'.repeat(2)";
    Is(await Run(Line + "?.hidden") == "true", "the line is there and says nothing");
    await Run("receive({reply:{line:{turn:0,room:current,gen:1,text:'No new text for 120 seconds.',actions:[{do:'wait',label:'Wait'},{do:'stop',label:'Stop'}],fresh:true}}})");
    Is(await Run($"{Line}.hidden+[...{Line}.querySelectorAll('button')].map(b=>b.textContent).join()") == "\"falseWait,Stop\"", "it has its buttons", await Run(Line + ".textContent"));
    Is(await Run($"thread.contains({Line})") == "false", "and is no part of the chat");
    await Run("receive({reply:{line:{turn:0,room:-1,gen:1,text:'of another chat',actions:[],fresh:true}}})");
    Is((await Run(Line + ".textContent")).Contains("120 seconds"), "the line of another chat is passed over");
    await Run("receive({reply:{line:{turn:0,room:current,gen:1,text:'',actions:[],fresh:true}}})");
    Is(await Run(Line + ".hidden") == "true", "an empty one takes it away");
    await Run($"q.value='';webkit.messageHandlers.bridge.postMessage(JSON.stringify({{action:'ask',q:'never arrives',room:current,files:[],mid:{Mid}}}));receive({{reply:{{receipt:{{mid:{Mid},status:'unknown'}}}}}})");
    Is(await Run("q.value") == "\"never arrives\"", "a message that did not arrive is in the message box again", await Run("q.value"));
    await Run("webkit.messageHandlers.bridge.postMessage(JSON.stringify({action:'unsent',text:'Why aren’t you answering?'}))");
    Is(await Until(async () => await Run(Line + ".hidden") == "false"), "a question about the app is answered at once", await Run(Line + ".textContent"));
  }

  /// Killed three times, the service comes back with the same chats, and what is being typed stays. The fourth time the app gives up.
  static async Task Crash(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    await Run("window.testBack=0;window.testWas=receive;receive=v=>{if(v.rooms)testBack++;testWas(v)};q.value='typed before the crash';q.dispatchEvent(new Event('input',{bubbles:true}))");
    await Task.Delay(1500);
    for (var n = 1; n <= 3; n++) {
      await Run("testBack=0;chatLeave()");   // as if another chat had been asked for, and the service stopped before it answered
      window.Crash();
      Is(await Until(async () => await Run("testBack>0") == "true"), $"crash {n}: the chats are there again", await Run("notice.textContent"));
      var typed = await Run("q.value");
      Is(typed == "\"typed before the crash\"", $"crash {n}: the typed text stays", typed);
      Is(await Until(async () => await Run("chatComing===null") == "true"), $"crash {n}: the page does not go on waiting for that chat");
    }
    var box = CloseBox();
    window.Crash();
    Is(await box, "the fourth time it says so in a message");
  }

  /// Killed three times, the page comes back. The fourth time a button offers a new chat, and that one opens.
  static async Task PageCrash(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    var core = window.View.CoreWebView2;
    async Task<string> Ask(string script) {   // a page that has crashed may never answer
      try { var said = core.ExecuteScriptAsync(script); return await Task.WhenAny(said, Task.Delay(2000)) == said ? await said : ""; }
      catch (Exception e) when (e is InvalidOperationException or System.Runtime.InteropServices.COMException) { return ""; }
    }
    async Task Kill() {
      await Ask("window.before=1");   // a page that was loaded again does not have it
      foreach (var p in core.Environment.GetProcessInfos().Where(p => p.Kind == CoreWebView2ProcessKind.Renderer))
        try { using var one = Process.GetProcessById(p.ProcessId); one.Kill(); } catch (Exception e) when (e is ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception) { }
    }
    async Task<bool> Back() => await Ask("window.before===undefined&&typeof all!='undefined'&&all.length>0") == "true";
    for (var n = 1; n <= 3; n++) { await Kill(); Is(await Until(Back) && !window.Fresh.Visible, $"crash {n}: the page is there again"); }
    await Kill();
    Is(await Until(() => Task.FromResult(window.Fresh.Visible)), "the fourth time a button is there");
    await Task.Delay(1500);
    Is(!await Back(), "and the page is not loaded again by itself");
    window.Fresh.PerformClick();
    Is(await Until(Back) && !window.Fresh.Visible, "after the press the page is there");
  }

  /// Exports the chats and imports them again, saves a backup and goes back to it, and saves the report, with the real file windows, used the way a person uses them.
  static async Task Files(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
    Task Ask(string action) => Run($"webkit.messageHandlers.bridge.postMessage('{{\"action\":\"{action}\"}}')");
    var picked = "";
    window.Picked += path => picked = path;
    // First what the file window gave to the app, then what the app did with it: two different faults.
    async Task<bool> Pick(string title, string path) {
      picked = "";
      var closed = await Choose(title, path);
      static string End(string p) => Path.Combine(Path.GetFileName(Path.GetDirectoryName(p)) ?? "", Path.GetFileName(p));   // the folder above may have a short name
      var same = closed && string.Equals(End(picked), End(path), StringComparison.OrdinalIgnoreCase);
      Is(same, title + ": the window gives the typed path", closed ? picked : "it did not close");
      return same;
    }
    async Task<bool> Says(string text) => await Until(async () => (await Run("notice.textContent")).Contains(text));
    const string Buttons = "[...document.querySelectorAll('button')]";
    // In the open dialog first: the page behind it has a button "Search", too. Only one that is on the screen and not greyed out, as a person would press it.
    async Task Press(string words) {
      if (!await Until(async () => await Run($"(b=>(b?.click(),!!b))([...document.querySelectorAll('dialog[open] button'),...{Buttons}].find(b=>b.textContent.trim()==='{words}'&&b.checkVisibility()&&!b.disabled))") == "true")) Is(false, "there is a button to press: " + words);
    }
    async Task<bool> Shows(string words) => await Until(async () => await Run($"document.body.innerText.includes('{words}')") == "true");
    async Task<bool> Has(string words) => await Run($"document.body.innerText.includes('{words}')") == "true";
    var file = Path.Combine(Path.GetTempPath(), "denbox tést " + Guid.NewGuid().ToString("N")[..8] + " \u804A\u5929.json");
    string backup = Path.ChangeExtension(file, ".zip"), report = Path.ChangeExtension(file, ".txt"), model = Path.ChangeExtension(file, ".gguf"), answer = Path.ChangeExtension(file, ".md"), notes = Path.ChangeExtension(file, ".notes.json");
    try {
      await Ask("exportChats");
      await Ask("exportChats");
      Is(await Choose("Export chats", null), "the window for saving opens and can be cancelled");
      await Task.Delay(1000);
      Is(FindWindowW("#32770", "Export chats") == 0, "pressed twice, it opens once");
      await Ask("exportChats");
      var typed = await Pick("Export chats", file);
      Is(await Says("Exported 1 chat") && File.Exists(picked), "the chats are where the window said", await Run("notice.textContent"));
      Is(typed && File.Exists(file), "and where the person typed");
      await Ask("exportChats");
      var dated = Path.ChangeExtension(file, " 23.12.2026");
      await Choose("Export chats", dated);
      Is(await Until(() => Task.FromResult(File.Exists(dated + ".json"))), "a name with a date in it gets its ending, too", picked);
      Is(Path.GetFullPath(Environment.CurrentDirectory).TrimEnd('\\') != Path.GetDirectoryName(file), "and no folder stays in use", Environment.CurrentDirectory);
      File.Delete(dated + ".json");
      await Ask("importChats");
      Is(await Pick("Import chats", file) && await Says("Imported 1 chat") && await Run("all.length") == "2", "and come back from there", await Run("notice.textContent"));
      await Run("post('saveText',{text:'An answer \u804A\u5929'})");
      Is(await Pick("Save the answer", answer) && await Says("Saved the answer.") && File.ReadAllText(answer) == "An answer \u804A\u5929", "one answer is where the person typed", await Run("notice.textContent"));
      await Run("post('memoryAdd',{text:'A note'})");
      await Ask("memoryExport");
      Is(await Pick("Export notes", notes) && await Says("Saved 1 note(s)") && File.ReadAllText(notes).Contains("A note"), "and so are the notes", await Run("notice.textContent"));
      Task Hub(string call) => Run($"window.asked='';hubAsk({call}).then(v=>asked='ok '+JSON.stringify(v),e=>asked='no '+e.message)");
      Task Import() => Hub("'import'");
      Task<bool> Answered(string text) => Until(async () => (await Run("asked")).Contains(text));
      await Import();
      Is(await Choose("Choose a model", null) && await Answered("ok {}"), "the window for a model can be cancelled, and the page is told", await Run("asked"));
      await Hub("'doctor'");
      Is(await Choose("Check a model", null) && await Answered("ok {}"), "the window for a check can be cancelled, and the page is told", await Run("asked"));
      var small = Convert.FromBase64String("R0dVRgMAAAACAAAAAAAAAAUAAAAAAAAAFAAAAAAAAABnZW5lcmFsLmFyY2hpdGVjdHVyZQgAAAAFAAAAAAAAAGxsYW1hDwAAAAAAAABnZW5lcmFsLmxpY2Vuc2UIAAAAAwAAAAAAAABtaXQUAAAAAAAAAHRva2VuaXplci5nZ21sLm1vZGVsCAAAAAQAAAAAAAAAZ3B0MhUAAAAAAAAAdG9rZW5pemVyLmdnbWwudG9rZW5zCQAAAAgAAAACAAAAAAAAAAEAAAAAAAAAYQEAAAAAAAAAYhcAAAAAAAAAdG9rZW5pemVyLmNoYXRfdGVtcGxhdGUIAAAABwAAAAAAAAB7eyB4IH19AQAAAAAAAABhAQAAAAQAAAAAAAAAAAAAAAAAAAAAAAAAAQAAAAAAAABiAQAAAAQAAAAAAAAAAAAAACAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=");   // a whole model file without a use, made by gguf() in tests/test_doctor.py
      File.WriteAllBytes(model, small.Take(small.Length - 40).ToArray());
      await Run("settings('Model')");
      Is(await Shows("Check a model file"), "the page about models opens");
      await Press("Check a model file…");
      Is(await Pick("Check a model", model) && await Shows("Cannot be used yet") && await Shows("Download this file again"), "a model file that is cut off is named, with what to do");
      await Import();
      Is(await Pick("Choose a model", model) && await Answered("Download this file again"), "and it cannot be chosen", await Run("asked"));
      File.WriteAllBytes(model, small);
      await Press("Check again");
      Is(await Shows("Passed the file checks"), "the whole file passes, without choosing it again");
      await Press("Save report…");
      Is(await Pick("Save the model report", report) && await Until(() => Task.FromResult(File.Exists(report))) && File.ReadAllText(report).Contains("Passed the file checks"), "the report about the model is where the person typed");
      Is(File.ReadAllText(report).IndexOf(Environment.UserName, StringComparison.OrdinalIgnoreCase) < 0, "and does not name the person");
      File.Delete(report);
      await Import();
      Is(await Pick("Choose a model", model) && await Answered("no This file is none of the AI models"), "another model than the checked one is refused in words", await Run("asked"));
      await Hub("'serverconnect',{kind:'ollama',address:'127.0.0.1:9'}");
      Is(await Answered("Start Ollama, or check its address"), "a program that does not answer is named, with what to do", await Run("asked"));
      await Hub("'serverconnect',{kind:'ollama',address:'192.0.2.7'}");
      Is(await Answered("connects only to a program on this PC"), "and one on another computer is refused", await Run("asked"));

      // Two files at once, and one that is dropped and larger than one message. They are read here in the real container.
      string letter = Path.ChangeExtension(file, ".md"), table = Path.ChangeExtension(file, ".csv");
      try {
        File.WriteAllText(letter, "The key is under the blue pot."); File.WriteAllText(table, "oar;12\nlantern;3");
        await Run("post('stage',{tokens:[]})");
        Is(await Choose("Attach files", null) && await Run("preparing.length+staged.length") == "0", "the window for attaching can be cancelled");
        await Run("post('stage',{tokens:[]})");
        picked = "";
        Is(await Choose("Attach files", $"\"{letter}\" \"{table}\"") && picked != "", "the window for attaching takes two files", picked);
        Is(await Until(async () => await Run("staged.length") == "2"), "both were read and lie at the message", await Run("attachbar.textContent+' '+notice.textContent"));
        await Run("{const d=new DataTransfer();d.items.add(new File([('A dropped line of text. '.repeat(40)+'\\n').repeat(2000)],'dropped.txt'));document.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:d}))}");
        Is(await Until(async () => await Run("staged.length") == "3"), "a dropped file of 2 MB arrives in parts and is read, too", await Run("attachbar.textContent+' '+notice.textContent"));
        await Run("clearDraft()");
        Is(await Until(async () => await Run("staged.length+preparing.length") == "0"), "and they can be taken back");

        // Knowledge: a document is added, found, and its copy would be opened. Nothing is opened here, because no program for it may be there.
        const string OpenIt = "[...document.getElementById('knowbox').querySelectorAll('button')].find(b=>b.textContent.trim()==='Open').click()";
        await Run("settings('Knowledge')");
        Is(await Shows("No documents yet"), "the page Knowledge opens");
        await Press("Add files…");
        Is(await Choose("Add to Knowledge", null) && await Shows("No documents yet"), "the window for documents can be cancelled");
        await Press("Add files…");
        Is(await Pick("Add to Knowledge", letter) && await Until(async () => await Run("knowState.docs.length") == "1") && await Has("1 document"), "a document is added", await Run("document.getElementById('knowbox').textContent"));
        await Run("{const s=document.getElementById('knowsearch');s.value='blue pot'}");
        await Press("Search");
        Is(await Shows("The key is under the blue pot."), "its words are found", await Run("document.getElementById('knowbox').textContent"));
        var would = "";
        window.Opened = path => would = path;
        await Run(OpenIt);
        Is(await Until(() => Task.FromResult(would != "")) && File.ReadAllText(would) == "The key is under the blue pot." && would.Contains("originals"), "its copy is what would be opened", Path.GetFileName(would));
        if (would != "") {
          File.SetAttributes(would, FileAttributes.Normal); File.WriteAllText(would, "something else"); would = "";
          await Run(OpenIt);
          Is(await Shows("is changed. Add the file again.") && would == "", "a copy that was changed is not opened");
        }
        window.Opened = null;
        await Run("modal.close()");
      }
      finally { File.Delete(letter); File.Delete(table); }

      await Ask("backupMake");
      Is(await Pick("Save a backup", backup) && await Says("Saved a backup of 2 chat") && File.Exists(backup), "the backup is where the person typed", await Run("notice.textContent"));
      Is(await Run("document.getElementById('working')===null&&!backingUp") == "true", "and the line with its progress is gone");
      string question = "";
      window.BackupRuns = true;   // as while one is written
      var questions = 0;
      window.MayClose = text => { question = text; if (++questions == 1) window.Close(); return false; };   // asked to close again while the question stands
      window.Close();
      Is(question.Contains("A backup is still being saved") && !window.IsDisposed && await Run("all.length") == "2", "closing during a backup asks first, and No keeps the window", question);
      Is(questions == 1, "and it asks once, also when closing is asked for again meanwhile", $"{questions}");
      window.BackupRuns = false; question = "";
      await Run("post('edited',{n:1})");
      Is(await Until(() => Task.FromResult(window.Unsaved)), "the window hears of changes that are not saved");
      window.Close();
      Is(question.Contains("changes that are not saved") && !question.Contains("backup") && !window.IsDisposed, "closing then asks first, and No keeps the window", question);
      await Run("post('edited',{n:0})");
      Is(await Until(() => Task.FromResult(!window.Unsaved)), "and of their end");
      window.MayClose = null;
      await Ask("importChats");
      Is(await Pick("Import chats", file) && await Until(async () => await Run("all.length") == "3"), "a third chat comes after the backup", await Run("all.length"));
      await Run("window.testOld=1");
      await Ask("backupRestore");
      Is(await Pick("Restore a backup", backup) && await Shows("Restore this backup?") && await Run("all.length") == "3", "the backup is checked, and the page asks first", await Run("notice.textContent"));
      await Press("Restore and reopen");
      Is(await Until(async () => await Run("typeof all!='undefined'&&window.testOld===undefined&&all.length===2") == "true") && await Says("Restored the backup"), "after the yes the page loads again with the two chats of the backup", await Run("notice.textContent"));
      await Ask("removeInfo");
      Is(await Shows("Remove data from this PC?") && await Run("document.querySelectorAll('dialog[open] input[type=checkbox]:checked').length") == "0", "the page asks what to remove, and nothing is ticked");
      await Press("Cancel");

      await Run("settings('Diagnostics')");
      Is(await Shows("Export Diagnostic Report"), "the page with the checks opens");
      await Press("Export Diagnostic Report");
      Is(await Choose("Save the report", null) && await Shows("No report was saved.") && await Run($"{Buttons}.find(b=>b.textContent.trim()==='Export Diagnostic Report').disabled") == "false", "a report that is cancelled leaves the page usable");
      await Press("Export Diagnostic Report");
      Is(await Pick("Save the report", report) && await Shows("Saved the report.") && File.ReadAllText(report).Contains("page has the chats"), "the report is where the person typed");
      Is(File.ReadAllText(report).IndexOf(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), StringComparison.OrdinalIgnoreCase) < 0, "and holds no path of the person");

      window.Limiter = Path.Combine(AppContext.BaseDirectory, "not there.exe");   // so that these checks never open the real one
      await Run("settings('Privacy')");
      Is(await Until(async () => await Run("document.getElementById('stored').childElementCount") is not "0" and not "null") && !await Has("Measuring"), "Privacy says how much is stored", await Run("document.getElementById('stored')?.textContent"));
      var folder = "";
      window.Opened = path => folder = path;
      await Press("Show the data folder");
      Is(await Until(() => Task.FromResult(folder != "")) && Directory.Exists(folder) && File.Exists(Path.Combine(folder, "history.db")), "the folder with the chats is what would be shown", Path.GetFileName(folder.TrimEnd('\\')));
      var extension = Path.Combine(folder, "shared-tab", "extension");
      folder = "";
      window.OpenExtension();
      Is(folder == "" && await Says("The folder with the extension is not there."), "without an allowed browser there is no folder with the extension to show");
      Directory.CreateDirectory(extension);
      window.OpenExtension();
      Is(folder == extension + "\\", "and with one it is that folder", Path.GetFileName(folder.TrimEnd('\\')));
      Directory.Delete(Path.GetDirectoryName(extension)!, true);
      window.Opened = null;
      await Run("settings('Voice')");
      Is(await Shows("DENBOX AI cannot do this on Windows yet.") && await Run("pane.querySelectorAll('button:enabled,select:enabled').length") == "0", "a page of the Mac app that Windows has nothing for says so, and nothing on it can be pressed");
      await Run("settings('Performance')");
      Is(await Shows("Profile Balanced.") && !await Has("Connect PerfLimiter"), "the page about performance names a profile and offers no connection");
      await Run("{const s=document.getElementById('limiterwork');s.value=3;s.onchange()}");
      Is(await Shows("Profile Local AI.") && await Shows("can empty it"), "another work, another profile, with the warning about the battery");
      await Press("Open PerfLimiter");
      Is(await Shows("PerfLimiter is not in its usual place."), "without PerfLimiter the page says what to do");
      var opened = Path.Combine(AppContext.BaseDirectory, "opened.txt");
      File.Delete(opened);
      window.Limiter = Me;   // this program plays it
      await Press("Open PerfLimiter");
      Is(await Shows("Choose Local AI there yourself.") && await Until(() => Task.FromResult(File.Exists(opened))), "PerfLimiter is opened without a switch, and the person chooses there");
      File.Delete(opened);

      refused.Clear();
      await Run("webkit.messageHandlers.bridge.postMessage(JSON.stringify({action:'exportChats',path:'C:\\\\a.json'}))");
      Is(await Until(() => Task.FromResult(refused.Contains("message: field"))) && FindWindowW("#32770", "Export chats") == 0, "the page cannot name a file itself", string.Join(", ", refused));
    }
    finally { File.Delete(file); File.Delete(backup); File.Delete(report); File.Delete(model); File.Delete(answer); File.Delete(notes); }   // a file at another place stays: it could be somebody's own
  }

  /// Types the path into a file window and presses its button; without a path it closes the window.
  static Task<bool> Choose(string title, string? path) => Task.Run(() => {
    nint box = 0, field = 0;
    for (var i = 0; i < 150 && field == 0; i++, Thread.Sleep(100)) {
      box = FindWindowW("#32770", title);
      if (box != 0) EnumChildWindows(box, (child, _) => {
        var kind = new StringBuilder(64);
        GetClassNameW(child, kind, kind.Capacity);
        if (kind.ToString() == "Edit" && GetDlgCtrlID(child) is (1001 or 1148)) field = child;   // the file name, in a window for saving and for opening
        return field == 0;
      }, 0);
    }
    if (field == 0) return false;
    Thread.Sleep(500);
    if (path == null) PostMessageW(box, 0x10, 0, 0);   // WM_CLOSE
    else {
      // Letter by letter, as from a keyboard, not only put there: the window need not notice that.
      SendMessageW(field, 0xB1, 0, -1);   // EM_SETSEL, all of it
      foreach (var letter in path) SendMessageW(field, 0x102, letter, 1);   // WM_CHAR
      Thread.Sleep(500);
      PostMessageW(GetDlgItem(box, 1), 0xF5, 0, 0);   // BM_CLICK on its first button
    }
    for (var i = 0; i < 100; i++, Thread.Sleep(100)) if (!IsWindow(box)) { Thread.Sleep(300); return true; }
    var question = GetLastActivePopup(box);   // such as "file not found"
    if (question != box) PostMessageW(question, 0x10, 0, 0);
    Thread.Sleep(500);
    PostMessageW(box, 0x10, 0, 0);
    return false;
  });

  /// Closes the next message box of this program, as a person would.
  static Task<bool> CloseBox() => Task.Run(() => {
    for (var i = 0; i < 150; i++, Thread.Sleep(100)) {
      var box = FindWindowW("#32770", "DENBOX AI");
      if (box != 0) { PostMessageW(box, 0x10, 0, 0); return true; }   // WM_CLOSE
    }
    return false;
  });
  [System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode, SetLastError = true)] [return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.U1)] static extern bool CreateSymbolicLinkW(string link, string target, int folder);
  [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] static extern nint FindWindowW(string kind, string title);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool PostMessageW(nint window, uint message, nint a, nint b);
  [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] static extern nint SendMessageW(nint window, uint message, nint a, nint b);
  [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] static extern int GetClassNameW(nint window, StringBuilder name, int size);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern int GetDlgCtrlID(nint window);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern nint GetDlgItem(nint window, int id);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool IsWindow(nint window);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool GetWindowRect(nint window, out Rectangle box);   // Width and Height hold the right and the lower edge
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern nint GetLastActivePopup(nint window);
  [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] static extern nint SendMessageW(nint window, uint message, nint a, ref Rectangle box);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern nint GetWindowDpiAwarenessContext(nint window);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool AreDpiAwarenessContextsEqual(nint one, nint other);
  delegate bool Each(nint window, nint more);
  [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool EnumChildWindows(nint window, Each what, nint more);

  /// Handlers run in the order they were added. These undo what the window decided, as if its first barrier had a hole.
  static async Task Foreign(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    var core = window.View.CoreWebView2;
    var page = Encoding.UTF8.GetBytes("<!doctype html><title>foreign</title><script>window.got=0;chrome.webview.addEventListener('message',()=>got++);" +
      "chrome.webview.postMessage('{\"action\":\"new\"}');try{webkit.messageHandlers.bridge.postMessage('{\"action\":\"new\"}')}catch{}</script>");
    core.NavigationStarting += (_, e) => { if (e.Uri.StartsWith("https://foreign.example/")) e.Cancel = false; };
    core.WebResourceRequested += (_, e) => { if (e.Request.Uri.StartsWith("https://foreign.example/")) e.Response = core.Environment.CreateWebResourceResponse(new MemoryStream(page), 200, "OK", "Content-Type: text/html"); };
    core.Navigate("https://foreign.example/");
    Is(await Until(async () => await core.ExecuteScriptAsync("document.title") == "\"foreign\""), "the test shows it", core.Source);
    Is(await Until(() => Task.FromResult(refused.Contains("message from another page"))), "its message is refused");
    await Task.Delay(1000);
    Is(await core.ExecuteScriptAsync("typeof webkit") == "\"undefined\"", "it has no bridge");
    Is(await core.ExecuteScriptAsync("got") == "0", "it is told nothing");
    core.Navigate(Policy.Page);
    if (await Loaded(window)) Is(await core.ExecuteScriptAsync("all.length") == "1", "it made no chat");
  }

  /// WebSocket and WebRTC do not go through the event with which the host refuses requests (Microsoft names only file, http and https for it), so they are tried for
  /// themselves, against two listeners on this PC. First each listener is reached from here, or its silence would prove nothing. The page's policy covers WebSocket and
  /// not WebRTC, so host/adapter.js takes WebRTC out of every document. An empty frame of the page has a window of its own, so the script here looks there, too.
  static async Task Listeners(Func<string, Task<string>> run) {
    var web = new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback, 0);
    // WebRTC does not use 127.0.0.1, so this one listens on the address that the PC has in its network. Asking for a way to an address sends nothing; 192.0.2.1 is nobody's (RFC 5737).
    string own;
    using (var way = new System.Net.Sockets.UdpClient("192.0.2.1", 9)) own = ((System.Net.IPEndPoint)way.Client.LocalEndPoint).Address.ToString();
    using var stun = new System.Net.Sockets.UdpClient(new System.Net.IPEndPoint(System.Net.IPAddress.Parse(own), 0));
    web.Start();
    try {
      int tcp = ((System.Net.IPEndPoint)web.LocalEndpoint).Port, udp = ((System.Net.IPEndPoint)stun.Client.LocalEndPoint).Port;
      using (var near = new System.Net.Sockets.TcpClient()) {
        await near.ConnectAsync("127.0.0.1", tcp);
        Is(await Until(() => Task.FromResult(web.Pending())), "the listener for WebSocket can be reached");
        web.AcceptTcpClient().Close();
      }
      using (var near = new System.Net.Sockets.UdpClient()) await near.SendAsync([1], 1, own, udp);
      Is(await Until(() => Task.FromResult(stun.Available > 0)), "the listener for WebRTC can be reached");
      System.Net.IPEndPoint? from = null;
      stun.Receive(ref from);
      await run($"window.ws='';try{{const s=new WebSocket('ws://127.0.0.1:{tcp}/');s.onopen=()=>ws='open';s.onerror=()=>ws='closed'}}catch{{ws='closed'}}");
      Is(await Until(async () => await run("ws") == "\"closed\"") && !web.Pending(), "no WebSocket from the page", await run("ws"));
      await run("window.rtc='';window.testFrame=document.body.appendChild(document.createElement('iframe'));window.testKind=window.RTCPeerConnection||testFrame.contentWindow.RTCPeerConnection");
      Is(await run("typeof RTCPeerConnection") == "\"undefined\"", "the page has no WebRTC");
      await run($"if(!testKind)rtc='not there';else try{{const c=new testKind({{iceServers:[{{urls:'stun:{own}:{udp}'}}]}});c.createDataChannel('x');c.createOffer().then(o=>c.setLocalDescription(o)).then(()=>rtc='tries',e=>rtc=e.name)}}catch(e){{rtc=e.name}}");
      await Until(async () => await run("rtc") != "\"\"");
      await Task.Delay(5000);
      Is(stun.Available == 0, "no WebRTC from the page or from an empty frame in it", $"{await run("rtc")}, {stun.Available} bytes came");
      await run("testFrame.remove()");
    }
    finally { web.Stop(); }
  }

  /// Script that has got into the page tries to leave it or to misuse the bridge.
  static async Task Attack(MainWindow window, List<string> refused) {
    if (!await Loaded(window)) return;
    var core = () => window.View.CoreWebView2;
    Task<string> Run(string script) => core().ExecuteScriptAsync(script);
    await Run("window.seen=[];window.was=receive;receive=v=>{seen.push(v);was(v)}");
    async Task<string> Rooms() {
      await Run("seen.length=0;webkit.messageHandlers.bridge.postMessage('{\"action\":\"load\"}')");
      return await Until(async () => await Run("seen.some(v=>v.rooms)") == "true") ? await Run("seen.find(v=>v.rooms).rooms.length") : "no answer";
    }
    await Run("window.font='';document.fonts.load('16px KaTeX_Main').then(f=>font=f.length?'ready':'none',()=>font='failed')");
    Is(await Until(async () => await Run("font") == "\"ready\""), "the formula font of the page loads");
    var parts = await Run("[typeof katex,typeof marked,typeof DOMPurify,typeof hljs].every(t=>t!='undefined')&&document.querySelectorAll('svg').length>10&&[...document.images].every(i=>i.naturalWidth>0)");
    Is(parts == "true", "the page has its libraries, icons and pictures", await Run("document.querySelectorAll('svg').length") + " icons");
    var before = await Rooms();
    Is(before == "1", "the page loads and gets its chats", before);

    async Task Try(string name, string script, string? expect) {
      refused.Clear();
      await Run(script);
      var ok = expect == null || await Until(() => Task.FromResult(refused.Contains(expect!)));
      if (expect == null) await Task.Delay(1500);
      Is(ok && Policy.IsPage(core().Source), name, string.Join(", ", refused));
    }
    await Try("cannot go to a site", "location.href='https://example.com/'", "address");
    await Try("cannot go to a file", "location.href='https://app.denbox.example/page.js'", "address");
    await Try("cannot open a window", "window.open('https://example.com/')", "new window");
    await Try("a message that is not text", "chrome.webview.postMessage({action:'new'})", "message: not_json");
    await Try("a message that is too large", "chrome.webview.postMessage('x'.repeat(2000000))", "message: too_large");
    await Try("an unknown action", "chrome.webview.postMessage('{\"action\":\"eval\"}')", "message: unknown_action");
    await Try("a page inside the page has no bridge", "{const f=document.createElement('iframe');f.src='data:text/html,'+encodeURIComponent('<script>try{chrome.webview.postMessage(\\'{\"action\":\"new\"}\\')}catch{}try{parent.webkit.messageHandlers.bridge.postMessage(\\'{\"action\":\"new\"}\\')}catch{}</'+'script>');document.body.append(f)}", null);
    await Try("a site inside the page stays closed", "{const f=document.createElement('iframe');f.src='https://example.com/';document.body.append(f)}", null);
    await Run("window.net='';fetch('https://example.com/').then(()=>net='open',()=>net='closed')");
    Is(await Until(async () => await Run("net") == "\"closed\""), "no network from the page");
    await Listeners(Run);
    var after = await Rooms();
    Is(after == before, "still works, and nothing was made", after);
  }
}
