using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Denbox;

/// The window: one WebView2 that shows the app's own page, and the wires between that page and the service.
sealed class MainWindow : Form {
  const string Readable = "*.pdf;*.docx;*.xlsx;*.pptx;*.txt;*.md;*.csv;*.bat;*.bmp;*.c;*.cpp;*.cs;*.css;*.go;*.h;*.heic;*.heif;*.hpp;*.html;*.ini;*.java;*.jpeg;*.jpg;*.js;*.json;*.jsx;*.kt;*.log;*.lua;*.markdown;*.mjs;*.php;*.png;*.ps1;*.py;*.r;*.rb;*.rs;*.scss;*.sh;*.sql;*.swift;*.tex;*.tif;*.tiff;*.toml;*.ts;*.tsv;*.tsx;*.webp;*.xml;*.yaml;*.yml;*.zsh";
  const string Named = "*.pdf;*.txt;*.md;*.csv;*.docx;*.xlsx;*.pptx;*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff;*.heic;*.heif";
  readonly Paths paths;
  readonly Log log;
  readonly Contract contract = new();
  readonly List<long> restarts = [], reloads = [], graphics = [];   // when the service was started again, when the page was loaded again after a crash, and when the part that draws was lost, in milliseconds
  Service service;
  bool shown, stuck, inSight = true;   // stuck: the page keeps crashing, and only the button goes on
  internal readonly WebView2 View = new() { Dock = DockStyle.Fill };
  // Covers the empty window until the page has the chats. The first start of WebView2 on a PC can take several seconds.
  readonly Label opening = new() { Dock = DockStyle.Fill, Text = "Opening DENBOX AI…", TextAlign = ContentAlignment.MiddleCenter, Font = new Font("Segoe UI", 12) };
  internal readonly Button Fresh = new() { Dock = DockStyle.Bottom, Text = "Open a new chat", Visible = false };
  internal bool Failed;
  internal string LogFile => paths.LogFile;
  string? picking;   // the action whose file window is open
  readonly Watch watch = new();
  readonly System.Windows.Forms.Timer clock = new() { Interval = Watch.Every };   // runs only while something is on its way
  bool answering;   // an answer is being written
  internal bool BackupRuns;   // a backup is being written
  internal bool Unsaved;   // the page has changes that are not saved, in a 3D scene
  internal Func<string, bool>? MayClose;   // the tests answer here whether the window may close
  static readonly string[] Editing = ["undo", "redo", "cut", "copy", "paste", "pasteAsPlainText", "pasteAndMatchStyle", "selectAll", "spellCheck"];
  readonly CompControl comp;   // a task in the window of another program
  readonly RestWindow rest;    // what “Do the rest” shows in another program
  internal static Func<ITarget> Windows = () => new DesktopTarget();   // the tests put made-up ones here
  internal static Func<string[]> Near = DesktopTarget.Open;   // and here which programs are open
  string[] near = [];   // the programs that had a window when ours came to the front the last time: whoever opens another one leaves ours for it
  int looks;
  internal string Limiter = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "PerfLimiter", "PerfLimiter.exe");   // where its installer puts it
  internal Action<string>? Linked;   // and here which address
  internal Action<string>? Opened;   // the tests hear here what would be opened, and then nothing is
  internal event Action<string>? Refused, Picked;   // for the tests: why a message or an address was not let through, and the file a person chose

  public MainWindow(Paths paths, Log log) {
    this.paths = paths; this.log = log;
    comp = new(Windows(), contract, (action, body) => service!.Send(action, body), json => ToPage(json), log.Write) { Keys = StopKeys };
    rest = new(Windows(), (action, body) => service!.Send(action, body), text => Notice(text), log.Write);   // with a reading of its own, so that a task in another window keeps its numbers
    service = Connect();
    clock.Tick += (_, _) => LookAfter();
    Text = "DENBOX AI";
    try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (ArgumentException) { }   // it does not take a path on another computer
    StartPosition = FormStartPosition.CenterScreen;
    Controls.Add(View);
    Fresh.Click += (_, _) => NewChat();
    opening.Controls.Add(Fresh);
    Controls.Add(opening);
    opening.BringToFront();
  }

  Service Connect() {
    var made = new Service(paths, contract, log);
    made.Pages += pages => OnWindow(() => { if (made == service) foreach (var p in pages) if (Heard(p) && p.TryGetProperty("openFile", out var file)) OpenCopy(file.GetString()); else if (p.TryGetProperty("openLink", out var link)) OpenLink(link.GetString()); else if (p.TryGetProperty("tabFolder", out _)) OpenExtension(); else if (!comp.FromService(p) && !rest.FromService(p)) ToPage(p.GetRawText(), p.TryGetProperty("rooms", out _)); });
    made.Ended += why => OnWindow(() => { if (made == service) Ended(why); });
    return made;
  }

  /// Notes whether a backup is being written, and calls from the taskbar when something that the person waits for has happened while another program is in front. Always true, so that it can stand in a condition.
  bool Heard(JsonElement page) {
    if (page.TryGetProperty("agent", out var a) && a.ValueKind == JsonValueKind.Object && a.TryGetProperty("news", out var news) && news.ValueKind == JsonValueKind.String && news.GetString() != "" && ActiveForm == null) {
      var call = new Flash { Size = (uint)Marshal.SizeOf<Flash>(), Window = Handle, How = 2, Times = 3 };   // FLASHW_TRAY: only the button in the taskbar
      FlashWindowEx(ref call);
    }
    if (page.TryGetProperty("working", out var w)) BackupRuns = w.ValueKind == JsonValueKind.Object && w.TryGetProperty("saving", out var s) && s.ValueKind == JsonValueKind.True;
    if (page.TryGetProperty("rows", out _)) answering = false;
    else if (page.TryGetProperty("stream", out _) || page.TryGetProperty("status", out _)) { answering = true; clock.Start(); }
    return true;
  }

  /// See Watch. The answer to a “beat” is empty: only that it comes counts.
  void LookAfter() {
    if (Failed) { clock.Stop(); return; }
    switch (watch.Next(Net48.Now, service.Heard, service.Open, answering)) {
      case Look.Rest: clock.Stop(); break;
      case Look.Ask: try { service.Send("beat", JsonSerializer.SerializeToElement(new { action = "beat" })); } catch (Fault) { } break;   // so much waits already that there is no need for one more
      case Look.Tell: Notice("DENBOX AI does not answer at the moment. It is watched, and started again if it stays silent. What you write stays in the message box."); break;
      case Look.End: service.End(); break;
    }
  }

  /// A service that stops by itself is started again, three times in five minutes at most: after that something is really wrong.
  void Ended(string why) {
    if (Failed) return;
    if (why == "store") { Fail("Your chats could not be opened. Close other copies of DENBOX AI, check that the disk has free space, and try again."); return; }
    if (why == "restore") { Fail(CutOff.Replace("{data}", paths.Data)); return; }
    if (why is "version" or "sent version") { Fail("The parts of this copy of DENBOX AI do not belong together. Install DENBOX AI again; your chats are kept."); return; }
    restarts.RemoveAll(at => Net48.Now - at > 300_000);
    if (restarts.Count == 3) { Fail(Stopped); return; }
    restarts.Add(Net48.Now);
    BackupRuns = answering = false;
    var task = comp.Session;
    comp.Drop();
    if (task != null) ToPage(JsonSerializer.Serialize(new { comp = new { session = task, state = "failed", result = new { met = "no", said = "A part of DENBOX AI stopped, so the task ended. Look at the window yourself." } } }));
    service.Dispose();   // also ends what it had started
    service = Connect();
    try {
      service.Start();
      var (action, _, body) = contract.Page("{\"action\":\"load\"}");
      service.Send(action, body);
      clock.Start();
    }
    catch (Exception x) when (x is System.ComponentModel.Win32Exception or IOException or InvalidOperationException or Fault) {
      log.Write("restart failed: " + x.GetType().Name);
      Fail(Stopped);
      return;
    }
    log.Write("service started again");
    Notice("A part of DENBOX AI stopped and was started again. Check your last step, and do it again if it is missing.", "restart", picking);
  }

  const string Stopped = "A part of DENBOX AI stopped working. Your saved chats are safe. Open DENBOX AI again.";

  /// A restore was cut off and its note cannot be read, so the app cannot go on with it or take it back by itself.
  internal const string CutOff = "Restoring a backup was interrupted, so DENBOX AI stays closed for now. Nothing was deleted. Your data is in these two folders:\n\n" +
    "{data}\n{data}\\Backups\n\n" +
    "To go back to the state before:\n" +
    "1. Move the folder \"restore-pending\" out of the first folder, for example to the desktop.\n" +
    "2. In Backups, open the newest folder whose name begins with \"before-restore\". Move everything in it to the first folder. If Windows asks, replace the files there.\n" +
    "3. Open DENBOX AI. Some files from the backup may still be there as well.\n\n" +
    "If you want the backup after all, do these steps first. Then restore the backup again in DENBOX AI.";

  /// For the tests: what the service has not answered.
  internal string Unanswered => string.Join(", ", service.Unanswered);

  /// For the tests: ends the service as a crash would.
  internal void Crash() { using var p = System.Diagnostics.Process.GetProcessById(service.Id); p.Kill(); }

  /// For the tests: which program the service is.
  internal int ServiceId => service.Id;

  /// So many points of the page as pixels, but never more than the screen has where the window is.
  Size Room(int width, int height, int dots) {
    var most = Screen.FromHandle(Handle).WorkingArea.Size;
    return new Size(Math.Min(width * dots / 96, most.Width), Math.Min(height * dots / 96, most.Height));
  }

  /// The smallest size belongs to one screen. Windows Forms keeps it when the window comes to one with another scaling, and there the message box could be out of reach.
  void Fit(int dots) { MinimumSize = Room(760, 540, dots); Fresh.Height = 56 * dots / 96; }

  protected override void OnDpiChanged(DpiChangedEventArgs e) {
    MinimumSize = Size.Empty;
    base.OnDpiChanged(e);
    Fit(e.DeviceDpiNew);
  }

  [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);

  /// The page cannot tell by itself that its window lies in the taskbar, where nobody sees an answer.
  protected override void OnSizeChanged(EventArgs e) {
    base.OnSizeChanged(e);
    if (inSight == (WindowState != FormWindowState.Minimized)) return;
    inSight = !inSight;
    ToPage(JsonSerializer.Serialize(new { inSight }));
  }

  protected override async void OnLoad(EventArgs e) {
    base.OnLoad(e);
    var dots = (int)GetDpiForWindow(Handle);   // of the screen it opens on, which need not be the main one
    Fit(dots);
    Size = Room(1230, 790, dots);
    CenterToScreen();
    try {
      service.Start();
      var options = new CoreWebView2EnvironmentOptions { IsCustomCrashReportingEnabled = true };   // crash files stay on this PC
      var drawn = await CoreWebView2Environment.CreateAsync(null, paths.WebView, options);
      log.Write("web view found");
      await View.EnsureCoreWebView2Async(drawn);
      log.Write("web view started");   // the first start on a PC can take long, and the log says which part did
      await Prepare(View.CoreWebView2);
      View.CoreWebView2.Navigate(Policy.Page);
    }
    catch (Exception x) {   // nothing above this method could catch it
      if (IsDisposed || Disposing) return;   // closed while it was still starting
      log.Write("start failed: " + x.GetType().Name);
      Fail("DENBOX AI could not start. Restart the PC and try again. If it still fails, install DENBOX AI again; your chats are kept.");
    }
  }

  /// A page that crashes is loaded again, three times in a minute at most: after that the open chat may be the cause, so a new one is offered.
  void PageCrashed(CoreWebView2 core) {
    Unsaved = false;   // they are gone
    reloads.RemoveAll(at => Net48.Now - at > 60_000);
    if (reloads.Count < 3) { reloads.Add(Net48.Now); core.Reload(); return; }
    log.Write("web view: keeps crashing");
    shown = false; stuck = true;
    opening.Text = "DENBOX AI could not show this chat. It is saved, and nothing was deleted.";
    Fresh.Show();
    opening.Show();
    opening.BringToFront();
    Fresh.Focus();
  }

  /// The program that draws, also the 3D scenes, was lost: a driver was updated or crashed. WebView2 starts it again by itself, and the page draws its scene anew when it hears of it
  /// (webglcontextlost and webglcontextrestored, scene/gl.mjs), so nothing is loaded again here, which would take away what is not saved. If it goes on, the person hears what helps.
  void GraphicsLost() {
    graphics.RemoveAll(at => Net48.Now - at > 300_000);
    graphics.Add(Net48.Now);
    if (graphics.Count != 3) return;
    Notice("The graphics of this PC have stopped several times. In a 3D scene, choose Lightweight. An update of the graphics driver can help, too.", "graphics");
  }

  void NewChat() {
    Try(() => {
      var (action, _, body) = contract.Page("{\"action\":\"new\"}");
      service.Send(action, body);
      reloads.Clear(); stuck = false;
      Fresh.Hide();
      opening.Text = "Opening DENBOX AI…";
      View.CoreWebView2.Reload();
    });
  }

  /// Everything the page does not need is off, and only its own address may open.
  async Task Prepare(CoreWebView2 core) {
    var s = core.Settings;
    s.AreHostObjectsAllowed = s.AreDevToolsEnabled = s.AreDefaultScriptDialogsEnabled = s.IsStatusBarEnabled = false;
    s.AreBrowserAcceleratorKeysEnabled = s.IsGeneralAutofillEnabled = s.IsPasswordAutosaveEnabled = false;
    s.IsSwipeNavigationEnabled = s.IsBuiltInErrorPageEnabled = s.IsZoomControlEnabled = false;   // the page offers its own sizes, and Ctrl with the wheel would go past them
    s.IsReputationCheckingRequired = false;   // SmartScreen would ask Microsoft about addresses; this window opens none

    core.NavigationStarting += (_, e) => { if (!Policy.IsPage(e.Uri)) { e.Cancel = true; Refuse("address"); } };
    core.FrameNavigationStarting += (_, e) => { if (!Policy.Frame(e.Uri)) { e.Cancel = true; Refuse("frame address"); } };
    core.NewWindowRequested += (_, e) => { e.Handled = true; Refuse("new window"); };
    core.LaunchingExternalUriScheme += (_, e) => { e.Cancel = true; Refuse("other program"); };
    core.DownloadStarting += (_, e) => { e.Cancel = true; Refuse("download"); };
    core.PermissionRequested += (_, e) => { e.State = CoreWebView2PermissionState.Deny; Refuse("permission"); };
    core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All, CoreWebView2WebResourceRequestSourceKinds.All);
    core.WebResourceRequested += (_, e) => {
      if (Policy.Resource(e.Request.Uri)) return;
      e.Response = core.Environment.CreateWebResourceResponse(null, 403, "Blocked", "");
      Refuse("network");
    };
    // The menu of WebView2 has Reload, Print and Save as, too. Reload would take away what was not sent yet; here only what is for text stays.
    core.ContextMenuRequested += (_, e) => {
      for (var n = e.MenuItems.Count - 1; n >= 0; n--) if (!Editing.Contains(e.MenuItems[n].Name)) e.MenuItems.RemoveAt(n);
      if (e.MenuItems.Count == 0) e.Handled = true;
    };
    core.ContentLoading += (_, _) => Unsaved = false;   // another page, or the same one anew
    core.ContentLoading += (_, _) => comp.Drop();   // the service hears of it itself, when the page asks for the chats
    core.WebMessageReceived += FromPage;
    core.ProcessFailed += (_, e) => {
      log.Write("web view: " + e.ProcessFailedKind);
      if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) PageCrashed(core);
      else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.GpuProcessExited) GraphicsLost();
      else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) Fail("The part of DENBOX AI that draws the window stopped working. Your saved chats are safe. Open DENBOX AI again.");
    };

    core.SetVirtualHostNameToFolderMapping(Policy.Host, paths.Web, CoreWebView2HostResourceAccessKind.Deny);
    using var reader = new StreamReader(typeof(MainWindow).Assembly.GetManifestResourceStream("adapter.js")!);
    await core.AddScriptToExecuteOnDocumentCreatedAsync(reader.ReadToEnd().Replace("'PAGE'", $"'{Policy.Page}'"));
  }

  void FromPage(object? sender, CoreWebView2WebMessageReceivedEventArgs e) {
    if (!Policy.IsPage(e.Source)) { Refuse("message from another page"); return; }
    Try(() => {
      string text;
      try { text = e.TryGetWebMessageAsString(); } catch (ArgumentException) { throw new Fault("not_json"); }
      var (action, by, body) = contract.Page(text);
      // Written in full: a window has its own property named Owner.
      if (action is "compControl" or "compPlan" or "compStop") comp.FromPage(action, body);
      else if (by == Denbox.Owner.Service) {
        try { service.Send(action, action == "ask" && near.Length > 0 ? contract.Added(body, "apps", near) : body); clock.Start(); }
        catch (Fault) when (action == "ask" && body.TryGetProperty("mid", out var mid) && mid.ValueKind == JsonValueKind.String) {   // the page still has the text and puts it back
          ToPage(JsonSerializer.Serialize(new { reply = new { receipt = new { mid = mid.GetString(), status = "rejected" } } }));
          throw;
        }
      }
      else if (by == Denbox.Owner.Picked) BeginInvoke(() => Pick(action, body));   // afterwards: WebView2 allows no waiting window inside its events
      else if (action == "copy") Copy(body.GetProperty("text").GetString()!);
      else if (action == "perflimiter") BeginInvoke(() => PerfLimiter(body.GetProperty("show").ValueEquals("app")));
      else if (action == "zoom") View.ZoomFactor = Math.Min(200, Math.Max(100, body.GetProperty("percent").GetInt32())) / 100.0;   // the page offers 100 to 200 %
      else if (action == "edited") Unsaved = body.GetProperty("n").GetInt64() == 1;
      else if (action == "openData") BeginInvoke(OpenData);
      else if (action == "close") BeginInvoke(Close);
    });
  }

  void Try(Action what) {
    try { what(); }
    catch (Fault x) {
      Refuse("message: " + x.Code);
      Notice(x.Code switch {
        "too_large" => "That is too large to send at once.",
        "busy" => "DENBOX AI is still busy. Try again in a moment.",
        _ => "That did not work."
      });
    }
  }

  /// Lets the person choose the file, and sends the message on with its path.
  void Pick(string action, JsonElement body) {
    if (picking != null) return;   // pressed twice
    picking = action;
    try {
      if (action == "restFolder") {
        using var folder = new FolderBrowserDialog { Description = "Choose where the copies go. No file there is replaced.", ShowNewFolderButton = true };
        if (folder.ShowDialog(this) != DialogResult.OK) { RestAsBefore(body); return; }
        Picked?.Invoke(folder.SelectedPath);
        Try(() => service.Send(action, contract.Picked(action, body, [folder.SelectedPath])));
        return;
      }
      var html = body.TryGetProperty("format", out var format) && format.ValueKind == JsonValueKind.String && format.ValueEquals("html");
      using FileDialog window = action switch {
        // The endings of files.KNOWN in service/files.py; tests/test_attach.py compares them.
        "stage" => new OpenFileDialog { Title = "Attach files", Multiselect = contract.Several(action), Filter = "Documents, tables, text and pictures|" + Readable + "|All files (*.*)|*.*" },
        "knowledgeAdd" => new OpenFileDialog { Title = "Add to Knowledge", Multiselect = contract.Several(action), Filter = "Documents and pictures|*.pdf;*.docx;*.txt;*.md;*.csv;*.pptx;*.xlsx;*.png;*.jpg;*.jpeg" },
        "modelPick" => new OpenFileDialog { Title = "Choose a model", Filter = "GGUF models (*.gguf)|*.gguf" },
        "modelCheck" => new OpenFileDialog { Title = "Check a model", Filter = "GGUF models (*.gguf)|*.gguf|All files (*.*)|*.*" },
        "backupMake" => new SaveFileDialog { Title = "Save a backup", FileName = $"DENBOX backup {DateTime.Now:yyyy-MM-dd}.zip", Filter = "Backups (*.zip)|*.zip" },
        "backupRestore" => new OpenFileDialog { Title = "Restore a backup", Filter = "Backups (*.zip)|*.zip|All files (*.*)|*.*" },
        "modelReport" => new SaveFileDialog { Title = "Save the model report", FileName = "DENBOX model report.txt", Filter = "Text (*.txt)|*.txt" },
        "healthReport" => new SaveFileDialog { Title = "Save the report", FileName = "DENBOX report.txt", Filter = "Text (*.txt)|*.txt" },
        "engineSave" => new SaveFileDialog { Title = "Save what DENBOX remembers", FileName = "What DENBOX remembers.json", Filter = "What is remembered (*.json)|*.json" },
        "importChats" => new OpenFileDialog { Title = "Import chats", Filter = "Exported chats (*.json)|*.json|All files (*.*)|*.*" },
        "saveText" or "memoryExport" => Saving(action),
        "linkedSource" => new OpenFileDialog { Title = "Replace a source", Filter = "Text, tables and documents|*.txt;*.md;*.csv;*.tsv;*.pdf;*.docx;*.xlsx;*.pptx" },
        "linkedSave" => Document(body),
        // The endings of IMPORTS in scene_store.py; tests/test_scene.py compares them.
        "sceneImport" => new OpenFileDialog { Title = "Bring a file into the scene", Filter = "Scenes, models, points and pictures|*.glb;*.ply;*.xyz;*.png;*.jpg;*.jpeg;*.json" },
        "sceneSave" => Scene(body),
        // The kinds of restdesk.KINDS, and pictures, which the reader here recognises; tests/test_rest.py compares them.
        "restPick" => new OpenFileDialog { Title = body.GetProperty("op").ValueEquals("learn") ? "Choose files that you have already named well" : "Choose the files that should get better names", Multiselect = contract.Several(action), Filter = "Documents, tables, text and pictures|" + Named },
        "restRule" => new OpenFileDialog { Title = "Choose a rule file of DENBOX", Filter = "Rules (*.json)|*.json" },
        "exportChats" => new SaveFileDialog { Title = "Export chats", FileName = "DENBOX chats.json", Filter = "Exported chats (*.json)|*.json" },
        _ => new SaveFileDialog { Title = "Export conversation", FileName = html ? "Conversation.html" : "Conversation.md", Filter = html ? "Web page (*.html)|*.html" : "Markdown (*.md)|*.md" }
      };
      window.RestoreDirectory = true;   // otherwise a USB stick or a folder stays in use as long as the app is open
      // The first ending of the list. Without it a name with a date in it, such as "backup 23.12.2026", would get none, and Restore would not show the file.
      if (window is SaveFileDialog) window.DefaultExt = Regex.Match(window.Filter, @"\|\*\.(\w+)").Groups[1].Value;
      if (window.ShowDialog(this) != DialogResult.OK) {
        if (action is "modelPick" or "modelCheck" or "modelReport" or "knowledgeAdd") ToPage(JsonSerializer.Serialize(new { dev = new { id = body.GetProperty("id").GetInt64(), ok = new { } } }));   // the page waits for an answer
        if (action == "engineSave") ToPage(JsonSerializer.Serialize(new { dev = new { id = body.GetProperty("id").GetInt64(), ok = new { saved = false } } }));
        if (action is "restPick" or "restRule") RestAsBefore(body);
        if (action == "sceneImport") ToPage(JsonSerializer.Serialize(new { scene = new { imported = new { id = body.GetProperty("id").GetInt64(), cancelled = true } } }));
        if (action == "sceneSave") {
          ToPage(JsonSerializer.Serialize(new { scene = new { saved = new { id = body.GetProperty("id").GetInt64(), format = body.GetProperty("format").GetString(), cancelled = true } } }));
          // What came in parts lies in the service. Beginning it again with nothing lets go of it.
          if (body.TryGetProperty("part", out var part) && part.ValueKind == JsonValueKind.Number)
            Try(() => { var (free, _, nothing) = contract.Page($"{{\"action\":\"scenePart\",\"part\":{part.GetInt64()},\"at\":0,\"data\":\"\",\"last\":true}}"); service.Send(free, nothing); });
        }
        if (action == "healthReport") ToPage(JsonSerializer.Serialize(new { dev = new { id = body.GetProperty("id").GetInt64(), error = "No report was saved." } }));   // the page waits for it
        return;
      }
      foreach (var name in window.FileNames) Picked?.Invoke(name);
      Try(() => service.Send(action, contract.Picked(action, body, window.FileNames)));
    }
    finally { picking = null; }
  }

  /// Nothing was picked, so the page gets “Do the rest” as it is.
  void RestAsBefore(JsonElement body) => Try(() => { var (view, _, asked) = contract.Page($"{{\"action\":\"rest\",\"id\":{body.GetProperty("id").GetInt64()},\"op\":\"view\"}}"); service.Send(view, asked); });

  /// The window for one document of a project. The page names only the kind, and an unknown one is refused by the service.
  static SaveFileDialog Document(JsonElement body) {
    var format = body.GetProperty("format");
    var (name, ending) = format.ValueEquals("budget.xlsx") ? ("Budget", "xlsx") : format.ValueEquals("slides.pptx") ? ("Slides", "pptx")
      : format.ValueEquals("invitation.html") ? ("Invitation", "html") : ("Invitation", "docx");
    return new() { Title = "Save the document", FileName = $"{name}.{ending}", Filter = $"{ending.ToUpperInvariant()} files (*.{ending})|*.{ending}" };
  }

  /// The window for a file of a 3D scene. The page names only the kind, and an unknown one is refused by the service.
  static SaveFileDialog Scene(JsonElement body) {
    var format = body.GetProperty("format");
    var (title, name, filter) = format.ValueEquals("png") ? ("Save the picture", "Scene.png", "Pictures (*.png)|*.png")
      : format.ValueEquals("glb") ? ("Save the 3D model", "Scene.glb", "3D models (*.glb)|*.glb")
      : format.ValueEquals("frames") ? ("Save the frames", "Scene frames.zip", "Numbered pictures (*.zip)|*.zip")
      : ("Save the scene", "Scene.denbox-scene.json", "DENBOX scenes (*.json)|*.json");
    return new() { Title = title, FileName = name, Filter = filter };
  }

  /// The windows for one answer, and for the notes with the settings of the characters. The names are those of the Mac app.
  static SaveFileDialog Saving(string action) => action == "saveText"
    ? new() { Title = "Save the answer", FileName = "Answer.md", Filter = "Markdown (*.md)|*.md|Text (*.txt)|*.txt" }
    : new() { Title = "Export notes", FileName = "DENBOX notes and character settings.json", Filter = "Notes (*.json)|*.json" };

  /// Opens a source of an answer in the person's own browser, after a press on it.
  void OpenLink(string? address) {
    if (!Policy.Link(address)) { Notice("This address was not opened."); return; }
    try { Linked?.Invoke(address!); if (Linked == null) { var start = new ProcessStartInfo(address!) { UseShellExecute = true }; Process.Start(start)?.Dispose(); } }
    catch (Exception x) when (x is Win32Exception or FileNotFoundException) { Notice("Windows did not open the page. It may have no browser set."); }
  }

  /// Opens our own copy of a document of Knowledge in the program that Windows has for it. Only a name that the service gives to such a copy is opened, only from
  /// that folder, and no kind of file that is a program. The window does it and not the service, because everything the service starts ends with it.
  void OpenCopy(string? name) {
    var file = Path.Combine(paths.Data, "knowledge", "originals", name ?? "");
    var said = "This document could not be opened. Windows may have no program for this kind of file.";
    if (name != null && Regex.IsMatch(name, @"\A[0-9a-f]{24}\.(pdf|docx|txt|md|csv|pptx|xlsx|png|jpe?g)\z") && File.Exists(file) && !File.GetAttributes(file).HasFlag(FileAttributes.ReparsePoint))
      try { Opened?.Invoke(file); if (Opened == null) { var start = new ProcessStartInfo(file) { UseShellExecute = true }; Process.Start(start)?.Dispose(); } return; }
      catch (Exception x) when (x is Win32Exception or FileNotFoundException) { }
    Notice(said);
  }

  /// Shows the folder with the chats in File Explorer. The page asks for it, but never says which folder.
  void OpenData() => ShowFolder(paths.Data);

  void ShowFolder(string place) {
    var folder = place + Path.DirectorySeparatorChar;   // with the sign at its end it can only be a folder
    try { Opened?.Invoke(folder); if (Opened == null) { var start = new ProcessStartInfo(folder) { UseShellExecute = true }; Process.Start(start)?.Dispose(); } }
    catch (Exception x) when (x is Win32Exception or FileNotFoundException) { Notice("Windows did not open the folder. It is " + place); }
  }

  /// Shows the folder with the extension for Chrome and Edge, which the person chooses there (docs/BROWSER-TAB.md). The service asks for it after a press, and never says which folder.
  internal void OpenExtension() {
    var folder = Path.Combine(paths.Data, "shared-tab", "extension");
    if (!Directory.Exists(folder) || new[] { folder, Path.Combine(paths.Data, "shared-tab") }.Any(f => new DirectoryInfo(f).Attributes.HasFlag(FileAttributes.ReparsePoint))) { Notice("The folder with the extension is not there. Allow the browser again in Preferences, Privacy."); return; }
    ShowFolder(folder);
  }

  /// Opens PerfLimiter as a click on its icon does, or the page to get it, after the person has pressed the button for that. PerfLimiter is a separate app.
  /// It is never started with a switch, because most of them change the PC, and nothing is asked of it (docs/proposals/perflimiter.md).
  void PerfLimiter(bool app) {
    var said = app ? "open" : "page";
    if (app && !File.Exists(Limiter)) said = "missing";
    else
      try {
        var start = app ? new ProcessStartInfo(Limiter) { WorkingDirectory = Path.GetDirectoryName(Limiter)! } : new ProcessStartInfo("https://github.com/OpenIteration/PerfLimiter-Windows/releases");
        start.UseShellExecute = true;
        Process.Start(start)?.Dispose();
      }
      catch (Exception x) when (x is Win32Exception or FileNotFoundException) { said = "failed"; }   // Windows or the person said no, or there is no browser
    ToPage(JsonSerializer.Serialize(new { perflimiter = said }));
  }

  void Copy(string text) {
    var done = false;
    try { if (text.Length > 0) { Clipboard.SetText(text); done = Clipboard.GetText() == text; } } catch (ExternalException) { }   // another program holds the clipboard
    ToPage(JsonSerializer.Serialize(new { notice = done ? "Copied" : "Copying did not work. Select the text and copy it yourself.", copied = done ? text : "" }));
  }

  /// With `stay` the page shows it until the person has read it. `picking`: a request that is still to be answered, because its file window is open (host/adapter.js).
  void Notice(string text, string? stay = null, string? picking = null) => ToPage(JsonSerializer.Serialize(new { notice = text, stay, picking }));

  void ToPage(string json, bool chats = false) {
    if (stuck || View.CoreWebView2 is not { } core || !Policy.IsPage(core.Source)) return;
    core.PostWebMessageAsJson(json);
    if (shown || !chats) return;
    shown = true;
    log.Write("page has the chats");   // the end of the start: from here on the page can be used
    opening.Hide();
    View.Focus();
    if (OneCopy.Open) Notice("Other people who use this PC, or this disk, may be able to open your chats here: the folder with them could not be closed to others.", "rights");
  }

  void Refuse(string what) { log.Write("refused " + what); Refused?.Invoke(what); }

  void OnWindow(Action what) {
    try { if (IsHandleCreated && !IsDisposed) BeginInvoke(what); } catch (InvalidOperationException) { }   // the window closed in between
  }

  void Fail(string text) {
    if (Failed || IsDisposed) return;
    Failed = true;
    log.Write("closing after a failure");
    MessageBox.Show(this, text, "DENBOX AI", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    Close();
  }

  protected override void WndProc(ref Message m) {
    if (m.Msg == 0x218 && (long)m.WParam == 4) try { comp.Drop(); service.Sleep(); } catch (Fault) { }   // WM_POWERBROADCAST, PBT_APMSUSPEND
    if (m.Msg == 0x2B1 && (long)m.WParam == 7) Try(() => comp.End("lock"));   // WM_WTSSESSION_CHANGE, WTS_SESSION_LOCK
    if (m.Msg == 0x312 && (long)m.WParam == StopKey) Try(() => comp.End("stop"));   // WM_HOTKEY
    base.WndProc(ref m);
  }

  // Stop also works while the other program has the keyboard. F10 with Ctrl and Alt writes no sign on any keyboard, and it is only taken while a task goes on.
  const int StopKey = 1;
  string StopKeys(bool on) {
    if (on) return RegisterHotKey(Handle, StopKey, 0x4003, 0x79) ? "Ctrl+Alt+F10" : "";   // Alt and Ctrl, once for each press
    UnregisterHotKey(Handle, StopKey);
    return "";
  }

  /// Looks beside the window which programs are open, so that no question waits for it.
  protected override void OnActivated(EventArgs e) {
    base.OnActivated(e);
    var mine = ++looks;
    _ = Task.Run(() => {
      string[] found;
      try { found = Near(); } catch (Win32Exception) { found = []; }
      OnWindow(() => { if (mine == looks) near = found; });
    });
  }

  protected override void OnHandleCreated(EventArgs e) {
    base.OnHandleCreated(e);
    WTSRegisterSessionNotification(Handle, 0);   // Windows then says when the PC is locked
  }

  protected override void OnHandleDestroyed(EventArgs e) {
    WTSUnRegisterSessionNotification(Handle);
    base.OnHandleDestroyed(e);
  }

  [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window, int id, uint with, uint key);
  [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window, int id);
  [StructLayout(LayoutKind.Sequential)] struct Flash { public uint Size; public IntPtr Window; public uint How, Times, Pause; }
  [DllImport("user32.dll")] static extern bool FlashWindowEx(ref Flash call);
  [DllImport("wtsapi32.dll")] static extern bool WTSRegisterSessionNotification(IntPtr window, int which);
  [DllImport("wtsapi32.dll")] static extern bool WTSUnRegisterSessionNotification(IntPtr window);

  bool asking;   // the question is on screen; an installer or a second start asks to close again and again meanwhile

  /// Closing ends a backup that is being written, and what is not saved in a 3D scene is lost, so the person is asked, once. Not when Windows itself ends: that may not wait.
  protected override void OnFormClosing(FormClosingEventArgs e) {
    var text = (BackupRuns ? "A backup is still being saved. If you close DENBOX AI now, there will be no backup.\n\n" : "")
      + (Unsaved ? "A 3D scene has changes that are not saved. If you close DENBOX AI now, they are lost.\n\n" : "") + "Close it anyway?";
    if ((BackupRuns || Unsaved) && !Failed && e.CloseReason == CloseReason.UserClosing) {
      if (asking) e.Cancel = true;
      else try {
        asking = true;
        e.Cancel = !(MayClose?.Invoke(text) ?? MessageBox.Show(this, text, "DENBOX AI", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes);
      }
      finally { asking = false; }
    }
    base.OnFormClosing(e);   // after the question, because OneCopy stops listening here when the window really closes
  }

  protected override void OnFormClosed(FormClosedEventArgs e) {
    comp.Dispose();
    clock.Dispose();
    service.Dispose();   // the service saves what was typed last
    base.OnFormClosed(e);
  }
}
