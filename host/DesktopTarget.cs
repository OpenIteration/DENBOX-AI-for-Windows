using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

namespace Denbox;

/// A window that a task may work in. The page knows only its key.
sealed class Choice(string key, string app, string title, IntPtr window, int process, long started) {
  public string Key => key;
  public string App => app;
  public string Title => title;
  public IntPtr Window => window;
  public int Process => process;
  public long Started => started;
}

/// One thing that the service asks for (compStep). Kind, Label and Window are what it saw; the control must still be exactly that.
sealed class Act {
  public string Do = "", Kind = "", Label = "", Window = "";
  public string? Text, Direction;
  public long Number;
}

/// What came of it. State: read, verified, unknown, failed, missed (nothing was done), refused, lost (sent, and nobody knows), held (paused before it was done) or gone.
sealed class Result(string state, string said = "", string? text = null) {
  public string State => state;
  public string Said => said;
  public string? Text => text;
}

/// One step is sent once or called off, never both: whoever comes first decides. So Stop, Pause and a program that does not answer cannot be overtaken by a step that is still on its way.
sealed class Gate {
  int state;   // 0 open, 1 sent, 2 called off
  volatile bool left;
  public bool Send() => Interlocked.CompareExchange(ref state, 1, 0) == 0;
  /// True when nothing was sent, and nothing will be.
  public bool Close() => Interlocked.CompareExchange(ref state, 2, 0) != 1;
  /// Nobody waits for this work any more, so it may change nothing that others use.
  public bool Left => left;
  public void Leave() => left = true;
}

/// What CompControl needs of the windows of a PC. The tests have one with made-up windows.
interface ITarget {
  Choice[] List();
  Result Read(Choice target, Gate gate);
  Result Do(Choice target, Act act, Gate gate);
  void Show(Choice target);
}

/// Reads one window of another program through UI Automation, the way of Windows for screen readers, and does one step in it. It works only with what the program itself offers there: no mouse
/// or keyboard is imitated, no place on the screen is guessed, and no program or script is started. Everything here can wait for the other program, so it runs on a thread of its own
/// (CompControl.cs) and never on the one of the window.
sealed class DesktopTarget : ITarget {
  const int Most = 4000, Deep = 60, Long = 4000, Whole = 60_000;   // controls and texts of one reading, levels, characters of one text, and of the whole reading
  const int Patience = 8000;   // milliseconds for one reading

  sealed class Item(AutomationElement element, string kind, string label, string window, string runtime, string held, bool secret) {
    public AutomationElement Element => element;
    public string Kind => kind;
    public string Label => label;
    public string Window => window;
    public string Runtime => runtime;
    public string Held => held;   // the whole text of a field, or the state of any other control
    public bool Secret => secret;
  }

  readonly object own = new();
  readonly Dictionary<string, long> numbers = [];   // a control keeps its number as long as the app runs, and none is given twice
  Dictionary<long, Item> items = [];
  string shown = "";
  long number;
  int key;

  // ---- which windows

  static readonly (Regex Program, Regex Product, string Why)[] Never = [
    (Names(@"denbox.*|harbor"), Words("DENBOX|Harbor"), "DENBOX AI cannot use itself."),
    (Names(@"claude|chatgpt|codex|copilot|m365copilot|ollama.*|lm.?studio|msty|jan|gpt4all|chat|anythingllm|gemini|poe|perplexity|openuncensored|cherry.?studio|koboldcpp"), Words("Claude|ChatGPT|Codex|Copilot|Ollama|LM Studio|Msty|GPT4All|AnythingLLM|Perplexity"), "Other AI apps are not available."),
    (Names(@"cmd|powershell.*|pwsh.*|conhost|openconsole|windowsterminal.*|wt|wsl.*|bash|sh|mintty|git-bash|git-cmd|putty.*|kitty.*|alacritty|wezterm.*|hyper|tabby|termius|mobaxterm.*|securecrt|warp|ghostty|rio|wave|cmder|conemu.*|xshell.*|cmux|zoc.*|royalts.*"),
      Words("Windows Terminal|PowerShell|PuTTY|Alacritty|WezTerm|Termius|MobaXterm|SecureCRT|ConEmu|Command Prompt|Console Window Host"), "Terminals are not available. They can run any command."),
    (Names(@"devenv|code|code - insiders|vscodium|codium|cursor|windsurf|antigravity|trae|zed|sublime_text|idea(64)?|pycharm(64)?|webstorm(64)?|phpstorm(64)?|rider(64)?|clion(64)?|goland(64)?|rubymine(64)?|datagrip(64)?|studio(64)?|eclipse.*|emacs|runemacs|g?vim|nvim.*|idle.*|pythonw?.*|rstudio|jupyter.*|docker desktop|notepad\+\+|pad\..*|power.?automate.*|autohotkey.*|wscript|cscript|mshta"),
      Words("Visual Studio|VSCodium|JetBrains|Android Studio|Sublime Text|Power Automate|AutoHotkey|Docker Desktop|JupyterLab|RStudio|Script Host"), "Apps that run code or automations are not available."),
    (Names(@"systemsettings.*|control|mmc|regedit|taskmgr|msconfig|gpedit|secpol|credentialuibroker|consent|logonui|lockapp|securityhealth.*|1password.*|bitwarden|keepass.*|lastpass.*|dashlane|enpass|nordpass|proton.?pass|roboform.*|keeper.*|authy.*|yubi.*|winauth|okta.*|strongbox|safeincloud|keeweb|secrets"),
      Words("1Password|Bitwarden|KeePass|KeePassXC|LastPass|Dashlane|Enpass|NordPass|Proton Pass|RoboForm|Keeper|Authy|Yubico|KeeWeb"), "Password, sign-in and system settings apps are only for you."),
    (Names(@"msiexec|setup.*|install.*|unins\d*|diskmgmt|diskpart|perfmon|resmon|eventvwr|procexp.*|procmon.*|perflimiter|mstsc|msrdcw?|teamviewer.*|anydesk|rustdesk|.*vnc.*|parsec.*|vmware.*|virtualbox.*|vmconnect|nomachine|nxplayer|quickassist|msra|jump.?desktop.*"),
      Words("TeamViewer|AnyDesk|RustDesk|VNC|VMware|VirtualBox|Remote Desktop|Quick Assist|Process Explorer|PerfLimiter"), "System tools and remote control apps are not available."),
    (Names(@"explorer|searchhost|searchapp|startmenuexperiencehost|shellexperiencehost|shellhost|textinputhost|applicationframehost"), Words("Windows Explorer"), "File Explorer and the Start menu can open any program, so they are not available."),
    (Names(@"chrome|chromium|msedge.*|iexplore|firefox|brave|opera.*|vivaldi|arc|duckduckgo|torbrowser|librewolf|waterfox|mullvad.*|zen|floorp|palemoon|thorium"),
      Words("Google Chrome|Chromium|Microsoft Edge|Internet Explorer|Firefox|Brave Browser|Opera|Vivaldi|DuckDuckGo|Tor Browser|LibreWolf|Waterfox|Mullvad Browser"), "Browsers are not available. Yours holds your sign-ins."),
    (Names(@".*wallet.*|ledger.*|trezor.*|metamask|electrum.*|exodus|coinbase.*|binance.*|kraken.*|bitcoin.*|monero.*|terminal(64)?|metatrader.*|robinhood|tradingview|quicken|qw|moneydance|banktivity|gnucash"),
      Words("Wallet|Ledger Live|Trezor|Electrum|Exodus|Coinbase|Binance|Kraken|Bitcoin|Monero|MetaTrader|TradingView|Quicken|Moneydance|Banktivity|GnuCash"), "Finance apps are only for you.")
  ];

  static Regex Names(string any) => new(@"\A(?:" + any + @")\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
  static Regex Words(string any) => new(@"\b(?:" + any + @")\b", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

  /// Why a program is never used, or null. `program`: its file without the ending; `product`: what the file says about itself.
  internal static string? Barred(string program, string product) {
    foreach (var (name, about, why) in Never) if (name.IsMatch(program) || about.IsMatch(product)) return why;
    return null;
  }

  /// The windows that can be chosen, from front to back.
  public Choice[] List() {
    var found = new List<Choice>();
    foreach (var window in Tops()) {
      if (!Usable(window) || GetWindow(window, OwnerOf) != IntPtr.Zero || ((long)GetWindowLongPtrW(window, ExtendedStyle) & ToolWindow) != 0) continue;
      var title = Title(window);
      if (title == "") continue;
      var process = Process(window);
      if (Known(process) is not { } known || known.Barred != null) continue;
      found.Add(new("w" + ++key, known.App, title, window, process, known.Started));
    }
    return [.. found];
  }

  const int MostOpen = 40;

  /// The programs that have a window now, from front to back and each once, minimised ones too. Three texts for each: its file without the ending, its name, and why it is never used, or "".
  /// Nothing in a window is read, and no title is given away. Ours are left out.
  public static string[] Open() {
    var all = new List<string>();
    var had = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    foreach (var window in Tops()) {
      if (had.Count == MostOpen) break;
      if (!IsWindowVisible(window) || DwmGetWindowAttribute(window, Cloaked, out var cloaked, 4) == 0 && cloaked != 0) continue;
      if (GetWindow(window, OwnerOf) != IntPtr.Zero || ((long)GetWindowLongPtrW(window, ExtendedStyle) & ToolWindow) != 0 || Title(window) == "") continue;
      var process = Process(window);
      if (process == GetCurrentProcessId() || Known(process) is not { } known || !had.Add(known.Program)) continue;
      all.AddRange([known.Program, known.App, known.Barred ?? ""]);
    }
    return [.. all];
  }

  static List<IntPtr> Tops() {
    var all = new List<IntPtr>();
    EnumWindows((window, _) => { all.Add(window); return true; }, IntPtr.Zero);
    return all;
  }

  /// On the screen of the person: not hidden, not minimised, and not on another desktop or put to sleep by Windows.
  static bool Usable(IntPtr window) => IsWindowVisible(window) && !IsIconic(window) && !(DwmGetWindowAttribute(window, Cloaked, out var cloaked, 4) == 0 && cloaked != 0);

  static string Title(IntPtr window) {
    var text = new StringBuilder(512);
    GetWindowTextW(window, text, text.Capacity);
    return Clean(text.ToString(), 200);
  }

  /// The program a window belongs to. Around an app from the Store stands a frame of another program, and the app's own window is in it.
  static int Process(IntPtr window) {
    _ = GetWindowThreadProcessId(window, out var process);
    for (var inner = IntPtr.Zero; (inner = FindWindowExW(window, inner, "Windows.UI.Core.CoreWindow", null)) != IntPtr.Zero;) {
      _ = GetWindowThreadProcessId(inner, out var its);
      if (its != process) return (int)its;
    }
    return (int)process;
  }

  /// What a program is and when it was started, or null when Windows does not say, as for one that runs as administrator.
  static (string App, long Started, string? Barred, string Program)? Known(int process) {
    if (process == 0) return null;
    var handle = OpenProcess(QueryLimited, false, process);
    if (handle == IntPtr.Zero) return null;
    try {
      var path = new StringBuilder(1024);
      var size = path.Capacity;
      if (!QueryFullProcessImageNameW(handle, 0, path, ref size) || !GetProcessTimes(handle, out var started, out _, out _, out _)) return null;
      if (Level(handle) is not { } its || Level(GetCurrentProcess()) is not { } ours) return null;
      var program = Path.GetFileNameWithoutExtension(path.ToString());
      string product = "", described = "";
      try { var about = FileVersionInfo.GetVersionInfo(path.ToString()); product = about.ProductName ?? ""; described = about.FileDescription ?? ""; }
      catch (Exception x) when (x is IOException or UnauthorizedAccessException or ArgumentException) { }
      var why = its > ours ? "This program runs as administrator, so DENBOX AI cannot use it." : process == GetCurrentProcessId() ? Never[0].Why : Barred(program, product + "\n" + described);
      return (Clean(described.Trim() is { Length: > 0 } d ? d : program, 100), started, why, Clean(program, 60));
    }
    finally { CloseHandle(handle); }
  }

  /// How much a program may do on this PC, as a number of Windows: 0x2000 for usual ones, more for an administrator.
  static int? Level(IntPtr process) {
    if (!OpenProcessToken(process, TokenQuery, out var token)) return null;
    try {
      _ = GetTokenInformation(token, IntegrityLevel, IntPtr.Zero, 0, out var size);
      if (size <= 0) return null;
      var room = Marshal.AllocHGlobal(size);
      try {
        if (!GetTokenInformation(token, IntegrityLevel, room, size, out _)) return null;
        var sid = Marshal.ReadIntPtr(room);
        return Marshal.ReadInt32(GetSidSubAuthority(sid, Marshal.ReadByte(GetSidSubAuthorityCount(sid)) - 1));
      }
      finally { Marshal.FreeHGlobal(room); }
    }
    finally { CloseHandle(token); }
  }

  /// Why the window cannot be used now, or null: it has to be the same window of the same program that was started at the same moment.
  static Result? Away(Choice target) {
    var desktop = OpenInputDesktop(0, false, ReadObjects);   // not while Windows asks for a password or an administrator
    if (desktop == IntPtr.Zero) return new("gone", "Windows showed its secure screen, so the task ended.");
    CloseDesktop(desktop);
    if (!IsWindow(target.Window)) return new("gone", "The window was closed.");
    if (Process(target.Window) != target.Process || Known(target.Process) is not { } known || known.Started != target.Started) return new("gone", "That program is no longer running.");
    if (known.Barred != null) return new("gone", known.Barred);
    return Usable(target.Window) ? null : new("missed", "The window is minimised or on another desktop. Open it, then go on.");
  }

  /// Brings the window to the front, for the person to take over.
  public void Show(Choice target) { if (Away(target) == null) SetForegroundWindow(target.Window); }

  // ---- reading

  static readonly CacheRequest Wanted = Request();

  static CacheRequest Request() {
    var r = new CacheRequest { TreeScope = TreeScope.Element, TreeFilter = Automation.ControlViewCondition, AutomationElementMode = AutomationElementMode.Full };
    // Not the value: Windows is not even asked for the one of a password.
    foreach (var p in new[] { AutomationElement.RuntimeIdProperty, AutomationElement.ControlTypeProperty, AutomationElement.NameProperty, AutomationElement.AutomationIdProperty, AutomationElement.HelpTextProperty, AutomationElement.IsEnabledProperty,
      AutomationElement.IsOffscreenProperty, AutomationElement.IsPasswordProperty, AutomationElement.ProcessIdProperty, AutomationElement.IsInvokePatternAvailableProperty, AutomationElement.IsTogglePatternAvailableProperty,
      AutomationElement.IsSelectionItemPatternAvailableProperty, AutomationElement.IsExpandCollapsePatternAvailableProperty, AutomationElement.IsScrollPatternAvailableProperty, AutomationElement.IsValuePatternAvailableProperty,
      AutomationElement.IsRangeValuePatternAvailableProperty, AutomationElement.IsTextPatternAvailableProperty }) r.Add(p);
    return r;
  }

  /// A text of the window as it stands in our lines: in one line, and nothing in it can end the quotation marks or look like a word of ours.
  internal static string Clean(string? text, int most) {
    var s = new StringBuilder();
    foreach (var c in text ?? "") {
      if (s.Length >= most) { s.Append('…'); break; }
      if (char.IsWhiteSpace(c) || char.IsControl(c)) { if (s.Length > 0 && s[s.Length - 1] != ' ') s.Append(' '); }
      else if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.Format) s.Append(c == '"' ? '”' : c == '\\' ? '/' : c);
    }
    // Half of a pair would make the message for the service unreadable.
    var whole = Regex.Replace(s.ToString(), @"[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]", "\ufffd");
    return whole.Trim();
  }

  /// The same for what stands in a control, behind its name. There our own marks begin with a comma. With a space that does not break, these words are text and no mark.
  internal static string Content(string? text, int most) => Regex.Replace(Clean(text, most), @"(?<=,) (?=off\b|switched|unavailable|dimmed|private|cut here|no name)|(?<=private:) ", "\u00a0");

  /// A line of text that is no control. One that begins like a line of ours gets a dot before it.
  internal static string Plain(string text) => Regex.IsMatch(text, @"\A(?:\[\d|## Window|--- )") ? "· " + text : text;

  internal static string Line(long n, string kind, string label, string value, string hint) => $"[{n} {kind} \"{label}\"{(label == "" ? ", no name" + (hint == "" ? "" : ": " + hint) : "")}{value}]";

  static bool Has(AutomationElement e, AutomationProperty p) => e.GetCachedPropertyValue(p) is true;
  static string Runtime(AutomationElement e) => e.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) is int[] id ? string.Join(".", id) : "";

  /// Our word for the kind of a control, or "" for what can only be read or has other controls in it.
  static string Kind(AutomationElement e) {
    var t = e.Cached.ControlType;
    if (t == ControlType.Button || t == ControlType.SplitButton) return "button";
    if (t == ControlType.Hyperlink) return "link";
    if (t == ControlType.CheckBox || t == ControlType.RadioButton) return "tick box";
    if (t == ControlType.ComboBox) return "list";
    if (t == ControlType.ListItem || t == ControlType.DataItem || t == ControlType.TreeItem) return "row";
    if (t == ControlType.MenuItem) return "menu item";
    if (t == ControlType.TabItem) return "tab";
    if (t == ControlType.Edit || t == ControlType.Document) return "text field";
    if (t == ControlType.Slider) return "slider";
    if (t == ControlType.Spinner) return "stepper";
    if (Has(e, AutomationElement.IsScrollPatternAvailableProperty)) return "scroll area";
    return t != ControlType.Text && t != ControlType.Window && Has(e, AutomationElement.IsInvokePatternAvailableProperty) ? "control" : "";
  }

  /// The name that is shown. The digits of the calculator of Windows are called One, Two and so on in the language of the PC; their number is in a name that programs use.
  /// A button can be called one thing and show another. Then both stand here, and what is shown comes first, so that the person reads it and the rules see it (TWO in service/compcontrol.py).
  internal static string Label(string name, string id, string drawn = "") {
    if (Regex.Match(id, @"\Anum(\d)Button\z") is { Success: true } digit) return digit.Groups[1].Value;
    if (name.Trim() == "") return Clean(drawn, 200);   // it has no name, and what it shows is all that anybody knows of it
    return drawn == "" || Letters(name).Contains(Letters(drawn)) ? Clean(name, 200) : $"{Clean(drawn, 90)} (named: {Clean(name, 90)})";
  }

  static string Letters(string text) => new(text.Where(char.IsLetterOrDigit).Select(char.ToLowerInvariant).ToArray());

  /// The words that are drawn on a button and are not in its name. Signs without letters do not count.
  static string Drawn(AutomationElement e, string kind) {
    if (kind is not ("button" or "link" or "control")) return "";
    var name = Letters(e.Cached.Name);
    using (Wanted.Activate())
      return string.Join(" ", e.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Text)).Cast<AutomationElement>()
        .Where(t => !t.Cached.IsOffscreen).Select(t => t.Cached.Name ?? "").Where(t => t.Any(char.IsLetter) && !name.Contains(Letters(t))).Take(12));
  }

  static T? Pattern<T>(AutomationElement e, AutomationPattern p) where T : BasePattern => e.TryGetCurrentPattern(p, out var found) ? found as T : null;

  /// The plain text box of Windows with several lines, as in the older Notepad. UI Automation gives its text and no way to change it, but the box itself takes a new text by message,
  /// as from an input method: the program notices the change, and the person can undo it. Zero for any other control, and for a box that can only be read or hides its text.
  static IntPtr Box(AutomationElement e) {
    var window = (IntPtr)e.Current.NativeWindowHandle;
    return window != IntPtr.Zero && Regex.IsMatch(e.Current.ClassName, @"\A(Edit|RichEdit20[AW]|RICHEDIT50W)\z") && ((long)GetWindowLongPtrW(window, Style) & (OnlyRead | Hidden)) == 0 ? window : IntPtr.Zero;
  }

  static void Fill(IntPtr box, string text) {
    text = text.Replace("\r\n", "\n").Replace("\n", "\r\n");
    if (SendMessageTimeoutW(box, SetSelection, IntPtr.Zero, (IntPtr)(-1), AbortIfHung, 2000, out _) == IntPtr.Zero || SendMessageTimeoutW(box, ReplaceSelection, (IntPtr)1, text, AbortIfHung, 2000, out _) == IntPtr.Zero)
      throw new InvalidOperationException();
  }

  /// (what stands in a control now, what is written behind its name). A field for a password is not asked for its text.
  static (string Held, string Shown) Value(AutomationElement e, string kind) {
    var off = Has(e, AutomationElement.IsEnabledProperty) ? "" : ", switched off";
    if (kind == "text field") {
      if (Has(e, AutomationElement.IsPasswordProperty)) return ("", ", private: only the owner fills it");
      var value = Pattern<ValuePattern>(e, ValuePattern.Pattern);
      var held = value?.Current.Value ?? (Pattern<TextPattern>(e, TextPattern.Pattern) is { } text ? text.DocumentRange.GetText(Long + 1) : "");
      var more = held.Length <= Long ? "" : value == null ? ", cut here: the field holds more than this" : $", cut here: the field holds {held.Length - Long} more characters";   // of a plain text only its beginning was fetched, so nobody knows how much more there is
      var closed = value == null ? Box(e) != IntPtr.Zero ? "" : ", unavailable: Windows gives no way to type here" : value.Current.IsReadOnly ? ", unavailable: it can only be read" : "";
      return (held, (held == "" ? "" : $" = \"{Content(held, Long)}\"") + more + closed + off);
    }
    if (kind is "slider" or "stepper") {
      var range = Pattern<RangeValuePattern>(e, RangeValuePattern.Pattern);
      var at = range == null ? "" : range.Current.Value.ToString("0.###", CultureInfo.InvariantCulture);
      return (at, range == null ? ", unavailable: Windows gives no way to move it" : " = " + at + (range.Current.IsReadOnly ? ", unavailable: it can only be read" : "") + off);
    }
    if (kind == "scroll area") {
      if (Pattern<ScrollPattern>(e, ScrollPattern.Pattern) is not { } scroll) return ("", ", unavailable");
      var now = scroll.Current;
      var at = now.VerticallyScrollable ? $"{now.VerticalScrollPercent:0}% down" : now.HorizontallyScrollable ? $"{now.HorizontalScrollPercent:0}% across" : "";
      return (at, at == "" ? "" : ", " + at + off);
    }
    var state = State(e);
    var pressable = state != "" || Has(e, AutomationElement.IsInvokePatternAvailableProperty) || Has(e, AutomationElement.IsSelectionItemPatternAvailableProperty) || Has(e, AutomationElement.IsExpandCollapsePatternAvailableProperty);
    return (state, (state == "" ? "" : " = " + state) + (pressable ? "" : ", unavailable: Windows gives no way to press it") + off);
  }

  /// on, off or partly for what can be switched, chosen for what is chosen in a list, open or closed for what opens. "" for anything else.
  static string State(AutomationElement e) {
    if (Has(e, AutomationElement.IsTogglePatternAvailableProperty) && Pattern<TogglePattern>(e, TogglePattern.Pattern) is { } toggle)
      return toggle.Current.ToggleState switch { ToggleState.On => "on", ToggleState.Off => "off", _ => "partly" };
    if (Has(e, AutomationElement.IsSelectionItemPatternAvailableProperty) && Pattern<SelectionItemPattern>(e, SelectionItemPattern.Pattern) is { } select && select.Current.IsSelected) return "chosen";
    if (Has(e, AutomationElement.IsExpandCollapsePatternAvailableProperty) && Pattern<ExpandCollapsePattern>(e, ExpandCollapsePattern.Pattern) is { } opens)
      return opens.Current.ExpandCollapseState switch { ExpandCollapseState.Expanded => "open", ExpandCollapseState.Collapsed => "closed", _ => "" };
    return "";
  }

  long Number(string runtime) {
    lock (own) {
      if (!numbers.TryGetValue(runtime, out var n)) numbers[runtime] = n = ++number;
      return n;
    }
  }

  public Result Read(Choice target, Gate gate) {
    if (Away(target) is { } why) return why;
    AutomationElement top;
    try { using (Wanted.Activate()) top = AutomationElement.FromHandle(target.Window); }
    catch (ElementNotAvailableException) { return new("gone", "The window was closed."); }
    var (text, found) = Look(target, top, gate);
    if (gate.Left) return new("missed");
    items = found;
    shown = text;
    return new("read", "", text);
  }

  /// The window as lines, with the controls behind their numbers. A dialog of the program is in the tree of its window, and here it comes as a window of its own.
  (string Text, Dictionary<long, Item> Items) Look(Choice target, AutomationElement top, Gate gate) {
    var (lines, found, walker) = (new StringBuilder(), new Dictionary<long, Item>(), TreeWalker.ControlViewWalker);
    _ = GetWindowThreadProcessId(target.Window, out var around);
    var (frame, app) = ((int)around, target.Process);
    var (end, count, cut, lost) = (Net48.Now + Patience, 0, false, false);
    var windows = new Queue<AutomationElement>();
    windows.Enqueue(top);

    void Walk(AutomationElement parent, string window, string above, int depth) {
      AutomationElement? e;
      try { e = walker.GetFirstChild(parent, Wanted); } catch (Exception x) when (Odd(x)) { lost = true; return; }
      while (e != null && !cut) {
        if (++count > Most || Net48.Now > end || lines.Length > Whole || gate.Left) { cut = true; return; }
        var label = above;
        try { if (One(e, window, ref label)) Walk(e, window, label, depth + 1); }
        catch (Exception x) when (Odd(x)) { lost = true; }   // it went away while it was read, or the program answers wrongly for this one
        if (depth >= Deep) return;
        try { e = walker.GetNextSibling(e, Wanted); } catch (Exception x) when (Odd(x)) { lost = true; return; }
      }
    }

    // Writes one line at most. False: what is in it is not looked at.
    bool One(AutomationElement e, string window, ref string label) {
      var type = e.Cached.ControlType;
      if (e.Cached.ProcessId != app && e.Cached.ProcessId != frame) { lost |= !e.Cached.IsOffscreen; return false; }   // a part that belongs to another program, such as a page that WebView2 draws. It is not read, and that is said
      if (type == ControlType.TitleBar || type == ControlType.ScrollBar || type == ControlType.Thumb || type == ControlType.Separator) return false;
      if (type == ControlType.Window) { windows.Enqueue(e); return false; }
      if (e.Cached.IsOffscreen) return type != ControlType.Text && type != ControlType.ListItem && type != ControlType.DataItem && type != ControlType.TreeItem && Kind(e) == "";   // a group can say so although its parts are there
      var name = Clean(e.Cached.Name, Long);
      var kind = Kind(e);
      if (kind == "") {
        if (type == ControlType.Image) { if (name != "") lines.Append("[picture: ").Append(name).Append("]\n"); }
        else if (name != "" && name != label && (type == ControlType.Text || type == ControlType.Group || type == ControlType.StatusBar || type == ControlType.HeaderItem)) lines.Append(Plain(name)).Append('\n');
        return true;
      }
      label = Label(e.Cached.Name, e.Cached.AutomationId, Drawn(e, kind));
      var (held, value) = Value(e, kind);
      if (kind == "scroll area" && value == "") return true;   // it has nothing to scroll now
      var runtime = Runtime(e);
      if (runtime == "") return true;
      var n = Number(runtime);
      found[n] = new(e, kind, label, window, runtime, held, Has(e, AutomationElement.IsPasswordProperty));
      lines.Append(Line(n, kind, label, value, Clean(e.Cached.HelpText is { Length: > 0 } help ? help : e.Cached.AutomationId, 60))).Append('\n');
      return kind is "row" or "tab" or "list" or "scroll area" or "menu item" or "control";
    }

    while (windows.Count > 0 && !cut) {
      var w = windows.Dequeue();
      var title = Clean(w.Cached.Name, 200);
      lines.Append("## Window: ").Append(title).Append('\n');
      Walk(w, title, "", 0);
    }
    if (cut || lost) lines.Append("(There is more in this window than is shown here.)\n");
    return (lines.ToString().TrimEnd('\n'), found);
  }

  /// What programs answer when a control is gone or half ready. It is about that one control, and the rest of the window can still be read.
  static bool Odd(Exception x) => x is ElementNotAvailableException or InvalidOperationException or COMException or ArgumentException or NotImplementedException;

  // ---- one step

  static readonly Result Changed = new("missed", "The control changed before this could be done, so nothing was done.");

  public Result Do(Choice target, Act act, Gate gate) {
    if (Away(target) is { } why) return why;
    Result Again(Result o) => new(o.State, o.Said, Read(target, gate) is { State: "read" } now ? now.Text : null);
    if (!items.TryGetValue(act.Number, out var item)) return Again(new("missed", "There is no control with that number now."));
    // Everything is asked for anew at the last moment, because the window can have changed since the service saw it.
    AutomationElement e;
    string held;
    try {
      e = item.Element.GetUpdatedCache(Wanted);
      if (Runtime(e) != item.Runtime || Kind(e) != act.Kind || Label(e.Cached.Name, e.Cached.AutomationId, Drawn(e, act.Kind)) != act.Label || item.Window != act.Window || e.Cached.IsOffscreen) return Again(Changed);
      if (e.Cached.IsPassword || item.Secret) return new("refused", "That field is private. Only you fill it in.");
      if (!e.Cached.IsEnabled) return Again(new("missed", "That control is switched off in the program."));
      held = Value(e, act.Kind).Held;
      if (act.Kind != "scroll area" && held != item.Held) return Again(Changed);
    }
    catch (Exception x) when (Odd(x)) { return Again(Changed); }
    if (Blocked(e, target)) return Again(new("missed", "Another window or a dialog is in front now, so nothing was done."));
    var (does, wrong) = Way(e, act);
    if (does == null) return Again(new("missed", wrong));
    var before = shown;
    if (!gate.Send()) return new("held");   // stopped, paused or given up in the meantime. From here on the step is sent
    try { does(); }
    catch (ElementNotEnabledException) { return Again(new("failed", "That control is switched off in the program.")); }
    catch (ElementNotAvailableException) { return Again(new("unknown", "The control went away while this was done.")); }
    catch (Exception x) when (Odd(x)) { return Again(new("unknown", "The program reported a fault while this was done.")); }
    return Judge(target, act, item, held, before, gate);
  }

  /// Whether a dialog of the program keeps its window closed to everything else. The control in the dialog itself is free.
  static bool Blocked(AutomationElement e, Choice target) {
    if (IsWindowEnabled(target.Window)) return false;
    for (var up = e; up != null; up = TreeWalker.ControlViewWalker.GetParent(up))
      if (up.Current.ControlType == ControlType.Window) return up.Current.NativeWindowHandle == unchecked((int)(long)target.Window);
    return true;
  }

  /// How the program lets this be done, or why it cannot be done. Nothing is done yet.
  static (Action? Does, string Wrong) Way(AutomationElement e, Act act) {
    const string no = "The program gives no way to do this through Windows, so nothing was done.";
    if (act.Do == "type") {
      if (act.Kind != "text field" || act.Text is not { } text) return (null, no);
      if (Pattern<ValuePattern>(e, ValuePattern.Pattern) is { } value) return value.Current.IsReadOnly ? (null, no) : (() => value.SetValue(text), "");
      var box = Box(e);
      return box == IntPtr.Zero ? (null, no) : (() => Fill(box, text), "");
    }
    if (act.Do == "scroll") {
      if (Pattern<ScrollPattern>(e, ScrollPattern.Pattern) is not { } scroll) return (null, no);
      var now = scroll.Current;
      var across = act.Direction is "left" or "right";
      var (can, at, back) = (across ? now.HorizontallyScrollable : now.VerticallyScrollable, across ? now.HorizontalScrollPercent : now.VerticalScrollPercent, act.Direction is "up" or "left" or "top");
      if (!can) return (null, "It cannot be scrolled that way.");
      if (back ? at <= 0 : at >= 100) return (null, "It is already at that end.");
      var step = back ? ScrollAmount.LargeDecrement : ScrollAmount.LargeIncrement;
      if (act.Direction is "top" or "bottom") return (() => scroll.SetScrollPercent(ScrollPattern.NoScroll, back ? 0 : 100), "");
      if (act.Direction is not ("up" or "down" or "left" or "right")) return (null, no);
      return (() => scroll.Scroll(across ? step : ScrollAmount.NoAmount, across ? ScrollAmount.NoAmount : step), "");
    }
    if (act.Do == "adjust") {
      if (act.Kind is not ("slider" or "stepper") || act.Direction is not ("up" or "down") || Pattern<RangeValuePattern>(e, RangeValuePattern.Pattern) is not { } range || range.Current.IsReadOnly) return (null, no);
      var now = range.Current;
      var by = now.SmallChange > 0 ? now.SmallChange : (now.Maximum - now.Minimum) / 20;
      var to = Math.Min(now.Maximum, Math.Max(now.Minimum, now.Value + (act.Direction == "up" ? by : -by)));
      if (to == now.Value || double.IsNaN(to)) return (null, "It is already at that end.");
      return (() => range.SetValue(to), "");
    }
    if (act.Do != "press" || act.Kind is "text field" or "slider" or "stepper" or "scroll area") return (null, no);
    var (invoke, toggle, select, opens) = (Pattern<InvokePattern>(e, InvokePattern.Pattern), Pattern<TogglePattern>(e, TogglePattern.Pattern), Pattern<SelectionItemPattern>(e, SelectionItemPattern.Pattern), Pattern<ExpandCollapsePattern>(e, ExpandCollapsePattern.Pattern));
    if (opens?.Current.ExpandCollapseState == ExpandCollapseState.LeafNode) opens = null;
    void Open() { if (opens!.Current.ExpandCollapseState == ExpandCollapseState.Expanded) opens.Collapse(); else opens.Expand(); }
    if (act.Kind is "row" or "tab" && select != null) return (select.Select, "");
    if (act.Kind == "list" && opens != null) return (Open, "");
    if (toggle != null) return (toggle.Toggle, "");
    if (act.Kind == "tick box" && select != null) return (select.Select, "");
    if (invoke != null) return (invoke.Invoke, "");
    if (select != null) return (select.Select, "");
    if (opens != null) return (Open, "");
    return (null, no);
  }

  /// Reads the window again and says what that shows, and no more than that.
  Result Judge(Choice target, Act act, Item item, string held, string before, Gate gate) {
    Result now;
    string? after = null;
    var (there, end) = (false, Net48.Now + 1500);
    do {   // some programs show it only after a moment
      Thread.Sleep(150);
      now = Read(target, gate);
      if (gate.Left) return new("lost");
      if (now.State != "read") return now.State == "gone" ? now : new("unknown", now.Said);
      there = items.TryGetValue(act.Number, out var again);
      after = again?.Held;
    } while (shown == before && Net48.Now < end);
    Result Is(string state, string said) => new(state, said, now.Text);
    if (act.Do == "type") return !there ? Is("unknown", "The field is no longer there.") : Same(after, act.Text) ? Is("verified", "The field now holds the text.") : Is("failed", "The field shows something else than what was typed.");
    if (act.Do is "scroll" or "adjust") return there && after != held ? Is("verified", $"It is now at {after}.") : Is("unknown", "Its position looks the same as before.");
    if (!there && Windows(shown) < Windows(before)) return Is("verified", "Its window closed.");
    if (there && after != held && after != "") return Is("verified", $"It is now {after}.");
    if (there && act.Kind == "tick box") return after == "chosen" ? Is("verified", "It is now chosen.") : Is("failed", "It did not change.");
    if (shown == before) return Is("unknown", "The window looks the same as before.");
    var texts = Fresh(before, shown);   // it came after the step; whether it came from it, nobody can say
    return Is("unknown", texts == "" ? "The window looks different from before, but nothing shows that this step did it." : $"After it the window shows {texts}.");
  }

  /// The texts that a window did not show before, at most three and cut short. No controls: those are in the list anyway.
  internal static string Fresh(string before, string now) {
    var had = new HashSet<string>(before.Split('\n'));
    return string.Join(", ", now.Split('\n').Where(l => l.Trim() != "" && l[0] is not ('[' or '#' or '(') && !had.Contains(l)).Distinct().Take(3).Select(l => "“" + Clean(l, 60).Replace('”', '"') + "”"));
  }

  static int Windows(string text) => Regex.Matches(text, "^## Window: ", RegexOptions.Multiline).Count;

  /// A field may keep the ends of lines in another way than they were typed.
  internal static bool Same(string? a, string? b) => a != null && b != null && a.Replace("\r\n", "\n").Replace('\r', '\n').TrimEnd('\n') == b.Replace("\r\n", "\n").Replace('\r', '\n').TrimEnd('\n');

  const uint OwnerOf = 4, QueryLimited = 0x1000, TokenQuery = 8, ReadObjects = 1;
  const uint SetSelection = 0xB1, ReplaceSelection = 0xC2, AbortIfHung = 2;   // EM_SETSEL, EM_REPLACESEL, SMTO_ABORTIFHUNG
  const long OnlyRead = 0x800, Hidden = 0x20;   // ES_READONLY, ES_PASSWORD
  const int Style = -16, ExtendedStyle = -20, ToolWindow = 0x80, Cloaked = 14, IntegrityLevel = 25;
  delegate bool EachWindow(IntPtr window, IntPtr more);
  [DllImport("user32.dll")] static extern bool EnumWindows(EachWindow each, IntPtr more);
  [DllImport("user32.dll")] static extern bool IsWindow(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
  [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
  [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr window, uint which);
  [DllImport("user32.dll")] static extern IntPtr GetWindowLongPtrW(IntPtr window, int which);
  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SendMessageTimeoutW(IntPtr window, uint message, IntPtr first, IntPtr second, uint how, uint wait, out IntPtr result);
  [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr SendMessageTimeoutW(IntPtr window, uint message, IntPtr first, string second, uint how, uint wait, out IntPtr result);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr window, StringBuilder text, int size);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowExW(IntPtr parent, IntPtr after, string kind, string? title);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
  [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr window, int which, out int value, int size);
  [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr OpenProcess(uint access, bool inherit, int process);
  [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
  [DllImport("kernel32.dll")] static extern int GetCurrentProcessId();
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool QueryFullProcessImageNameW(IntPtr process, uint flags, StringBuilder path, ref int size);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetProcessTimes(IntPtr process, out long started, out long ended, out long kernel, out long user);
  [DllImport("advapi32.dll", SetLastError = true)] static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);
  [DllImport("advapi32.dll", SetLastError = true)] static extern bool GetTokenInformation(IntPtr token, int kind, IntPtr room, int size, out int needed);
  [DllImport("advapi32.dll")] static extern IntPtr GetSidSubAuthorityCount(IntPtr sid);
  [DllImport("advapi32.dll")] static extern IntPtr GetSidSubAuthority(IntPtr sid, int which);
}
