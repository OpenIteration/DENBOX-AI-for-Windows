using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

namespace Denbox;

/// Sends keys and movements with SendInput. Windows has one stream for the keyboard and the mouse, shared by all programs, and gives it to the window in front. So it is asked right before each event
/// whether that is the approved one (GameWindow.Ready), and that is a check a moment before, not a promise. Every event carries our mark. Keys are sent by their place on the keyboard.
sealed class GameSink(long mark) : IGameSink {
  [StructLayout(LayoutKind.Sequential)] struct Mouse { public int X, Y; public uint Data, Flags, Time; public nuint Extra; }
  [StructLayout(LayoutKind.Sequential)] struct Key { public ushort Virtual, Scan; public uint Flags, Time; public nuint Extra; }
  [StructLayout(LayoutKind.Explicit)] struct Either { [FieldOffset(0)] public Mouse Mouse; [FieldOffset(0)] public Key Key; }
  [StructLayout(LayoutKind.Sequential)] struct Input { public uint Type; public Either Of; }
  [StructLayout(LayoutKind.Sequential)] internal struct Dot { public int X, Y; }
  [StructLayout(LayoutKind.Sequential)] struct Pointer { public uint Size, Flags; public IntPtr Shape; public Dot At; }

  /// A place on the keyboard that no key has. Its release with our mark only shows that the ear hears, and the ear lets nobody else have it.
  internal const uint Nobody = 0xE8;
  long keys, buttons;
  /// Sends on another thread, the one of the ear, and waits for it. False: not in time, and then it is not sent any more.
  public volatile Func<Func<bool>, bool>? Through;
  public IntPtr Only { get; set; }
  /// The approved window. Without one nothing goes down and nothing moves; letting go always works.
  public IntPtr Window;
  /// How many keys and buttons were sent, each press and each release, for the check whether the ear still hears.
  public (long Keys, long Buttons) Sent => (Interlocked.Read(ref keys), Interlocked.Read(ref buttons));
  /// When something was sent last, in the milliseconds of GetLastInputInfo.
  public volatile uint Last;

  bool Send(Input one, bool goes) => goes && Through is { } way ? way(() => Send(one)) : Send(one);   // letting go never waits for another thread
  bool Send(Input one) {
    Last = GetTickCount();
    // Windows asks the hooks in the middle of this call and only then gives the event to the window in front. The shorter that way, the smaller the chance that another window comes to the front on it:
    // so nothing else gets the processor meanwhile.
    var me = GetCurrentThread();
    var was = GetThreadPriority(me);
    SetThreadPriority(me, 15);   // THREAD_PRIORITY_TIME_CRITICAL, for some millionths of a second
    try { return SendInput(1, [one], Marshal.SizeOf<Input>()) == 1; }
    finally { SetThreadPriority(me, was); }
  }
  bool SendMouse(uint flags, int x = 0, int y = 0, int data = 0, bool goes = true) => Send(new() { Type = 0, Of = new() { Mouse = new() { X = x, Y = y, Data = unchecked((uint)data), Flags = flags, Extra = (nuint)mark } } }, goes);

  // ---- to one window alone

  public IntPtr Part() {
    if (Window == IntPtr.Zero) return IntPtr.Zero;
    var t = new Typing { Size = (uint)Marshal.SizeOf<Typing>() };
    return GetGUIThreadInfo(GetWindowThreadProcessId(Window, out _), ref t) && t.Focus != IntPtr.Zero && GetAncestor(t.Focus, 2) == Window ? t.Focus : Window;   // GA_ROOT
  }

  /// A key as a message. No other window can get it. Many games do not look at messages, and what asks Windows which keys are down hears nothing of it either.
  bool Post(int place, bool down) {
    if (place >= GameKeys.Mouse) return !down;   // nothing of the mouse goes this way, so there is nothing to let go of
    if (down ? GetAncestor(Only, 2) != Window : !IsWindow(Only)) return !down;   // a window that is gone holds no key
    var layout = GetKeyboardLayout(GetWindowThreadProcessId(Only, out _));
    var alt = GameKeys.Alts.Contains(place);
    return PostMessageW(Only, (uint)((alt ? 0x104 : 0x100) + (down ? 0 : 1)), new IntPtr(GameKeys.Meaning(place, layout)), new IntPtr(GameKeys.About(place, down)));   // WM_KEYDOWN, WM_SYSKEYDOWN, and the ends of both
  }

  public void Probe() { if (Send(new() { Type = 1, Of = new() { Key = new() { Virtual = (ushort)Nobody, Flags = 2, Extra = (nuint)mark } } })) Interlocked.Increment(ref keys); }

  public bool Press(int place, bool down) {
    if (down && Window == IntPtr.Zero) return false;
    if (Only != IntPtr.Zero) return Post(place, down);
    if (place >= GameKeys.Mouse) {
      var n = place - GameKeys.Mouse;
      if (n < 2 && GetSystemMetrics(23) != 0) n = 1 - n;   // SM_SWAPBUTTON: Windows exchanges the two after this
      uint[] flags = [2, 4, 8, 0x10, 0x20, 0x40];   // MOUSEEVENTF_LEFTDOWN, LEFTUP, RIGHTDOWN and so on
      if (!SendMouse(flags[n * 2 + (down ? 0 : 1)], goes: down)) return false;
      Interlocked.Increment(ref buttons);
      return true;
    }
    var far = (place & GameKeys.Far) != 0;
    var one = new Input { Type = 1, Of = new() { Key = new() { Scan = (ushort)(place & 0x7F), Flags = 8u | (far ? 1u : 0) | (down ? 0 : 2u), Extra = (nuint)mark } } };   // KEYEVENTF_SCANCODE, EXTENDEDKEY, KEYUP
    if (!Send(one, down)) return false;
    Interlocked.Increment(ref keys);
    return true;
  }

  /// Where the pointer is, and whether it can be seen. Games that turn the view with the mouse hide it.
  internal static (Point At, bool Shown) Now() {
    var p = new Pointer { Size = (uint)Marshal.SizeOf<Pointer>() };
    return GetCursorInfo(ref p) ? (new(p.At.X, p.At.Y), (p.Flags & 1) != 0) : (new(int.MinValue, int.MinValue), true);
  }

  /// A place of the window in points of the screen, always one inside it.
  internal static Point Spot(Rectangle box, double x, double y) => new(box.X + Math.Max(0, Math.Min(box.Width - 1, (int)(x * box.Width))), box.Y + Math.Max(0, Math.Min(box.Height - 1, (int)(y * box.Height))));

  /// With a pointer that can be seen, the pointer goes that far and stays in the window. Without one only the movement is sent, as from the mouse itself.
  public bool Move(int dx, int dy) {
    if (Window == IntPtr.Zero || Only != IntPtr.Zero) return false;
    var (at, shown) = Now();
    if (!shown) return SendMouse(1, dx, dy);   // MOUSEEVENTF_MOVE
    return GameWindow.Frame(Window) is { Width: > 0, Height: > 0 } box && To(new(Math.Max(box.X, Math.Min(box.Right - 1, at.X + dx)), Math.Max(box.Y, Math.Min(box.Bottom - 1, at.Y + dy))));
  }
  public bool Point(double x, double y) => Window != IntPtr.Zero && Only == IntPtr.Zero && GameWindow.Frame(Window) is { Width: > 0, Height: > 0 } box && To(Spot(box, x, y));

  /// Windows counts all screens together from 0 to 65,535.
  bool To(Point p) {
    int left = GetSystemMetrics(76), top = GetSystemMetrics(77), wide = GetSystemMetrics(78), high = GetSystemMetrics(79);
    return wide > 0 && high > 0 && SendMouse(0xC001, Share(p.X - left, wide), Share(p.Y - top, high));   // MOUSEEVENTF_ABSOLUTE, VIRTUALDESK, MOVE
  }
  internal static int Share(int at, int of) => (int)(((long)at * 65536 + of - 1) / of);

  public bool Wheel(int dx, int dy) => Window != IntPtr.Zero && Only == IntPtr.Zero && (dy == 0 || SendMouse(0x800, data: dy * 120)) && (dx == 0 || SendMouse(0x1000, data: dx * 120));

  [StructLayout(LayoutKind.Sequential)] internal struct Typing { public uint Size, Flags; public IntPtr Active, Focus, Capture, Menu, Moving, Caret; public int Left, Top, Right, Bottom; }   // GUITHREADINFO
  [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref Typing it);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out int process);
  [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint which);
  [DllImport("user32.dll")] static extern bool IsWindow(IntPtr window);
  [DllImport("user32.dll")] static extern IntPtr GetKeyboardLayout(uint thread);
  [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr window, uint message, IntPtr first, IntPtr second);
  [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint count, [In] Input[] all, int size);
  [DllImport("user32.dll")] internal static extern int GetSystemMetrics(int which);
  [DllImport("user32.dll")] static extern bool GetCursorInfo(ref Pointer it);
  [DllImport("kernel32.dll")] static extern uint GetTickCount();
  [DllImport("kernel32.dll")] internal static extern IntPtr GetCurrentThread();
  [DllImport("kernel32.dll")] static extern int GetThreadPriority(IntPtr thread);
  [DllImport("kernel32.dll")] internal static extern bool SetThreadPriority(IntPtr thread, int priority);
}

/// Hears from Windows, while a window is approved, that another window came to the front. Windows tells it afterwards and to a thread of ours; no program is touched for it.
sealed class GameNews : IDisposable {
  delegate void Seen(IntPtr hook, uint what, IntPtr window, int thing, int child, uint thread, uint time);
  [StructLayout(LayoutKind.Sequential)] struct Post { public IntPtr Window; public uint Message; public IntPtr First, Second; public uint Time; public GameSink.Dot At; }   // MSG
  readonly Seen onFront;
  readonly ManualResetEventSlim there = new(false);
  volatile bool over;
  uint number;

  public GameNews(Action front) {
    onFront = (_, _, _, _, _, _, _) => front();
    new Thread(Listen) { IsBackground = true, Name = "game news", Priority = ThreadPriority.Highest }.Start();
  }

  void Listen() {
    GameSink.SetThreadPriority(GameSink.GetCurrentThread(), 15);
    var hook = SetWinEventHook(3, 3, IntPtr.Zero, onFront, 0, 0, 0);   // EVENT_SYSTEM_FOREGROUND
    number = GetCurrentThreadId();
    _ = PeekMessageW(out _, IntPtr.Zero, 0, 0, 0);   // from here on this thread has a line for messages, so Dispose can end it
    there.Set();
    while (!over && GetMessageW(out var m, IntPtr.Zero, 0, 0) > 0) DispatchMessageW(ref m);
    if (hook != IntPtr.Zero) UnhookWinEvent(hook);
  }

  public void Dispose() {
    over = true;
    if (there.Wait(1000)) PostThreadMessageW(number, 0x12, IntPtr.Zero, IntPtr.Zero);   // WM_QUIT
  }

  [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module, Seen seen, uint process, uint thread, uint how);
  [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
  [DllImport("user32.dll")] static extern int GetMessageW(out Post message, IntPtr window, uint first, uint last);
  [DllImport("user32.dll")] static extern bool PeekMessageW(out Post message, IntPtr window, uint first, uint last, uint how);
  [DllImport("user32.dll")] static extern IntPtr DispatchMessageW(ref Post message);
  [DllImport("user32.dll")] static extern bool PostThreadMessageW(uint thread, uint message, IntPtr first, IntPtr second);
  [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
}

/// Hears the keyboard and the mouse while a lease runs, and changes nothing of the person's in them. Windows asks its hook on one thread, and it waits for the answer before anybody gets the key: so that
/// thread only puts what it heard into a line, and another one thinks about it. One of these is good for one listening. Our own presses and movements pass here last before a window gets them, so one
/// that comes after another window took the front is held back here. Letting go always passes. They are also sent on the thread of the hooks: then Windows asks it in the middle of the same call, and no
/// other thread has to wake between the look at the window in front and the press.
sealed class GameEar : IDisposable {
  [StructLayout(LayoutKind.Sequential)] struct Key { public uint Virtual, Scan, Flags, Time; public nuint Extra; }   // KBDLLHOOKSTRUCT
  [StructLayout(LayoutKind.Sequential)] struct Mouse { public GameSink.Dot At; public uint Data, Flags, Time; public nuint Extra; }   // MSLLHOOKSTRUCT
  [StructLayout(LayoutKind.Sequential)] struct Post { public IntPtr Window; public uint Message; public IntPtr First, Second; public uint Time; public GameSink.Dot At; }   // MSG
  delegate IntPtr Hook(int code, IntPtr message, IntPtr about);

  readonly nuint mark;
  readonly Action<GameHeard> heard;
  readonly BlockingCollection<GameHeard> line = new();
  readonly ManualResetEventSlim there = new(false);
  readonly Thread hooks, mind;
  readonly Hook onKey, onMouse;   // kept here, or .NET would clear them away while Windows still calls them
  readonly Action front;
  readonly Func<int, bool> still;
  sealed class Job(Func<bool> act) { public readonly Func<bool> Act = act; public int State; public bool Result; public readonly ManualResetEventSlim Done = new(false); }   // State: 0 waits, 1 begun, 2 given up
  readonly ConcurrentQueue<Job> jobs = new();
  static long late;
  /// How many of our own presses and movements were held back here.
  internal static long Late => Interlocked.Read(ref late);
  uint number;
  volatile bool open, over;
  long keys, buttons;

  /// `heard` for every event without our mark; `front` when one of ours was held back; `still` whether this place, or -1 for a movement, may go to the window in front, asked for each event of ours, so
  /// it must not wait.
  public GameEar(long mark, Action<GameHeard> heard, Action front, Func<int, bool> still) {
    if (mark is <= 0 or > int.MaxValue) throw new ArgumentOutOfRangeException(nameof(mark));   // a longer one comes back shortened from the mouse, and our own events would count as the person's
    this.mark = (nuint)mark; this.heard = heard; this.front = front; this.still = still;
    onKey = OnKey; onMouse = OnMouse;
    hooks = new Thread(Listen) { IsBackground = true, Name = "game ear", Priority = ThreadPriority.Highest };
    mind = new Thread(Think) { IsBackground = true, Name = "game person", Priority = ThreadPriority.Highest };
    hooks.Start(); mind.Start();
  }

  /// Whether it hears. Waits a moment for one that was just made.
  public bool Ready() => there.Wait(1000) && open;
  public bool Open => open;
  /// How many of our own keys and buttons came by. Windows takes a hook away without a word when it was slow, and then these stand still.
  public (long Keys, long Buttons) Echo => (Interlocked.Read(ref keys), Interlocked.Read(ref buttons));

  void Listen() {
    var me = GetModuleHandleW(null);
    GameSink.SetThreadPriority(GameSink.GetCurrentThread(), 15);
    IntPtr a = SetWindowsHookExW(13, onKey, me, 0), b = SetWindowsHookExW(14, onMouse, me, 0);   // WH_KEYBOARD_LL, WH_MOUSE_LL
    try {
      number = GetCurrentThreadId();
      _ = PeekMessageW(out _, IntPtr.Zero, 0, 0, 0);   // from here on this thread has a line for messages, so Dispose can end it
      open = a != IntPtr.Zero && b != IntPtr.Zero;
      there.Set();
      if (!open) return;
      while (!over && GetMessageW(out var m, IntPtr.Zero, 0, 0) > 0) {
        while (jobs.TryDequeue(out var j)) if (Interlocked.CompareExchange(ref j.State, 1, 0) == 0) { j.Result = j.Act(); j.Done.Set(); }
        DispatchMessageW(ref m);
      }
    }
    finally {
      open = false;
      there.Set();
      if (a != IntPtr.Zero) UnhookWindowsHookEx(a);
      if (b != IntPtr.Zero) UnhookWindowsHookEx(b);
      line.CompleteAdding();
    }
  }

  /// One of our own events. The hooks of other programs come first, because they take time, and then the window in front is looked at: so nothing is left between that and the window but Windows itself.
  IntPtr Pass(int code, IntPtr message, IntPtr about, bool up, int place) {
    var said = CallNextHookEx(IntPtr.Zero, code, message, about);
    if (up || said != IntPtr.Zero || still(place)) return said;
    Interlocked.Increment(ref late);
    front();
    return new(1);
  }

  /// Does it on the thread of the hooks and waits for that. What could not begin within a tenth of a second is not done at all.
  public bool Do(Func<bool> act) {
    if (!open) return false;
    var j = new Job(act);
    jobs.Enqueue(j);
    PostThreadMessageW(number, 0x8000, IntPtr.Zero, IntPtr.Zero);   // WM_APP: only to wake it
    if (!j.Done.Wait(100) && Interlocked.CompareExchange(ref j.State, 2, 0) == 0) return false;
    return !j.Done.Wait(3000) || j.Result;   // begun and never heard of again: it counts as sent, so that somebody lets go of it
  }

  void Think() { foreach (var h in line.GetConsumingEnumerable()) heard(h); }

  void Put(GameHeard h) { try { line.Add(h); } catch (InvalidOperationException) { } }   // it is over

  IntPtr OnKey(int code, IntPtr message, IntPtr about) {
    if (code == 0) {
      var k = Marshal.PtrToStructure<Key>(about);
      if (k.Extra == mark && k.Virtual == GameSink.Nobody) { Interlocked.Increment(ref keys); return new(1); }
      if (k.Extra == mark) { Interlocked.Increment(ref keys); return Pass(code, message, about, (k.Flags & 0x80) != 0, PlaceOf(k.Virtual, k.Scan, k.Flags)); }
      else if (PlaceOf(k.Virtual, k.Scan, k.Flags) is >= 0 and var place) Put(new((k.Flags & 0x80) != 0 ? "up" : "down", place));   // LLKHF_UP
    }
    return CallNextHookEx(IntPtr.Zero, code, message, about);
  }

  /// The place of a key as Windows tells it here, or -1 for one that Windows made up itself: beside AltGr it reports a Ctrl that nobody pressed, with a number above 0xFF.
  internal static int PlaceOf(uint key, uint scan, uint flags) {
    if (scan > 0xFF) return -1;
    var far = (flags & 1) != 0;   // LLKHF_EXTENDED
    if ((scan & 0x7F) == 0) {   // another program sent a key by its meaning and not by its place
      scan = MapVirtualKeyW(key, 4);   // MAPVK_VK_TO_VSC_EX
      // Windows gives the arrows and the keys above them without the sign that they are extended, because the digits at the right have the same place.
      far = scan >> 8 is 0xE0 or 0xE1 || key is >= 0x21 and <= 0x28 or 0x2D or 0x2E;
    }
    var place = (int)(scan & 0x7F);
    return place == GameKeys.RightShift ? place : place | (far ? GameKeys.Far : 0);   // the right Shift comes as an extended key here, and is none
  }

  IntPtr OnMouse(int code, IntPtr message, IntPtr about) {
    if (code == 0) {
      var m = Marshal.PtrToStructure<Mouse>(about);
      var (kind, place) = (int)message switch {
        0x200 => ("move", -1), 0x201 => ("down", 256), 0x202 => ("up", 256), 0x204 => ("down", 257), 0x205 => ("up", 257), 0x207 or 0x20B => ("down", 258), 0x208 or 0x20C => ("up", 258), 0x20A or 0x20E => ("wheel", -1), _ => ("", -1)
      };
      if (m.Extra == mark) { if (place >= 0) Interlocked.Increment(ref buttons); return Pass(code, message, about, kind == "up", place); }
      else if (kind == "move") {
        // The pointer has not moved yet, so the difference is the movement, also in a game that puts it back to the middle each time.
        if (GetCursorPos(out var from)) { var n = Math.Abs(m.At.X - from.X) + Math.Abs(m.At.Y - from.Y); if (n > 0) Put(new("move", -1, n)); }
      }
      else if (kind != "") Put(new(kind, place));
    }
    return CallNextHookEx(IntPtr.Zero, code, message, about);
  }

  /// Does not wait: it is also called by the thread that thinks.
  public void Dispose() {
    over = true;
    if (there.Wait(1000) && number != 0) PostThreadMessageW(number, 0x12, IntPtr.Zero, IntPtr.Zero);   // WM_QUIT
  }

  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetWindowsHookExW(int kind, Hook hook, IntPtr module, uint thread);
  [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
  [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr message, IntPtr about);
  [DllImport("user32.dll")] static extern int GetMessageW(out Post message, IntPtr window, uint first, uint last);
  [DllImport("user32.dll")] static extern bool PeekMessageW(out Post message, IntPtr window, uint first, uint last, uint how);
  [DllImport("user32.dll")] static extern IntPtr DispatchMessageW(ref Post message);
  [DllImport("user32.dll")] static extern bool PostThreadMessageW(uint thread, uint message, IntPtr first, IntPtr second);
  [DllImport("user32.dll")] static extern uint MapVirtualKeyW(uint code, uint how);
  [DllImport("user32.dll")] static extern bool GetCursorPos(out GameSink.Dot at);
  [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandleW(string? name);
}

/// What a program is, and why it is left alone.
static class GameWho {
  /// Programs that start, sell or update games. Their windows ask for accounts, terms and money.
  internal static readonly Regex Launchers = new(@"steam|epicgames|epic games|gog.?galaxy|galaxyclient|battle\.net|blizzard|^origin(\.exe)?$|^ea( app|desktop)?(\.exe)?$|eadesktop|electronicarts|ubisoft|uplay|^upc(\.exe)?$|riot.?client|rockstar.?games.?launcher|itch\.io|^itch(\.exe)?$|minecraft.?launcher|heroic|playnite|gamingservices|xboxpcapp|^xbox$|winstore|microsoft store|launcher",
    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
  internal static readonly Regex Guards = new(@"easy.?anti.?cheat|battl.?eye|^beservice|vanguard|^vgc|^vgk|punkbuster|anti.?cheat|start_protected_game|xigncode|gameguard|nprotect|equ8|mhyprot|faceit|ace.?base", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

  /// Programs for something else than playing: talk, letters, office, plans, pictures, files, music. gamewire.py has the names that both systems share. All that belongs to Windows itself is known by its
  /// folder and product.
  static readonly Regex Others = new(@"\A(?:winword|excel|powerpnt|outlook|olk|hxoutlook|hxcalendarappimm|onenotem?|msaccess|mspub|visio|winproj|lync|(ms-?)?teams|onedrive|skype(app)?|slack|whatsapp(\..*)?|telegram|signal|discord(ptb|canary)?|zoom|cpthost|(cisco)?webex.*|ciscocollabhost|messenger|wechat|weixin|qq|line|viber|element|thunderbird|mailbird|emclient|protonmail.*|proton mail.*|spark|superhuman|evernote|notion.*|obsidian|todoist|linear|jira.*|trello|asana|figma|canva|sketchup|notepad|wordpad|mspaint|paintdotnet|calc(ulatorapp)?|snippingtool|screenclippinghost|microsoft\.photos|photosapp|acrord32|acrobat|foxit.*|sumatrapdf|soffice(\.bin)?|swriter|scalc|simpress|wps|et|wpp|photoshop|illustrator|indesign|lightroom.*|afterfx|adobe.*|gimp.*|inkscape|blender|autocad|acad|spotify|vlc|itunes|applemusic|wmplayer|dropbox|googledrivefs|box|winrar|7zfm|filezilla|winscp|totalcmd(64)?|obs(64)?|docusign.*|qbw|quickbooks.*|whatsapp desktop)\z",
    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
  static readonly Regex OthersSay = new(@"Microsoft.? (Office|365|Outlook|Teams|Word|Excel|PowerPoint|OneNote|OneDrive|Access|Project|Visio)|Microsoft.? Windows.? Operating System|LibreOffice|OpenOffice|\bAdobe\b|\bSlack\b|\bWhatsApp\b|\bTelegram\b|\bDiscord\b|\bZoom (Meetings|Workplace)\b|\bWebex\b|\bThunderbird\b|\bSpotify\b",
    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
  /// Where the known shops for games put them.
  static readonly Regex Shelves = new(@"\\(steamapps\\common|Epic Games|GOG Games|GOG Galaxy\\Games|itch\\apps|XboxGames|EA Games|Origin Games|Ubisoft Game Launcher\\games)\\", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
  static readonly Regex Own = new(@"\A" + Regex.Escape(Environment.GetFolderPath(Environment.SpecialFolder.Windows)) + @"\\", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

  internal static bool Other(string program, string about) => Others.IsMatch(program) || OthersSay.IsMatch(about);
  /// Whether it is a game by its own word, or lies where a shop for games puts them. Its title says nothing about that. Windows has no list of kinds as the Mac has; games of the Xbox app bring a file that says it.
  internal static bool Game(string path) {
    if (Shelves.IsMatch(path)) return true;
    try { return Path.GetDirectoryName(path) is { Length: > 0 } folder && File.Exists(Path.Combine(folder, "MicrosoftGame.config")); }
    catch (ArgumentException) { return false; }
  }

  /// `Wrong`: nothing, or barred, launcher, ordinary, guarded or administrator.
  public sealed class About(string app, string file, long started, string wrong, bool game) {
    public bool Game => game;
    public string App => app;
    public string File => file;
    public long Started => started;
    public string Wrong => wrong;
  }

  /// What a process is, or null when Windows does not say. `deep`: also looks for a guard among the files of the game.
  public static About? Of(int process, bool deep) {
    var handle = OpenProcess(0x1000, false, process);   // PROCESS_QUERY_LIMITED_INFORMATION
    if (handle == IntPtr.Zero) return null;
    try {
      var path = new StringBuilder(1024);
      var size = path.Capacity;
      if (!QueryFullProcessImageNameW(handle, 0, path, ref size) || !GetProcessTimes(handle, out var began, out _, out _, out _)) return null;
      var (app, wrong) = Judge(path.ToString(), deep);
      // Windows gives no events of ours to a program with more rights, and its rights are never asked for. That it does not even say how many they are means the same.
      if (wrong == "" && (DesktopTarget.Level(handle) is not { } its || DesktopTarget.Level(GetCurrentProcess()) is not { } ours || its > ours)) wrong = "administrator";
      return new(app, Path.GetFileName(path.ToString()), (began - 116444736000000000) / 10, wrong, wrong == "" && Game(path.ToString()));
    }
    finally { CloseHandle(handle); }
  }

  /// The name of a program from its file, and why it is left alone.
  internal static (string App, string Wrong) Judge(string path, bool deep) {
    var program = Path.GetFileNameWithoutExtension(path);
    string product = "", described = "";
    try { var about = FileVersionInfo.GetVersionInfo(path); product = about.ProductName ?? ""; described = about.FileDescription ?? ""; }
    catch (Exception x) when (x is IOException or UnauthorizedAccessException or ArgumentException) { }
    var app = DesktopTarget.Clean(described.Trim() != "" ? described : product.Trim() != "" ? product : program, 100);
    return (app, DesktopTarget.Barred(program, product + "\n" + described) != null ? "barred" : new[] { program, product, described }.Any(Launchers.IsMatch) ? "launcher" : Own.IsMatch(path) || Other(program, product + "\n" + described) ? "ordinary" : deep && Guarded(path) ? "guarded" : "");
  }

  /// Whether the game brings a guard against automation. It lies beside the program or in a folder above it, up to the folder that holds all games.
  internal static bool Guarded(string path) {
    var seen = 0;
    var folder = Path.GetDirectoryName(path);
    for (var up = 0; folder != null && up < 5; up++, folder = Path.GetDirectoryName(folder)) {
      if (up > 0 && (Path.GetDirectoryName(folder) == null || Regex.IsMatch(Path.GetFileName(folder), @"\A(common|steamapps|program files( \(x86\))?|programs|games|epic games|gog games|xboxgames|windows|system32|users|appdata|local|desktop|documents|downloads)\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))) break;
      try {
        foreach (var name in Directory.EnumerateFileSystemEntries(folder)) {
          if (Guards.IsMatch(Path.GetFileName(name))) return true;
          if (++seen > 20_000) return true;   // it could not be looked through, so nobody knows
        }
      }
      catch (Exception x) when (x is UnauthorizedAccessException or IOException) { if (up == 0) return true; }
    }
    return false;
  }

  [DllImport("kernel32.dll", SetLastError = true)] internal static extern IntPtr OpenProcess(uint access, bool inherit, int process);
  [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
  [DllImport("kernel32.dll")] internal static extern bool CloseHandle(IntPtr handle);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool QueryFullProcessImageNameW(IntPtr process, uint flags, StringBuilder path, ref int size);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetProcessTimes(IntPtr process, out long started, out long ended, out long kernel, out long user);
}

/// The line over the game while DENBOX plays. It never takes the keyboard. A game that has the whole screen to itself can hide it; the keys and the mouse of the person work all the same.
sealed class GameBanner : Form {
  public GameBanner(Action stop) {
    FormBorderStyle = FormBorderStyle.None;
    ShowInTaskbar = false;
    StartPosition = FormStartPosition.Manual;
    AutoScaleMode = AutoScaleMode.None;
    BackColor = Color.FromArgb(33, 51, 107);
    var words = new Label { Dock = DockStyle.Fill, ForeColor = Color.White, TextAlign = ContentAlignment.MiddleLeft, Text = "DENBOX is playing. Any key of yours gives you the controls.", AutoEllipsis = true };
    var button = new Button { Dock = DockStyle.Right, Text = "Stop", FlatStyle = FlatStyle.Flat, BackColor = Color.FromArgb(180, 40, 40), ForeColor = Color.White, TabStop = false, AccessibleDescription = "Ctrl+Alt+F10 also stops it." };
    button.Click += (_, _) => stop();
    Controls.Add(words);
    Controls.Add(button);
  }
  protected override bool ShowWithoutActivation => true;
  protected override CreateParams CreateParams { get { var p = base.CreateParams; p.ExStyle |= 0x08000088; return p; } }   // WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST

  /// Over the top edge of the game, or inside it where there is no room above. The pictures show only the window of the game, so this is not in them.
  public void Over(Rectangle game) {
    var room = Screen.FromRectangle(game).WorkingArea;
    var k = Math.Max(1.0, GetDpiForWindow(Handle) / 96.0);
    int wide = Math.Min(room.Width, (int)(440 * k)), high = (int)(36 * k);
    Font = new Font("Segoe UI", (float)(13 * k), GraphicsUnit.Pixel);
    Controls[1].Width = (int)(80 * k);
    Controls[0].Padding = new((int)(12 * k), 0, 0, 0);
    Bounds = new(Math.Max(room.X, Math.Min(room.Right - wide, game.X + (game.Width - wide) / 2)), Math.Max(room.Y, Math.Min(room.Bottom - high, game.Y - high - (int)(4 * k))), wide, high);
    if (!Visible) Show();
  }
  [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);
}

/// The approved window on this PC, and everything that has to do with Windows itself. The tests have a made-up one in its place.
sealed class GameWindow : IGameWorld {
  [StructLayout(LayoutKind.Sequential)] struct Box { public int Left, Top, Right, Bottom; }
  [StructLayout(LayoutKind.Sequential)] struct Typing { public uint Size, Flags; public IntPtr Active, Focus, Capture, Menu, Moving, Caret; public Box At; }   // GUITHREADINFO
  [StructLayout(LayoutKind.Sequential)] struct LastInput { public uint Size, Time; }
  [StructLayout(LayoutKind.Sequential)] struct Throttling { public uint Version, Control, State; }   // PROCESS_POWER_THROTTLING_STATE

  sealed class Bound(IntPtr window, int process, uint thread, IntPtr handle) {
    public IntPtr Window => window;
    public int Process => process;
    public uint Thread => thread;
    public IntPtr Handle => handle;   // while it is held, Windows gives the number of the process to no other
  }

  readonly object gate = new(), settling = new();
  readonly GameSink sink;
  readonly long mark;
  readonly Action<Action> ui;
  readonly Func<bool, bool> hotkey;
  readonly Action<string> log;
  readonly AutoResetEvent bell = new(false);
  GameHands hands = null!;
  GameEyes eyes = null!;
  Action<Said> tell = null!;
  Bound? bound;
  GameEar? ear;
  GameCapture? capture;
  GameBanner? banner;
  Thread? lookout;
  bool front, playing, shut;
  GameNews? news;
  volatile bool closed;
  (long Keys, long Buttons) before, want;
  long wantAt, probed;

  /// For the tests: pictures by PrintWindow, as on a PC without the other way.
  internal bool Print;

  /// `ui`: does something on the thread of the windows, later. `hotkey`: keeps the stop keys for DENBOX, or gives them back.
  public GameWindow(long mark, Action<Action> ui, Func<bool, bool> hotkey, Action<string> log) { this.mark = mark; this.ui = ui; this.hotkey = hotkey; this.log = log; sink = new(mark); }

  public IGameSink Sink => sink;
  public void Attach(GameHands hands, GameEyes eyes, Action<Said> tell) { this.hands = hands; this.eyes = eyes; this.tell = tell; }

  /// Windows asks nobody before a program sees a window or sends a key, so the first three are always so. The ear hears the stop keys itself in every lease.
  public Said Status() => new() { ["access"] = true, ["listen"] = true, ["screen"] = true, ["hotkey"] = true, ["locked"] = Locked() };

  /// Another desktop than the one of the person's programs has the keyboard: the PC is locked, or Windows asks for a password or an administrator.
  static bool Locked() {
    var desktop = OpenInputDesktop(0, false, 1);   // DESKTOP_READOBJECTS
    if (desktop == IntPtr.Zero) return true;
    CloseDesktop(desktop);
    return false;
  }

  /// What can be seen of a window, in points of the screen. That is also what a picture of it shows.
  internal static Rectangle? Frame(IntPtr window) =>
    DwmGetWindowAttribute(window, 9, out Box b, Marshal.SizeOf<Box>()) == 0 || GetWindowRect(window, out b) ? Rectangle.FromLTRB(b.Left, b.Top, b.Right, b.Bottom) : null;   // DWMWA_EXTENDED_FRAME_BOUNDS

  static int[] Sides(Rectangle r) => [r.X, r.Y, r.Width, r.Height];

  public List<Said> Windows() {
    List<Said> all = [];
    Dictionary<int, GameWho.About?> known = [];
    var screens = Screen.AllScreens.Select(s => s.Bounds).ToArray();
    foreach (var window in DesktopTarget.Tops()) {
      if (all.Count == 200) break;
      if (!Ordinary(window)) continue;
      _ = GetWindowThreadProcessId(window, out var process);
      if (Frame(window) is not { } r || !IsIconic(window) && (r.Width < 160 || r.Height < 120)) continue;
      if (!known.TryGetValue((int)process, out var about)) known[(int)process] = about = GameWho.Of((int)process, false);
      if (about == null || about.Started <= 0 || about.Wrong is "barred" or "ordinary") continue;
      all.Add(new() {
        ["window"] = (long)unchecked((uint)(long)window), ["pid"] = (long)process, ["started"] = about.Started, ["app"] = about.App, ["bundle"] = GameMessages.Short(about.File, 200), ["title"] = DesktopTarget.Title(window), ["bounds"] = Sides(r),
        ["full"] = screens.Any(s => Math.Abs(s.X - r.X) + Math.Abs(s.Y - r.Y) + Math.Abs(s.Width - r.Width) + Math.Abs(s.Height - r.Height) < 4), ["minimised"] = IsIconic(window), ["role"] = about.Wrong, ["game"] = about.Game
      });
    }
    return all;
  }

  /// A window of its own that a person can see: no part of another window, no small tool window, and not on another desktop.
  static bool Ordinary(IntPtr window) => IsWindowVisible(window) && GetWindow(window, 4) == IntPtr.Zero && ((long)GetWindowLongPtrW(window, -20) & 0x80) == 0 && !(DwmGetWindowAttribute(window, 14, out int cloaked, 4) == 0 && cloaked != 0);   // GW_OWNER, WS_EX_TOOLWINDOW, DWMWA_CLOAKED

  public (string Why, string Last, Said Said) Bind(long window, int process, long started) {
    static (string, string, Said) No(string why, string last = "") => (why, last, []);
    Leave();
    var it = new IntPtr(unchecked((int)(uint)window));
    var thread = GetWindowThreadProcessId(it, out var owner);
    if (thread == 0 || owner != process || !Ordinary(it)) return No("gone");
    using (var me = Process.GetCurrentProcess()) if (process == me.Id) return No("barred");
    if (GameWho.Of(process, true) is not { } about) return No("barred", "Windows does not say what it is");
    if (about.Started != started) return No("gone");
    if (about.Wrong == "administrator") return No("barred", "runs as administrator");
    if (about.Wrong != "") return No(about.Wrong);
    var handle = GameWho.OpenProcess(0x101000, false, process);   // SYNCHRONIZE, PROCESS_QUERY_LIMITED_INFORMATION
    if (handle == IntPtr.Zero) return No("barred", "Windows does not let it be watched");
    var b = new Bound(it, process, thread, handle);
    // Between the look and the handle the program could have ended and its number been given again.
    if (GameWho.Of(process, false)?.Started != started || !There(b) || Frame(it) is not { } r) { GameWho.CloseHandle(handle); return No("gone"); }
    lock (gate) {
      bound = b; front = false; sink.Window = it;
      news = new(() => bell.Set());
    }
    if (lookout == null) { lookout = new(Look) { IsBackground = true, Name = "game lookout", Priority = ThreadPriority.AboveNormal }; lookout.Start(); }
    else bell.Set();
    return ("", "", new() { ["ok"] = true, ["bounds"] = Sides(r), ["front"] = Ready(null) == "" });
  }

  /// Nothing is approved any more.
  public void Leave() {
    Unwatch();
    lock (gate) { if (bound is { } b) GameWho.CloseHandle(b.Handle); bound = null; front = false; sink.Window = IntPtr.Zero; news?.Dispose(); news = null; }
  }

  static bool There(Bound b) => WaitForSingleObject(b.Handle, 0) == 0x102 && IsWindow(b.Window) && GetWindowThreadProcessId(b.Window, out var owner) != 0 && owner == b.Process;   // WAIT_TIMEOUT: the program still runs

  /// Asked right before each act, and by the lookout without one: "" or gone, locked, front, outside or covered.
  public string Ready(GameAct? act) {
    lock (gate) {
      if (bound is not { } b || !There(b)) return "gone";
      if (Locked()) return "locked";
      var there = GetForegroundWindow() == b.Window && !IsIconic(b.Window);
      if (!there) return "front";
      if (act == null) return "";
      var points = act.Kind == "point";
      var (at, shown) = GameSink.Now();
      if (!points && act.Kind is not ("button" or "wheel") && !(act.Kind == "move" && shown) && !act.Key.StartsWith("mouse_", StringComparison.Ordinal)) return "";
      // The mouse belongs to whatever lies under the pointer, so that has to be the window itself.
      if (Frame(b.Window) is not { } r) return "gone";
      var p = points ? GameSink.Spot(r, act.X, act.Y) : at;
      if (!r.Contains(p)) return "outside";
      return GetAncestor(WindowFromPoint(new() { X = p.X, Y = p.Y }), 2) == b.Window ? "" : "covered";   // GA_ROOT
    }
  }

  // ---- hearing the person

  public bool Listens() {
    GameEar now;
    lock (gate) {
      if (closed) return false;
      if (ear is not { Open: true }) {
        ear?.Dispose();
        ear = new(mark, h => hands.Heard(h), () => bell.Set(), _ => sink.Window is var w && w != IntPtr.Zero && GetForegroundWindow() == w);
        sink.Through = ear.Do;
        before = sink.Sent;
        want = (0, 0);
      }
      now = ear;
    }
    return now.Ready();
  }
  public void Quiet() { lock (gate) { sink.Through = null; ear?.Dispose(); ear = null; } }

  /// What is down on the keyboard and the mouse now. Asked before a lease, when nothing of ours is.
  public HashSet<int> Down() {
    HashSet<int> all = [];
    for (var place = 1; place < GameKeys.Mouse; place++) {
      if (place == GameKeys.Far) continue;
      var code = (uint)(place & 0x7F);
      var key = MapVirtualKeyW((place & GameKeys.Far) != 0 ? 0xE000 | code : code, 3);   // MAPVK_VSC_TO_VK_EX
      // The digits at the right share their place with the arrows and what is above them. Without Num Lock Windows does not tell the two apart here, and then both count as held.
      if (GameKeys.Name(place) is var name && name.StartsWith("pad_", StringComparison.Ordinal) && GetAsyncKeyState(0x60 + (name[4] - '0')) < 0) all.Add(place);   // VK_NUMPAD0
      if (key != 0 && GetAsyncKeyState((int)key) < 0) all.Add(place);
    }
    var swapped = GameSink.GetSystemMetrics(23) != 0;
    if (GetAsyncKeyState(1) < 0) all.Add(swapped ? 257 : 256);
    if (GetAsyncKeyState(2) < 0) all.Add(swapped ? 256 : 257);
    if (GetAsyncKeyState(4) < 0) all.Add(258);
    return all;
  }

  /// Whether the person did something a moment ago, before anybody listened. Windows says when the last key or movement was, ours too, so ours are left out.
  public bool Touched() {
    var last = new LastInput { Size = (uint)Marshal.SizeOf<LastInput>() };
    if (!GetLastInputInfo(ref last)) return true;
    return unchecked(GetTickCount() - last.Time) < 250 && Math.Abs(unchecked((int)(last.Time - sink.Last))) > 40;
  }

  /// A key or button of ours that did not come by at the ear within half a second: it is deaf, or another program swallows the keys. Either way nobody could take over.
  bool Deaf() {
    if (ear is not { Open: true } e) return true;
    if (sink.Only != IntPtr.Zero && GameClock.Now - probed > 200 * GameClock.Ms) { probed = GameClock.Now; sink.Probe(); }   // messages do not come by at the ear, so something else has to
    var (sent, echo) = (sink.Sent, e.Echo);
    var now = GameClock.Now;
    (long Keys, long Buttons) heard = (before.Keys + echo.Keys, before.Buttons + echo.Buttons);
    bool Has((long Keys, long Buttons) n) => heard.Keys >= n.Keys && heard.Buttons >= n.Buttons;
    if (want == (0L, 0L) || Has(want)) { want = Has(sent) ? (0L, 0L) : sent; wantAt = now; return false; }
    return now - wantAt > 500 * GameClock.Ms;
  }

  // ---- while a lease runs

  /// Called whenever one began or ended, by several threads and perhaps late, so it looks for itself.
  public void Playing() {
    lock (settling) {
      var on = hands.Live && !closed;
      if (on != playing) {
        playing = on;
        // Windows lets a program behind a game wait for up to a sixteenth of a second. Not now.
        if (on) _ = timeBeginPeriod(1); else _ = timeEndPeriod(1);
        var plain = new Throttling { Version = 1, Control = on ? 5u : 0, State = 0 };   // PROCESS_POWER_THROTTLING_EXECUTION_SPEED, IGNORE_TIMER_RESOLUTION: neither
        _ = SetProcessInformation(Process.GetCurrentProcess().Handle, 4, ref plain, Marshal.SizeOf<Throttling>());   // ProcessPowerThrottling. An older Windows does not know it, and does not need it
      }
      if (!hands.Minds || closed) Quiet();
      else if (!on) { }   // the person is still noticed, because another lease of the same yes can follow
      else if (!Listens()) ThreadPool.QueueUserWorkItem(_ => hands.End("deaf"));
    }
    bell.Set();
    ui(Show);
  }

  void Show() {
    var on = hands.Live && !closed;
    hotkey(on);
    if (!on) { banner?.Hide(); return; }
    IntPtr window;
    lock (gate) window = bound?.Window ?? IntPtr.Zero;
    if (window == IntPtr.Zero || Frame(window) is not { } r) return;
    banner ??= new(hands.Stop);
    banner.Over(r);
  }

  // ---- pictures

  public string Watch(int fps) {
    IntPtr window;
    lock (gate) window = bound?.Window ?? IntPtr.Zero;
    if (window == IntPtr.Zero) return "unbound";
    var made = new GameCapture(eyes, window, fps, () => tell(new() { ["event"] = "frozen", ["at"] = GameClock.Now }), Print);
    if (!made.Begun()) { log("game: no pictures, " + made.Why); made.Dispose(); return "capture"; }
    log("game: pictures by " + made.Name + (made.Why == "" ? "" : ", " + made.Why));
    lock (gate) capture = made;
    return "";
  }
  public void Unwatch() { GameCapture? was; lock (gate) { was = capture; capture = null; } was?.Dispose(); }
  public (Bitmap Image, long Seq, long Ns)? Whole() { GameCapture? it; lock (gate) it = capture; return it?.Whole(); }

  // ---- the lookout: what changes around the game without anything that says so

  void Look() {
    while (!closed) {
      try { Round(); } catch (Exception e) when (e is ExternalException or InvalidOperationException or ArgumentException) { log("game lookout: " + e.GetType().Name); hands.End("gone"); }
      bool none;
      lock (gate) none = bound == null;
      bell.WaitOne(hands.Minds ? 50 : none ? 60_000 : 400);
    }
  }

  void Round() {
    Bound? b;
    lock (gate) b = bound;
    var on = hands.Minds;
    if (b == null) return;
    eyes.Check();
    var why = Ready(null);
    bool changed;
    lock (gate) {
      if (b != bound) return;
      changed = why == "" != front;
      front = why == "";
    }
    if (why == "gone") {
      hands.End("gone", new() { ["event"] = "gone", ["at"] = GameClock.Now });
      hands.Forget();
      Leave();
      return;
    }
    // Told without a lease too: the yes may have been given already.
    var fresh = why == "locked" && !shut;
    shut = why == "locked";
    if (shut) { if (on || fresh) hands.End("locked", new() { ["event"] = "slept", ["at"] = GameClock.Now }); }
    else if (changed || on && why != "") {
      Said said = new() { ["event"] = "front", ["is"] = why == "", ["at"] = GameClock.Now };
      if (why != "" && on) hands.End("front", said); else tell(said);
    }
    if (!on) return;
    bool deaf;
    lock (gate) deaf = Deaf();
    if (deaf && hands.Minds) { hands.End("deaf"); return; }
    hands.Caret(Field(b));
  }

  /// Whether a text field of the game has the caret, as far as Windows itself knows: nothing is asked of the game. A field that a game draws by itself is not noticed, and docs/GAME_INPUT.md says so.
  static string? Field(Bound b) {
    if (IsHungAppWindow(b.Window)) return "unsure";
    var t = new Typing { Size = (uint)Marshal.SizeOf<Typing>() };
    if (!GetGUIThreadInfo(b.Thread, ref t)) return "unsure";
    if (t.Focus != IntPtr.Zero) {
      var name = new StringBuilder(256);
      _ = GetClassNameW(t.Focus, name, name.Capacity);
      if (Regex.IsMatch(name.ToString(), @"(\A|\.)(Rich)?Edit(\d|D2D|\.|\z)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)) return ((long)GetWindowLongPtrW(t.Focus, -16) & 0x20) != 0 ? "secret" : "caret";   // GWL_STYLE, ES_PASSWORD
    }
    return t.Caret != IntPtr.Zero ? "caret" : null;
  }

  /// `why`: slept or locked. Windows says it to the window of DENBOX. Told whenever a game is chosen, with a lease or without: a yes that came before it is worth nothing after it.
  public void Away(string why) { bool any; lock (gate) any = bound != null; if (any) hands.End(why, new() { ["event"] = "slept", ["at"] = GameClock.Now }); }

  public void Dispose() {
    if (closed) return;
    closed = true;
    Playing();
    Leave();
    bell.Set();
    ui(() => { banner?.Dispose(); banner = null; });
  }

  [DllImport("user32.dll")] static extern bool IsWindow(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsHungAppWindow(IntPtr window);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr window, uint which);
  [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint which);
  [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(GameSink.Dot at);
  [DllImport("user32.dll")] static extern IntPtr GetWindowLongPtrW(IntPtr window, int which);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Box box);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr window, StringBuilder name, int size);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
  [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref Typing it);
  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
  [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
  [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
  [DllImport("user32.dll")] static extern uint MapVirtualKeyW(uint code, uint how);
  [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LastInput last);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr window, int which, out Box value, int size);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr window, int which, out int value, int size);
  [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr handle, uint wait);
  [DllImport("kernel32.dll")] static extern uint GetTickCount();
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetProcessInformation(IntPtr process, int kind, ref Throttling it, int size);
  [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);
  [DllImport("winmm.dll")] static extern uint timeEndPeriod(uint ms);
}
