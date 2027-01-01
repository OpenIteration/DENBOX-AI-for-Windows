using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Denbox;

// `DENBOX AI.exe --pages`: a browser window that the agent of the chat can read and use, and that the person can take over. It takes one JSON request per line on
// stdin and answers on stdout, as browser/main.swift of the Mac app does, with the same host/page.js. What the agent may do is decided by the program that drives it
// (browse.py); this one adds what only a browser can keep: https only, no private addresses, no leaving the allowed sites.
//
// What is not as on the Mac, and why:
// - Files are never saved. On the Mac the person is asked where to; here each download is stopped, and a note says so.
// - The window is always out of sight until `front`, also without DENBOX_BROWSER_QUIET. Only this program's chat uses it.
// - DENBOX_BROWSER_TEST counts only in the test program (tests/host/Checks.cs). The program that is given out never looks at it.
// - A mouse press or key inside a page is not seen here, because Edge's own process gets it. Its word for it is used instead: IsUserInitiated, which a script cannot set.
// - A form that a page's script sends to a second window by form.submit() looks like a link here, so its address opens without what was in the form.
//   Forms that are sent in the usual way go from this window, as on the Mac.
// - A page that could not be loaded takes the place of the one before it. Its address is then told as "", so that nobody takes an error for a page.
// - Going back to the answer to a form can fail: Edge does not send the form again by itself and has nothing else to show.
// - A site on another port than 443 is refused for everything a page loads, not only for the page itself.
// - There is no menu with Quit and no swipe to go back. The usual keys for text work.
//
// Addresses: a page's connections all go through PagesGate below, which looks up the name, refuses it if any address is private, and connects to the very address that
// it has looked at. So there is no time between check and connection in which a name could change (DNS rebinding). What stays: a PC that reaches the internet only through
// a proxy of its company gets no pages, because that proxy would look up the names. SmartScreen stays as Windows has it. WebRTC is told to use no other way; that is a switch of Edge, not a check here.

/// The rules that need no window.
static class PagesRules {
  static readonly Regex Https = new(@"\Ahttps://([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\.[A-Za-z][A-Za-z0-9-]+)(?::443)?(?=[/?#]|\z)", RegexOptions.CultureInvariant);
  static readonly Regex Inside = new(@"\.(local|localhost|internal|lan|home|arpa|onion)\z", RegexOptions.CultureInvariant);
  static readonly Regex Here = new(@"\Ahttp://(127\.0\.0\.1|localhost)(?::\d{1,5})?(?=[/?#]|\z)", RegexOptions.CultureInvariant);
  static readonly Regex Network = new(@"\A(https?|wss?|ftp|file):", RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);
  static readonly Regex Tunnel = new(@"\ACONNECT ([^\s:/@]+):443 HTTP/1\.[01]\r\n", RegexOptions.CultureInvariant);

  /// The host of an address that a page may have, or null. The pattern takes only what Edge itself writes, so both read the same host in it. A sign-in in the address, a number in place of a name and another port do not fit.
  public static string? Host(string? address, bool test = false) {
    if (address == null) return null;
    if (test && Here.Match(address) is { Success: true } own) return own.Groups[1].Value;
    var host = Https.Match(address) is { Success: true } found ? found.Groups[1].Value.ToLowerInvariant() : null;
    return host == null || Inside.IsMatch(host) ? null : host;
  }

  /// An address as it goes to the site: without the place in the page, and written as Edge writes it.
  public static string Bare(string address) => (Uri.TryCreate(address, UriKind.Absolute, out var u) ? u.AbsoluteUri : address).Split('#')[0];

  /// What the person hears about an address that Host() refuses.
  public static string Kind(string address) => address.StartsWith("http:", StringComparison.OrdinalIgnoreCase) ? "an unprotected http page" : "an address that is not a public https page";

  public static bool Frame(string? address, bool test = false) =>
    address != null && (new[] { "about:", "data:", "blob:" }.Any(kind => address.StartsWith(kind, StringComparison.OrdinalIgnoreCase)) || Host(address, test) != null);

  /// Anything a page loads. What needs no network, such as data: and Edge's own viewer of PDF files, passes.
  public static bool Resource(string? address, bool test = false) =>
    address != null && (!Network.IsMatch(address) || Host(address.StartsWith("wss://", StringComparison.Ordinal) ? "https://" + address.Substring(6) : address, test) != null);

  /// The host that Edge asks the gate for, or null when it asks for anything else.
  public static string? Connect(string head) => Tunnel.Match(head) is { Success: true } asked ? Host("https://" + asked.Groups[1].Value) : null;

  public static bool SameSite(string a, string b) {
    if (a.StartsWith("www.", StringComparison.Ordinal)) a = a.Substring(4);
    if (b.StartsWith("www.", StringComparison.Ordinal)) b = b.Substring(4);
    return a == b || a.EndsWith("." + b, StringComparison.Ordinal) || b.EndsWith("." + a, StringComparison.Ordinal);
  }

  /// Whether an address is on the public internet. What is not known to be public counts as private.
  public static bool Public(IPAddress address) {
    var b = address.GetAddressBytes();
    if (b.Length == 4) return !(b[0] is 0 or 10 or 127 or >= 224 || b[0] == 100 && b[1] is >= 64 and < 128 || b[0] == 169 && b[1] == 254 || b[0] == 172 && b[1] is >= 16 and < 32
      || b[0] == 192 && (b[1] == 168 || b[1] == 0 && b[2] is 0 or 2 || b[1] == 88 && b[2] == 99) || b[0] == 198 && (b[1] is 18 or 19 || b[1] == 51 && b[2] == 100) || b[0] == 203 && b[1] == 0 && b[2] == 113);
    if (b.Take(12).SequenceEqual(new byte[] { 0, 0x64, 0xff, 0x9b, 0, 0, 0, 0, 0, 0, 0, 0 })) return Public(new IPAddress(b.Skip(12).ToArray()));   // NAT64 carries an older address inside
    if (b[0] >> 5 != 1) return false;   // only 2000::/3 is given out. ::1, ::ffff:10.0.0.1, fc00::, fe80:: and ff00:: are elsewhere
    return !(b[0] == 0x20 && (b[1] == 1 && (b[2] < 2 || b[2] == 0x0d && b[3] == 0xb8) || b[1] == 2) || b[0] == 0x3f && b[1] == 0xff && b[2] < 16);   // Teredo and other tunnels, examples, 6to4
  }

  /// One request, or null when the line is none. Then there is no number to answer to, and nothing is done.
  public static JsonElement? Line(string line) {
    try {
      using var read = JsonDocument.Parse(line);
      if (read.RootElement.ValueKind != JsonValueKind.Object) return null;
      foreach (var part in read.RootElement.EnumerateObject()) if (part.Value.ValueKind == JsonValueKind.String) part.Value.GetString();   // half an emoji is found now and not in the middle of a step
      return read.RootElement.Clone();
    }
    catch (Exception e) when (e is JsonException or InvalidOperationException) { return null; }
  }

  public static string? Text(JsonElement q, string name) => q.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

  /// The sites of a request, or null when it names none. A list with anything else in it does not count.
  public static string[]? Allowed(JsonElement q) =>
    q.TryGetProperty("allow", out var list) && list.ValueKind == JsonValueKind.Array && list.EnumerateArray().All(s => s.ValueKind == JsonValueKind.String) ? list.EnumerateArray().Select(s => s.GetString()!).ToArray() : null;

  /// An answer as a line. One that cannot be written down, because of a text from the page, is answered all the same, so that nobody waits for it.
  public static byte[] Bytes(Dictionary<string, object?> v) {
    byte[] made;
    try { made = JsonSerializer.SerializeToUtf8Bytes(v); }
    catch (Exception e) when (e is ArgumentException or InvalidOperationException or JsonException or NotSupportedException) {
      made = JsonSerializer.SerializeToUtf8Bytes(new Dictionary<string, object?> { ["id"] = v.TryGetValue("id", out var id) ? id : 0, ["unreadable"] = true });
    }
    return [.. made, (byte)'\n'];
  }

  /// What host/page.js is called with. Each value stays a value, so no text can become a part of the script.
  static readonly (string Name, object Else)[] Given = [("op", ""), ("ref", 0), ("value", ""), ("expect", ""), ("secrets", "")];
  public static Dictionary<string, object?> Call(string script, int context, JsonElement q) => new() {
    // An element of the page with the id "denbox" would else be taken for the notes that page.js keeps under this name.
    ["functionDeclaration"] = "async function (" + string.Join(", ", Given.Select(g => g.Name)) + ") {\nif (!Object.hasOwn(window, 'denbox')) Object.defineProperty(window, 'denbox', { value: undefined, writable: true, configurable: true })\n" + script + "\n}",
    ["executionContextId"] = context,
    ["arguments"] = Given.Select(g => new Dictionary<string, object?> { ["value"] = q.TryGetProperty(g.Name, out var v) ? (object)v : g.Else }).ToArray(),
    ["awaitPromise"] = true, ["returnByValue"] = true, ["silent"] = true
  };

  /// What page.js gave back, or null when it did not come to its end.
  public static Dictionary<string, object?>? Result(JsonElement answer) =>
    !answer.TryGetProperty("exceptionDetails", out _) && answer.TryGetProperty("result", out var r) && r.ValueKind == JsonValueKind.Object && r.TryGetProperty("value", out var v) && v.ValueKind == JsonValueKind.Object
      ? v.EnumerateObject().ToDictionary(p => p.Name, p => (object?)p.Value) : null;

  /// Not through the middle of an emoji.
  public static string Cut(string text, int most) => text.Length <= most ? text : text.Substring(0, char.IsHighSurrogate(text[most - 1]) ? most - 1 : most);

  /// Words from a page or of a file in one of our sentences: in one line, and nothing in them ends our quotation marks.
  public static string Quoted(string text) {
    var line = Regex.Replace(Regex.Replace(text, "[“”„‟]", "\""), @"\r\n|[\n\r\v\f\u0085\u2028\u2029]", " ");
    return "“" + Cut(line, 300) + (line.Length > 300 ? "…" : "") + "”";
  }
}

/// The only way out for the pages: a door on this PC that Edge is told to use as its proxy. It takes nothing but “connect me to this name on port 443”, looks the name up once,
/// and connects to one of the addresses that it has looked at. What goes through stays encrypted between the page and the site. Another program of this PC could use it as well, and gains nothing: it leads to public sites only.
sealed class PagesGate : IDisposable {
  readonly TcpListener door = new(IPAddress.Loopback, 0) { ExclusiveAddressUse = true };
  readonly ConcurrentDictionary<string, string> said = new();   // for each host why it was not reached, or ""
  readonly Func<string, Task<IPAddress[]>> find;
  volatile bool over;
  public int Port { get; }

  public PagesGate(Func<string, Task<IPAddress[]>>? find = null) {
    this.find = find ?? Dns.GetHostAddressesAsync;
    door.Start();
    Port = ((IPEndPoint)door.LocalEndpoint).Port;
    _ = Task.Run(Listen);
  }

  /// Whether this host was ever asked for here. A page of a host that was not has come another way.
  public bool Heard(string host) => said.ContainsKey(host);
  public string Why(string host) => said.TryGetValue(host, out var why) ? why : "";

  async Task Listen() {
    while (!over) {
      TcpClient from;
      try { from = await door.AcceptTcpClientAsync().ConfigureAwait(false); }
      catch (Exception e) when (e is SocketException or InvalidOperationException) {
        if (over) return;
        await Task.Delay(50).ConfigureAwait(false);
        continue;
      }
      _ = Task.Run(() => Serve(from));
    }
  }

  async Task Serve(TcpClient from) {
    using (from)
      try {
        from.NoDelay = true;
        var near = from.GetStream();
        var host = await Asked(near).ConfigureAwait(false);
        var to = host == null ? null : await Reach(host).ConfigureAwait(false);
        if (to == null) { await Say(near, "HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").ConfigureAwait(false); return; }
        using (to) {
          var far = to.GetStream();
          await Say(near, "HTTP/1.1 200 Connection established\r\n\r\n").ConfigureAwait(false);
          await Task.WhenAny(near.CopyToAsync(far), far.CopyToAsync(near)).ConfigureAwait(false);
        }
      }
      catch (Exception e) when (e is IOException or SocketException or InvalidOperationException) { }   // one side has gone
  }

  static Task Say(NetworkStream to, string text) { var raw = Encoding.ASCII.GetBytes(text); return to.WriteAsync(raw, 0, raw.Length); }

  static async Task<string?> Asked(NetworkStream near) {
    var raw = new byte[8192];
    for (var n = 0; n < raw.Length;) {
      var got = await near.ReadAsync(raw, n, raw.Length - n).ConfigureAwait(false);
      if (got == 0) return null;
      n += got;
      var head = Encoding.ASCII.GetString(raw, 0, n);
      if (head.EndsWith("\r\n\r\n", StringComparison.Ordinal)) return PagesRules.Connect(head);
    }
    return null;
  }

  async Task<TcpClient?> Reach(string host) {
    var why = "The server with that name could not be found.";
    try {
      var all = await find(host).ConfigureAwait(false);
      if (!all.All(PagesRules.Public)) why = "That address leads to a private network, so it was not opened.";
      else foreach (var one in all) {
        why = "The server could not be reached.";
        if (over) break;
        var to = await Connected(one).ConfigureAwait(false);
        if (to == null) continue;
        said[host] = "";
        return to;
      }
    }
    catch (Exception e) when (e is SocketException or ArgumentException) { }   // no such name
    said[host] = why;
    return null;
  }

  static async Task<TcpClient?> Connected(IPAddress one) {
    TcpClient? to = null;
    try {
      to = new TcpClient(one.AddressFamily) { NoDelay = true };
      var go = to.ConnectAsync(one, 443);
      if (await Task.WhenAny(go, Task.Delay(5000)).ConfigureAwait(false) == go) { await go.ConfigureAwait(false); return to; }
    }
    catch (SocketException) { }   // the next address may answer
    to?.Dispose();
    return null;
  }

  public void Dispose() { over = true; door.Stop(); }
}

/// What this program says, one line after the other. A thread of its own writes, so the window goes on when nobody reads.
sealed class PagesOut : IDisposable {
  readonly BlockingCollection<byte[]> lines = new();
  readonly Thread writer;

  public PagesOut() { writer = new Thread(Write) { IsBackground = true, Name = "answers" }; writer.Start(); }
  public void Add(Dictionary<string, object?> what) { if (!lines.IsAddingCompleted) lines.Add(PagesRules.Bytes(what)); }

  void Write() {
    try {
      using var to = Console.OpenStandardOutput();
      foreach (var line in lines.GetConsumingEnumerable()) { to.Write(line, 0, line.Length); to.Flush(); }
    }
    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }   // nobody is there any more, and then stdin ends too
  }

  public void Dispose() { lines.CompleteAdding(); writer.Join(500); }
}

sealed class PagesWindow : Form {
  const string Called = "DENBOX Browser", Start = "denbox-pages-";
  const string NoSecond = "The page wanted to open a second window, which this browser does not have.";
  static readonly string[] Editing = ["undo", "redo", "cut", "copy", "paste", "pasteAsPlainText", "pasteAndMatchStyle", "selectAll"];
  // There is one window only. A form meant for a second one is sent from here, with what is in it. From main.swift; the first words keep it out of frames.
  const string OneWindow = "if (self === top) addEventListener('submit', e => { const b = e.submitter, [o, k] = b?.hasAttribute('formtarget') ? [b, 'formtarget'] : [e.target, 'target'], t = o.getAttribute(k); if (t && !/^_(self|top|parent)$/i.test(t) && ![...document.querySelectorAll('iframe,frame')].some(f => f.name === t)) o.setAttribute(k, '_self') }, true)";

  readonly string? test;   // a folder: pages of this PC are allowed and questions answer themselves. Only the test program sets it
  readonly PagesOut said;
  readonly PagesGate gate = new();
  readonly string place = Path.Combine(Path.GetTempPath(), Start + Guid.NewGuid().ToString("N"));   // all that Edge writes, and it goes at the end
  readonly string script;
  FileStream? hold;   // open as long as this window works with the folder
  CoreWebView2Environment? edge;

  readonly WebView2 view = new() { Dock = DockStyle.Fill, AllowExternalDrop = false };
  readonly TextBox address = new() { Anchor = AnchorStyles.Left | AnchorStyles.Right, AccessibleName = "Address" };
  readonly Label bar = new() { Dock = DockStyle.Top, Height = 26, Visible = false, AutoEllipsis = true, UseMnemonic = false, TextAlign = ContentAlignment.MiddleCenter, BackColor = SystemColors.Highlight, ForeColor = SystemColors.HighlightText };
  readonly Button stopper = new() { Text = "Stop Agent", AutoSize = true, Visible = false, FlatStyle = FlatStyle.Flat, UseVisualStyleBackColor = false, BackColor = Color.Firebrick, ForeColor = Color.White };

  readonly List<JsonElement> waiting = [];
  readonly List<string> notes = [];
  string[] allowed = [];
  string blocked = "", failed = "", words = "";
  string first = "", onward = "";    // first: the address DENBOX asked for, if it wants to be asked before the page goes on to another one. onward: where the page wanted to go; DENBOX opens that itself, or not
  int status, told, working, code;   // status: what the site answered with, for the newest page. working: steps of the agent that go on now
  bool ready, ending, seen, hand, resend;   // hand: the window is the person's, because no task runs or it is paused
  int way;                           // a page is on its way that the agent (1) or the person (2) began
  ulong? going;                      // the page that is on its way, by Edge's number
  string goingTo = "";
  long asked, touched = -60_000, agreed = -60_000, saved = -60_000;   // when a page was asked for here and Edge has not begun yet (or 0), when the person last pressed something in our own bar, when they agreed to send a form again, and when a download was stopped
  bool askedByHand;
  bool sending, posted, ever;        // whether the page on its way, the one that is shown, and any so far is the answer to a form
  bool gone;                         // an error stands where the page should be
  string main = "";                  // the frame that is the page itself, by Edge's name for it
  string judged = "";                // the address that Starting has looked at last, until its request comes
  bool refused;                      // and whether it said no
  string world = "";                 // the document that `context` belongs to
  int context;                       // where page.js runs, apart from the scripts of the page
  TaskCompletionSource<bool> crash = new();

  /// The whole program behind --pages. `test` is null in the program that is given out.
  [MethodImpl(MethodImplOptions.NoInlining)]
  public static int Run(string? test) {
    Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);   // no message box of .NET: it ends, and DENBOX hears that
    foreach (var name in new[] { "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "WEBVIEW2_USER_DATA_FOLDER" }) Environment.SetEnvironmentVariable(name, null);   // they would win over what is chosen here
    foreach (var which in new[] { -10, -11 }) SetHandleInformation(GetStdHandle(which), 1, 0);   // Edge's programs get neither end of our lines
    using var said = new PagesOut();
    if (!WebView.Enough(WebView.Version())) { said.Add(new() { ["event"] = "broken", ["why"] = "The Microsoft Edge WebView2 Runtime is missing or too old." }); return 4; }
    using var window = new PagesWindow(said, Net48.Full(test) && Directory.Exists(test) ? test : null);
    Application.Run(window);
    return window.code;
  }

  PagesWindow(PagesOut said, string? test) {
    this.said = said; this.test = test;
    using (var reader = new StreamReader(typeof(PagesWindow).Assembly.GetManifestResourceStream("page.js")!)) script = reader.ReadToEnd();
    Text = Called;
    try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (ArgumentException) { }   // it does not take a path on another computer
    AutoScaleDimensions = new SizeF(96, 96); AutoScaleMode = AutoScaleMode.Dpi;
    Font = new Font("Segoe UI", 9);
    ClientSize = new Size(1080, 780); MinimumSize = new Size(560, 400);
    StartPosition = FormStartPosition.Manual; Location = Away;

    static Button Press(string name, Action what) { var b = new Button { Text = name, AutoSize = true }; b.Click += (_, _) => what(); return b; }
    var top = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true, ColumnCount = 5, RowCount = 1, Padding = new Padding(6) };
    Control[] parts = [Press("Back", () => ByHand(core => { if (core.CanGoBack) core.GoBack(); else asked = 0; })), Press("Forward", () => ByHand(core => { if (core.CanGoForward) core.GoForward(); else asked = 0; })), Press("Reload", () => ByHand(core => core.Reload())), address, stopper];
    for (var n = 0; n < parts.Length; n++) { top.ColumnStyles.Add(parts[n] == address ? new ColumnStyle(SizeType.Percent, 100) : new ColumnStyle(SizeType.AutoSize)); top.Controls.Add(parts[n], n, 0); }
    address.KeyDown += (_, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; Typed(); } };
    stopper.Click += (_, _) => Event("stop");
    var about = new Label { Dock = DockStyle.Top, Height = 24, UseMnemonic = false, AutoEllipsis = true, TextAlign = ContentAlignment.MiddleCenter,
      Text = "This is the browser of DENBOX AI, apart from your own. It has none of your sign-ins, saves no files, and forgets everything when it closes." };
    Controls.AddRange([view, bar, about, top]);   // the last one is outermost
  }

  // ---- out of sight. A window that is hidden or behind others gets no pictures from Edge and pages stop halfway, so it is an open window beyond the edge of the screens

  static Point Away => new(SystemInformation.VirtualScreen.Left - 6000, SystemInformation.VirtualScreen.Top - 6000);
  protected override bool ShowWithoutActivation => !seen;
  protected override CreateParams CreateParams {
    get {
      var p = base.CreateParams;
      if (!seen) p.ExStyle = p.ExStyle & ~0x40000 | 0x80 | 0x8000000;   // not WS_EX_APPWINDOW but WS_EX_TOOLWINDOW and WS_EX_NOACTIVATE: no button in the taskbar, not in Alt+Tab, and never the keyboard
      return p;
    }
  }

  protected override void WndProc(ref Message m) {
    base.WndProc(ref m);
    if (m.Msg == 0x7E && !seen) Location = Away;   // WM_DISPLAYCHANGE: another screen may now be where the window is
  }

  void Reveal() {
    if (!seen) {
      seen = true;
      Hide();   // Windows looks at the style for the taskbar only when a window appears
      UpdateStyles();
      var room = Screen.FromPoint(Cursor.Position).WorkingArea;
      Size = new Size(Math.Min(Width, room.Width), Math.Min(Height, room.Height));
      Location = new Point(room.Left + (room.Width - Width) / 2, room.Top + (room.Height - Height) / 2);
      Show();
      if (view.CoreWebView2 is { } core) core.IsMuted = false;
    }
    if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
    TopMost = true; TopMost = false;   // in front also when Windows does not give this program the keyboard
    Activate();
  }

  // ---- start and end

  protected override async void OnLoad(EventArgs e) {
    base.OnLoad(e);
    Location = Away;
    new Thread(Listen) { IsBackground = true, Name = "requests" }.Start();
    try {
      OneCopy.Private(place);
      hold = new FileStream(Path.Combine(place, "in-use"), FileMode.Create, FileAccess.ReadWrite, FileShare.None);
      _ = Task.Run(Sweep);
      // The gate is the only way out, also to this PC itself (<-loopback>; the tests need that way). QUIC and WebRTC would go past it, and a signed exchange is a page that comes from another host than its address says. The last three keep pages at work in a window that nobody sees.
      var switches = $"--proxy-server=http://127.0.0.1:{gate.Port} {(test == null ? "--proxy-bypass-list=<-loopback> " : "")}--disable-quic --disable-features=SignedHTTPExchange --force-webrtc-ip-handling-policy=disable_non_proxied_udp " +
        "--disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling";
      var options = new CoreWebView2EnvironmentOptions { AdditionalBrowserArguments = switches, IsCustomCrashReportingEnabled = true, AreBrowserExtensionsEnabled = false, AllowSingleSignOnUsingOSPrimaryAccount = false };
      edge = await CoreWebView2Environment.CreateAsync(null, Path.Combine(place, "web"), options);
      var how = edge.CreateCoreWebView2ControllerOptions();
      how.IsInPrivateModeEnabled = true;   // in memory only, as far as Edge can
      await view.EnsureCoreWebView2Async(edge, how);
      Prepare(view.CoreWebView2);
      await Rule("Page.enable", new { });
      main = (await Rule("Page.getFrameTree", new { })).GetProperty("frameTree").GetProperty("frame").GetProperty("id").GetString()!;
      view.CoreWebView2.GetDevToolsProtocolEventReceiver("Fetch.requestPaused").DevToolsProtocolEventReceived += (_, e) => Before(e.ParameterObjectAsJson);
      await Rule("Fetch.enable", new { patterns = new[] { new { urlPattern = "*", resourceType = "Document", requestStage = "Request" } } });
      await Rule("Page.addScriptToEvaluateOnNewDocument", new { source = OneWindow, worldName = "denbox" });
      await Files();
    }
    catch (Exception) {   // nothing above this method could catch it
      Broken("The browser of DENBOX could not be started.");
      return;
    }
    ready = true;
    foreach (var q in waiting) Take(q);
    waiting.Clear();
  }

  /// Reads the requests until DENBOX has quit.
  void Listen() {
    try {
      using var from = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
      while (from.ReadLine() is { } line) if (PagesRules.Line(line) is { } q) Later(() => Take(q));
    }
    catch (IOException) { }
    Later(() => End(false));
    Thread.Sleep(5000);
    Environment.Exit(0);   // the window hangs
  }

  void Broken(string why) {
    if (ending) return;
    said.Add(new() { ["event"] = "broken", ["why"] = why });
    code = 4;
    End(false);
  }

  void Event(string name) => said.Add(new() { ["event"] = name });

  /// Ends Edge first, because its folder can only be deleted after that. DENBOX waits two seconds.
  async void End(bool tell) {
    if (ending) return;
    if (tell) Event("closed");
    ending = true;
    try {
      await Task.Yield();   // out of the event of the window that led here
      Hide();
      var free = new TaskCompletionSource<bool>();
      if (edge != null) edge.BrowserProcessExited += (_, _) => free.TrySetResult(true);
      view.Dispose();
      gate.Dispose();
      if (edge != null) await Task.WhenAny(free.Task, Task.Delay(1000));
      hold?.Dispose();
      for (var n = 0; n < 8 && !Deleted(place); n++) await Task.Delay(50);
    }
    catch (Exception) { }   // it ends all the same, and the next start deletes what is left
    finally { Close(); }
  }

  protected override void OnFormClosing(FormClosingEventArgs e) {
    if (!ending) {
      if (e.CloseReason is CloseReason.WindowsShutDown or CloseReason.TaskManagerClosing) Event("closed");
      else { e.Cancel = true; End(true); }
    }
    base.OnFormClosing(e);
  }

  static bool Deleted(string folder) {
    try { if (Directory.Exists(folder)) Directory.Delete(folder, true); return true; }
    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
  }

  /// Deletes what windows left that were ended from outside. One that still works holds its file open.
  static void Sweep() {
    try {
      foreach (var folder in Directory.GetDirectories(Path.GetTempPath(), Start + "*")) {
        if (!Regex.IsMatch(Path.GetFileName(folder), "\\A" + Start + @"[0-9a-f]{32}\z") || File.GetAttributes(folder).HasFlag(FileAttributes.ReparsePoint)) continue;
        try {
          var mark = Path.Combine(folder, "in-use");
          if (File.Exists(mark)) using (new FileStream(mark, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { }
          else if (DateTime.UtcNow - Directory.GetCreationTimeUtc(folder) < TimeSpan.FromHours(1)) continue;   // another one may just be starting
          Deleted(folder);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
      }
    }
    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
  }

  void Later(Action what) { try { if (IsHandleCreated && !IsDisposed) BeginInvoke(what); } catch (InvalidOperationException) { } }   // closed in between

  // ---- what the person presses

  void ByHand(Action<CoreWebView2> what) {
    if (ending || view.CoreWebView2 is not { } core) return;
    asked = touched = Net48.Now; askedByHand = true;
    what(core);
  }

  void Typed() {
    var text = address.Text.Trim();
    if (text == "") return;
    touched = Net48.Now;
    Go(text.Contains("://") ? text : "https://" + text, true);
    view.Focus();
  }

  /// What was stopped, for whoever looks at the window. The line about the agent comes back after it.
  async void Tell(string text) {
    bar.Text = text; bar.Visible = true;
    var n = ++told;
    await Task.Delay(15_000);
    if (n != told || ending) return;
    told = 0;
    Words();
  }

  void Words() { bar.Text = words; bar.Visible = words != ""; }
  void Note(string text) { if (notes.Count < 30) notes.Add(text); }   // a page can make them without end
  void Block(string what, string more = "") { blocked = what; Tell($"Stopped: the page wanted to open {what}.{more}"); }

  void Again() {
    if (test != null ? !File.Exists(Path.Combine(test, "again")) : !seen || MessageBox.Show(this, "This page is the answer to a form that was sent. Loading it again can send the form once more. That can be a second order or payment.\n\nSend it again?",
      "Send this form again?", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
    agreed = Net48.Now;
    ByHand(core => core.Reload());
  }

  // ---- where pages may go

  bool Loading => going != null || asked != 0 && Net48.Now - asked < 5000;

  void Go(string to, bool byHand) {
    if (view.CoreWebView2 is not { } core) return;
    if (to != "about:blank" && !to.StartsWith("https://", StringComparison.OrdinalIgnoreCase) && PagesRules.Host(to, test != null) == null) { Block(PagesRules.Kind(to)); return; }   // Edge would run javascript: without asking
    asked = Net48.Now; askedByHand = byHand;
    try { core.Navigate(to); }
    catch (Exception e) when (e is ArgumentException or COMException) { asked = 0; Block(PagesRules.Kind("")); }
  }

  void Starting(CoreWebView2NavigationStartingEventArgs e) {
    var byHand = asked != 0 ? askedByHand : e.IsUserInitiated;
    asked = 0;
    (judged, refused) = (e.Uri.Split('#')[0], false);
    void Stop() { e.Cancel = refused = true; if (going == e.NavigationId) { going = null; way = 0; } }
    if (e.Uri == "about:blank") { going = e.NavigationId; goingTo = e.Uri; sending = false; return; }
    var sends = e.RequestHeaders.Contains("Content-Type");   // Edge does not tell the method, but only a form that is sent has a content
    if (PagesRules.Host(e.Uri, test != null) is not { } host) { Stop(); Block(PagesRules.Kind(e.Uri), sends && !e.IsRedirected ? " Nothing was sent." : ""); return; }
    // What the person began goes on for as long as it takes, also after the agent works again.
    var owner = working == 0 && (hand || way == 2 || byHand || Net48.Now - touched < 5000);
    if (!owner && !allowed.Any(site => PagesRules.SameSite(site, host))) {
      Stop();
      Refuse(host);
      return;
    }
    if (!owner && !sends && Asks(e.Uri)) { Stop(); onward = e.Uri; return; }
    if (e.NavigationKind == CoreWebView2NavigationKind.Reload && !e.IsRedirected && (sends || posted) && Net48.Now - agreed > 5000) {
      Stop();
      if (owner) Later(Again); else { resend = true; Note("Loading that page again would send its form again, so it was not done."); }
      return;
    }
    agreed = -60_000;
    sending = sends || e.IsRedirected && sending || posted && e.NavigationKind == CoreWebView2NavigationKind.Reload || ever && e.NavigationKind == CoreWebView2NavigationKind.BackOrForward;   // in doubt it is one: then a reload is asked about
    ever |= sending;
    going = e.NavigationId; goingTo = e.Uri;
    way = owner ? 2 : 1;
  }

  /// Whether DENBOX wants to be asked before this address is opened. In doubt it is another one: then DENBOX asks for exactly this one, and it opens.
  bool Asks(string to) => first != "" && PagesRules.Bare(to) != first;

  /// Every request for a page or a frame waits here until it is known whether it may go. NavigationStarting is too late for that: when a site sends the browser on to another address,
  /// or a script goes there, Edge has often asked the other site by then and only throws its answer away (seen in tests/host/Pages.cs).
  async void Before(string what) {
    try {
      using var read = JsonDocument.Parse(what);
      var q = read.RootElement;
      var (id, to) = (q.GetProperty("requestId").GetString()!, q.GetProperty("request").GetProperty("url").GetString()!);
      bool stop;
      if (PagesRules.Text(q, "frameId") != main) stop = !PagesRules.Frame(to, test != null);
      else {
        // Whether the person began it is known to NavigationStarting only, so its word is waited for. One that was sent on has the owner of the first.
        if (!q.TryGetProperty("redirectedRequestId", out _)) for (var until = Net48.Now + 1000; judged != to && Net48.Now < until;) await Task.Delay(10);
        var host = PagesRules.Host(to, test != null);
        if (judged == to) stop = refused;
        else if (stop = host == null) Block(PagesRules.Kind(to));
        else if (stop = !(working == 0 && (hand || way == 2 || Net48.Now - touched < 5000)) && !allowed.Any(site => PagesRules.SameSite(site, host!))) Refuse(host!);
        else if (stop = !(working == 0 && (hand || way == 2 || Net48.Now - touched < 5000)) && PagesRules.Text(q.GetProperty("request"), "method") is "GET" or "HEAD" && Asks(to)) onward = to;   // the site sends on: the next address does not hear of it yet
        judged = "";
      }
      if (stop) await Tool("Fetch.failRequest", new { requestId = id, errorReason = "Aborted" });
      else await Tool("Fetch.continueRequest", new { requestId = id });
    }
    catch (Exception e) when (Lost(e)) { }   // the page has gone meanwhile, and its request with it
  }

  void Refuse(string host) {
    if (blocked == host) return;   // both ways of looking have seen it
    blocked = host;
    Tell($"Stopped: the page wanted to go to {host}, which is not allowed in this task.");
  }

  /// The new page takes the place of the old one.
  void Committed(CoreWebView2 core, bool error) {
    world = "";
    address.Text = core.Source;
    if (error) return;
    failed = ""; way = 0; gone = false; posted = sending;
    status = 0;   // told when the page is complete
    // Every page comes through the gate. If one did not, something on this PC has changed how Edge connects, and then nothing here holds.
    if (test == null && PagesRules.Host(core.Source) is { } host && !gate.Heard(host)) Broken("Edge did not take the way that DENBOX gave it.");
  }

  void Completed(CoreWebView2NavigationCompletedEventArgs e) {
    if (going != e.NavigationId) return;
    going = null; way = 0;
    status = e.HttpStatusCode;
    if (e.IsSuccess) return;
    var why = PagesRules.Host(goingTo) is { } host ? gate.Why(host) : "";
    if (why != "") status = 0;   // the gate has answered, not the site
    else {
      if (status >= 400) return;   // to Edge a page with an error of the site is a failure; its number says more
      if (e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled || Net48.Now - saved < 3000) return;   // another page came first, or it was a file
      why = e.WebErrorStatus switch {
        CoreWebView2WebErrorStatus.CertificateCommonNameIsIncorrect or CoreWebView2WebErrorStatus.CertificateExpired or CoreWebView2WebErrorStatus.CertificateRevoked or CoreWebView2WebErrorStatus.CertificateIsInvalid
          => "The site has no valid security certificate, so it was not opened.",
        CoreWebView2WebErrorStatus.HostNameNotResolved => "The server with that name could not be found.",
        CoreWebView2WebErrorStatus.Timeout => "The site took too long to answer.",
        CoreWebView2WebErrorStatus.Disconnected => "This PC is not connected to the internet.",
        _ => "The connection to the site failed."
      };
    }
    failed = why;
    gone = status == 0;
  }

  /// Everything the pages do not need is off, and they get no way to talk to this program.
  void Prepare(CoreWebView2 core) {
    var s = core.Settings;
    s.AreHostObjectsAllowed = s.IsWebMessageEnabled = s.AreDevToolsEnabled = s.AreDefaultScriptDialogsEnabled = s.IsStatusBarEnabled = false;
    s.AreBrowserAcceleratorKeysEnabled = s.IsGeneralAutofillEnabled = s.IsPasswordAutosaveEnabled = false;
    s.IsSwipeNavigationEnabled = s.IsBuiltInErrorPageEnabled = s.IsZoomControlEnabled = s.IsPinchZoomEnabled = false;
    core.IsMuted = true;   // until somebody sees the window

    core.NavigationStarting += (_, e) => Starting(e);
    core.FrameNavigationStarting += (_, e) => { if (!PagesRules.Frame(e.Uri, test != null)) e.Cancel = true; };
    core.ContentLoading += (_, e) => Committed(core, e.IsErrorPage);
    core.NavigationCompleted += (_, e) => Completed(e);
    // A site can change its address and title without loading a page.
    core.SourceChanged += (_, e) => { if (e.IsNewDocument) return; asked = 0; if (!address.Focused) address.Text = core.Source; };
    core.DocumentTitleChanged += (_, _) => Text = string.IsNullOrEmpty(core.DocumentTitle) ? Called : core.DocumentTitle;
    core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All, CoreWebView2WebResourceRequestSourceKinds.All);
    core.WebResourceRequested += (_, e) => {   // the names only. What a name leads to is looked at in the gate, for each connection
      if (!PagesRules.Resource(e.Request.Uri, test != null)) { e.Response = core.Environment.CreateWebResourceResponse(null, 403, "Blocked", ""); return; }
      if (going != null && e.ResourceContext == CoreWebView2WebResourceContext.Document && e.Request.Method is not ("GET" or "HEAD") && e.Request.Uri == goingTo.Split('#')[0]) sending = ever = true;
    };

    core.NewWindowRequested += (_, e) => {
      e.Handled = true;
      if (working == 0 && !e.IsUserInitiated) return;   // the page wants it by itself. The Mac does not even ask then
      var (to, byHand) = (e.Uri, working == 0);
      if (to is not (null or "" or "about:blank")) { Later(() => Go(to, byHand)); return; }
      Note(NoSecond);
      Tell("The page wanted to open a second window, which DENBOX Browser does not have. The page here stays as it is.");
    };
    core.DownloadStarting += (_, e) => {
      e.Cancel = e.Handled = true;
      saved = Net48.Now; way = 0; failed = ""; gone = false;   // that it is a file may come after the word that no page came
      var why = $"The page offered the file {PagesRules.Quoted(e.ResultFilePath.Split('\\').Last())}. This browser saves no files, so nothing was saved.";
      Note(why);
      Tell(why);
    };
    core.PermissionRequested += (_, e) => {
      e.State = CoreWebView2PermissionState.Deny; e.Handled = true; e.SavesInProfile = false;
      if (e.PermissionKind is CoreWebView2PermissionKind.Camera or CoreWebView2PermissionKind.Microphone) Note("The page asked for the camera or microphone and was refused.");
    };
    Newer(() => core.ScreenCaptureStarting += (_, e) => e.Cancel = e.Handled = true);
    Newer(() => core.SaveAsUIShowing += (_, e) => e.Cancel = true);
    core.LaunchingExternalUriScheme += (_, e) => { e.Cancel = true; Block(PagesRules.Kind("")); };
    core.BasicAuthenticationRequested += (_, e) => e.Cancel = true;
    core.ServerCertificateErrorDetected += (_, e) => e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
    core.ClientCertificateRequested += (_, e) => e.Handled = true;   // without one: a certificate says who the person is
    core.ContextMenuRequested += (_, e) => {   // only what is for text, as in the window of the chats
      for (var n = e.MenuItems.Count - 1; n >= 0; n--) if (!Editing.Contains(e.MenuItems[n].Name)) e.MenuItems.RemoveAt(n);
      if (e.MenuItems.Count == 0) e.Handled = true;
    };
    core.ScriptDialogOpening += (_, e) => Asked(e);
    core.ProcessFailed += (_, e) => {
      if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) Broken("The browser of DENBOX stopped working.");
      else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) {
        failed = "The page crashed."; going = null; asked = 0; way = 0; world = "";
        var was = crash; crash = new(); was.TrySetResult(true);
      }
    };
  }

  /// For what Edge learned after the oldest one that DENBOX takes. There, no menu or key leads to saving, and the screen is shared only if the person picks one in Edge's own window.
  static void Newer(Action add) { try { add(); } catch (Exception e) when (e is NotImplementedException or InvalidCastException or COMException) { } }

  /// While the agent works, a question from the page is answered no and reported. The person can repeat the step by hand.
  void Asked(CoreWebView2ScriptDialogOpeningEventArgs e) {
    if (e.Kind == CoreWebView2ScriptDialogKind.Beforeunload) { e.Accept(); return; }   // the Mac leaves the page without a question, too
    if (e.Kind == CoreWebView2ScriptDialogKind.Prompt) { Note("The page asked for typed input and got none."); return; }
    var asks = e.Kind == CoreWebView2ScriptDialogKind.Confirm;
    if (working > 0 || test != null || !seen) { Note("The page showed a message: " + PagesRules.Quoted(e.Message) + (asks ? " It was answered with Cancel." : "")); return; }   // not accepted is Cancel
    var (text, from, wait) = (PagesRules.Cut(e.Message, 2000), PagesRules.Host(e.Uri) ?? "the page", e.GetDeferral());
    Later(() => {   // afterwards: WebView2 allows no waiting window inside its events
      try {
        var yes = MessageBox.Show(this, text, "Message from " + from, asks ? MessageBoxButtons.OKCancel : MessageBoxButtons.OK) == DialogResult.OK;
        if (ending) return;
        if (yes) e.Accept();
        wait.Complete();
      }
      catch (Exception x) when (x is COMException or InvalidOperationException) { }   // the page has gone meanwhile
    });
  }

  /// The window for choosing a file opens only when the window is the person's. Edge has no event for it, but its tools can keep it shut.
  async Task Files() => await Tool("Page.setInterceptFileChooserDialog", new { enabled = !(seen && (hand || words == "")) });

  // ---- requests

  static bool Lost(Exception e) => e is COMException or ArgumentException or InvalidOperationException or JsonException or KeyNotFoundException or NotImplementedException or OperationCanceledException;

  /// One question to the tools of Edge. They are closed to pages and to the person; only this program has them.
  async Task<JsonElement> Tool(string method, object with) {
    var call = view.CoreWebView2.CallDevToolsProtocolMethodAsync(method, JsonSerializer.Serialize(with));
    if (await Task.WhenAny(call, crash.Task, Task.Delay(40_000)) != call) throw new InvalidOperationException("no answer");
    using var read = JsonDocument.Parse(await call);
    return read.RootElement.Clone();
  }

  /// No page is opened before the rules hold. Setting one can fail for a moment while several windows start; after three times it ends without them.
  async Task<JsonElement> Rule(string method, object with) {
    for (var tries = 3; ; tries--) {
      try { return await Tool(method, with); }
      catch (Exception e) when (tries > 1 && !ending && Lost(e)) { await Task.Delay(300); }
    }
  }

  /// Runs page.js in a world of its own in the page: it sees the same document, but what the scripts of the page have made of its functions is not there, and they do not see its notes.
  /// A new document gets a new world. If the page changed under the script, the answer is `left`.
  async Task<Dictionary<string, object?>> Script(JsonElement q) {
    try {
      var frame = (await Tool("Page.getFrameTree", new { })).GetProperty("frameTree").GetProperty("frame");
      var (id, document) = (frame.GetProperty("id").GetString()!, frame.GetProperty("id").GetString() + " " + frame.GetProperty("loaderId").GetString());
      if (world != document) {
        context = (await Tool("Page.createIsolatedWorld", new { frameId = id, worldName = "denbox" })).GetProperty("executionContextId").GetInt32();
        world = document;
      }
      if (PagesRules.Result(await Tool("Runtime.callFunctionOn", PagesRules.Call(script, context, q))) is { } said) return said;
    }
    catch (Exception e) when (Lost(e)) { world = ""; }
    return new() { ["left"] = true };
  }

  /// keep: an answer in which nobody looks for what happened meanwhile. It is told with the next one.
  Dictionary<string, object?> State(Dictionary<string, object?>? more = null, bool keep = false) {
    var core = view.CoreWebView2;
    var v = new Dictionary<string, object?> {
      ["url"] = gone ? "" : core.Source, ["title"] = gone ? "" : PagesRules.Cut(core.DocumentTitle ?? "", 200), ["blocked"] = blocked, ["onward"] = onward, ["notes"] = notes.ToArray(), ["failed"] = failed, ["status"] = status
    };
    if (more != null) foreach (var (name, value) in more) v[name] = value;
    if (!keep) { blocked = onward = ""; notes.Clear(); }
    return v;
  }

  async Task Settle(int least) {
    for (var began = Net48.Now; Net48.Now - began is var t && t <= 25_000 && (t <= least && onward == "" || Loading);) await Task.Delay(100);
  }

  async void Take(JsonElement q) {
    if (ending) return;
    if (!ready) { waiting.Add(q); return; }
    Dictionary<string, object?> v;
    try { v = await Answer(q, PagesRules.Text(q, "op") ?? ""); }
    catch (Exception) { v = new() { ["left"] = true, ["failed"] = "The page could not be used." }; }   // nothing above this method could catch it
    if (ending) return;
    v["id"] = q.TryGetProperty("id", out var id) ? (object)id : 0;
    said.Add(v);
  }

  async Task<Dictionary<string, object?>> Answer(JsonElement q, string op) {
    var step = op is "open" or "back" or "click" or "enter" or "fill";
    if (!Loading) way = 0;
    if (step || op is "read" or "describe" or "form" or "shot")
      for (var until = Net48.Now + 30_000; way == 2;) {   // the agent waits for what the person sent or opened
        if (Net48.Now > until) {
          if (step) return new() { ["pending"] = true };
          Note("The page that the owner opened is still loading.");
          break;
        }
        await Task.Delay(100);
        if (!Loading) way = 0;
      }
    if (PagesRules.Allowed(q) is { } sites) allowed = sites;
    if (step) {
      resend = false;
      if (blocked != "") { Note($"Before this step the page tried to go to {blocked}, which was stopped."); blocked = ""; }
      working++;
      try { return await Step(q, op); } finally { working--; }
    }
    switch (op) {
      case "read" or "describe" or "words" or "form": return State(await Script(q), keep: op != "read");
      case "shot": return State(new() { ["ok"] = await Picture(PagesRules.Text(q, "path")) });
      case "busy":
        words = PagesRules.Text(q, "text") ?? "";
        hand = q.TryGetProperty("hand", out var h) && h.ValueKind == JsonValueKind.True;
        stopper.Visible = words != "";
        if (told == 0) Words();
        await Choosing();
        return new();
      case "front":
        Reveal();
        await Choosing();
        return new();
      case "test" when test != null: return await ByTest(q);
      default: return new() { ["unknown"] = op };
    }
  }

  async Task Choosing() { try { await Files(); } catch (Exception e) when (Lost(e)) { } }   // it then stays as it was

  async Task<Dictionary<string, object?>> Step(JsonElement q, string op) {
    if (op is "open" or "back") failed = "";
    if (op == "open") {
      onward = "";
      first = q.TryGetProperty("ask", out var ask) && ask.ValueKind == JsonValueKind.True ? PagesRules.Bare(PagesRules.Text(q, "url") ?? "") : "";
      Go(PagesRules.Text(q, "url") ?? "about:blank", false); await Settle(800); return State();
    }
    if (op == "back") {
      var core = view.CoreWebView2;
      var can = core.CanGoBack;
      if (can) { asked = Net48.Now; askedByHand = false; core.GoBack(); }
      await Settle(800);
      if (gone && ever) { resend = true; Note("Loading that page again would send its form again, so it was not done."); }
      return State(new() { ["can"] = can && !resend });
    }
    var r = await Script(q);
    await Settle(op == "fill" ? 300 : 1000);
    return State(r);
  }

  /// A picture of the visible part of the page.
  async Task<bool> Picture(string? file) {
    if (!Net48.Full(file)) return false;
    try { File.WriteAllBytes(file!, Convert.FromBase64String((await Tool("Page.captureScreenshot", new { format = "png" })).GetProperty("data").GetString()!)); return true; }
    catch (Exception e) when (Lost(e) || e is FormatException or IOException or UnauthorizedAccessException or NotSupportedException) { return false; }
  }

  /// What the person would do by hand. Only in the test program.
  async Task<Dictionary<string, object?>> ByTest(JsonElement q) {
    if (q.TryGetProperty("look", out _)) return new() { ["bar"] = bar.Visible ? bar.Text : "", ["at"] = view.CoreWebView2.Source };
    touched = Net48.Now;
    if (PagesRules.Text(q, "press") is { } part) { await view.CoreWebView2.ExecuteScriptAsync($"document.querySelector({JsonSerializer.Serialize(part)}).click()"); return new(); }
    if (q.TryGetProperty("reload", out _)) { ByHand(core => core.Reload()); return new(); }
    Go(PagesRules.Text(q, "url") ?? "about:blank", true);
    await Settle(800);
    return State();
  }

  [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int which);
  [DllImport("kernel32.dll")] static extern bool SetHandleInformation(IntPtr handle, uint which, uint how);
}
