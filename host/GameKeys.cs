global using Said = System.Collections.Generic.Dictionary<string, object>;   // one answer or event about a game, as it stands in its line

using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace Denbox;

/// The clock of every picture, key and answer about a game: nanoseconds of QueryPerformanceCounter. In Python that is time.perf_counter_ns, and every process of this PC reads the same.
static class GameClock {
  public const long Ms = 1_000_000;
  static readonly long each = Stopwatch.Frequency;
  public static long Now { get { var t = Stopwatch.GetTimestamp(); return t / each * 1_000_000_000 + t % each * 1_000_000_000 / each; } }
}

/// The names of keys and what Windows calls them. A name means a place on the keyboard: "w" is the key above "s" on a US keyboard, whatever it writes. So the place is the scan code, with 128 more
/// for the keys that Windows calls extended, and 256 to 258 are the buttons of the mouse. The Windows key is not here, nor is any other that belongs to Windows itself.
static class GameKeys {
  public const int Places = 259, Mouse = 256, Far = 128;
  public const int Escape = 0x01, Tab = 0x0F, Return = 0x1C, Space = 0x39, F1 = 0x3B, F10 = 0x44, RightShift = 0x36;
  public static readonly int[] Shifts = [0x2A, RightShift], Ctrls = [0x1D, Far | 0x1D], Alts = [0x38, Far | 0x38], Wins = [Far | 0x5B, Far | 0x5C];
  public static readonly Dictionary<string, int> Codes = Table();
  static readonly Dictionary<int, string> names = Codes.ToDictionary(p => p.Value, p => p.Key);

  static Dictionary<string, int> Table() {
    var d = new Dictionary<string, int> {
      ["up"] = Far | 0x48, ["down"] = Far | 0x50, ["left"] = Far | 0x4B, ["right"] = Far | 0x4D, ["space"] = Space, ["return"] = Return, ["escape"] = Escape, ["tab"] = Tab, ["backspace"] = 0x0E,
      ["shift"] = 0x2A, ["right_shift"] = RightShift, ["ctrl"] = 0x1D, ["right_ctrl"] = Far | 0x1D, ["alt"] = 0x38, ["right_alt"] = Far | 0x38, ["comma"] = 0x33, ["period"] = 0x34, ["slash"] = 0x35,
      ["semicolon"] = 0x27, ["quote"] = 0x28, ["minus"] = 0x0C, ["equals"] = 0x0D, ["left_bracket"] = 0x1A, ["right_bracket"] = 0x1B, ["backslash"] = 0x2B, ["grave"] = 0x29,
      ["mouse_left"] = Mouse, ["mouse_right"] = Mouse + 1, ["mouse_middle"] = Mouse + 2
    };
    foreach (var (row, first) in new[] { ("1234567890", 0x02), ("qwertyuiop", 0x10), ("asdfghjkl", 0x1E), ("zxcvbnm", 0x2C) }) for (var i = 0; i < row.Length; i++) d[row[i].ToString()] = first + i;
    for (var n = 1; n <= 10; n++) d["f" + n] = F1 + n - 1;
    foreach (var (first, code) in new[] { (7, 0x47), (4, 0x4B), (1, 0x4F) }) for (var i = 0; i < 3; i++) d["pad_" + (first + i)] = code + i;
    d["pad_0"] = 0x52;
    return d;
  }

  public static string Name(int place) => names.TryGetValue(place, out var n) ? n : "another key";
  public static bool Modifier(int place) => Shifts.Contains(place) || Ctrls.Contains(place) || Alts.Contains(place) || Wins.Contains(place);

  /// What Windows calls the key at this place in a message, for the keyboard that this thread uses. Left and right of Shift, Ctrl and Alt have one name there.
  public static int Meaning(int place, IntPtr layout) =>
    Shifts.Contains(place) ? 0x10 : Ctrls.Contains(place) ? 0x11 : Alts.Contains(place) ? 0x12 : Name(place) is { Length: 5 } n && n.StartsWith("pad_", StringComparison.Ordinal) ? 0x60 + (n[4] - '0')
    : (int)MapVirtualKeyExW((uint)((place & Far) != 0 ? 0xE000 | place & 0x7F : place), 3, layout);   // MAPVK_VSC_TO_VK_EX
  /// The rest of such a message: pressed once, the place, whether it is an extended key, and for a release that it was down.
  public static long About(int place, bool down) => 1L | (long)(place & 0x7F) << 16 | ((place & Far) != 0 ? 1L << 24 : 0) | (Alts.Contains(place) ? 1L << 29 : 0) | (down ? 0 : 3L << 30);
  [DllImport("user32.dll")] static extern uint MapVirtualKeyExW(uint code, uint how, IntPtr layout);

  /// Whether these keys held together are, or could be, an order to Windows or to a program instead of the game: Ctrl, Alt or the Windows key with anything else, a button of the mouse too. Alone,
  /// Ctrl and Alt are keys of the game. With both or with Shift they are also AltGr, part of the stop key, or the way to another language of the keyboard.
  public static bool IsOrder(HashSet<int> down) {
    bool Any(params int[] of) => of.Any(down.Contains);
    var (shift, ctrl, alt) = (Any(Shifts), Any(Ctrls), Any(Alts));
    return Any(Wins) || ctrl && alt || (ctrl || alt) && (shift || down.Any(p => !Modifier(p)));
  }
}

/// Memory that two processes look at. It has no name and no file, so nobody can open it: only who is given a handle can look, and the handle says whether they may write too.
sealed class SharedMemory : IDisposable {
  const uint Read = 4, Write = 2;   // FILE_MAP_READ, FILE_MAP_WRITE
  IntPtr handle;
  public IntPtr At { get; private set; }

  public SharedMemory(int size) {
    handle = CreateFileMappingW(new IntPtr(-1), IntPtr.Zero, 4, 0, (uint)size, null);   // PAGE_READWRITE, in the memory only. New memory is all zero
    if (handle == IntPtr.Zero) throw new Win32Exception();
    Look();
  }
  /// The same memory, seen by the process that was given the handle.
  public SharedMemory(IntPtr given) { handle = given; Look(); }
  void Look() {
    At = MapViewOfFile(handle, Read | Write, 0, 0, UIntPtr.Zero);
    if (At != IntPtr.Zero) return;
    var why = new Win32Exception();
    Dispose();
    throw why;
  }

  /// Puts a handle into another process and returns its number there. Without `write` that process can only read.
  public long Give(IntPtr process, bool write) => Give(handle, process, write ? Read | Write : Read);

  public static long Give(IntPtr handle, IntPtr process, uint rights) =>
    DuplicateHandle(GetCurrentProcess(), handle, process, out var theirs, rights, false, 0) ? theirs.ToInt64() : throw new Win32Exception();

  public void Dispose() {
    if (At != IntPtr.Zero) UnmapViewOfFile(At);
    if (handle != IntPtr.Zero) CloseHandle(handle);
    At = handle = IntPtr.Zero;
  }

  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr CreateFileMappingW(IntPtr file, IntPtr rights, uint protect, uint high, uint low, string? name);
  [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr MapViewOfFile(IntPtr memory, uint rights, uint high, uint low, UIntPtr size);
  [DllImport("kernel32.dll")] static extern bool UnmapViewOfFile(IntPtr at);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
  [DllImport("kernel32.dll")] internal static extern IntPtr GetCurrentProcess();
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool DuplicateHandle(IntPtr from, IntPtr handle, IntPtr to, out IntPtr theirs, uint rights, bool inherit, uint how);
}

/// The page that says which keys are down. The host writes it, and its second process reads it when the host is gone. Every field is written with one step of the processor.
sealed class GamePage : IDisposable {
  const int Magic = 0x44425850, Size = 1024, DeadAt = 4, BeatAt = 8, MarkAt = 16, OnlyAt = 24, DownAt = 64, TheirsAt = 384;
  readonly SharedMemory memory;
  readonly IntPtr at;

  public GamePage(long mark) {
    memory = new(Size); at = memory.At;
    Marshal.WriteInt64(at, MarkAt, mark);
    Marshal.WriteInt32(at, 0, Magic);
  }
  public GamePage(IntPtr given) {
    memory = new(given); at = memory.At;
    if (Marshal.ReadInt32(at, 0) != Magic) throw new InvalidOperationException();
  }

  public long Mark => Marshal.ReadInt64(at, MarkAt);
  public bool Dead { get => Marshal.ReadInt32(at, DeadAt) != 0; set { Marshal.WriteInt32(at, DeadAt, value ? 1 : 0); Thread.MemoryBarrier(); } }
  public long Beat { get => Marshal.ReadInt64(at, BeatAt); set { Marshal.WriteInt64(at, BeatAt, value); Thread.MemoryBarrier(); } }
  /// The window that alone gets the keys as messages, with its thread, or zero when they go into the stream that all programs share. It never changes while a key is down.
  public (IntPtr Window, uint Thread) Only {
    get => (new(Marshal.ReadInt64(at, OnlyAt)), unchecked((uint)Marshal.ReadInt32(at, OnlyAt + 8)));
    set { Marshal.WriteInt64(at, OnlyAt, value.Window.ToInt64()); Marshal.WriteInt32(at, OnlyAt + 8, unchecked((int)value.Thread)); Thread.MemoryBarrier(); }
  }
  public bool IsDown(int place) => Marshal.ReadByte(at, DownAt + place) != 0;
  public void SetDown(int place, bool on) { Marshal.WriteByte(at, DownAt + place, (byte)(on ? 1 : 0)); Thread.MemoryBarrier(); }
  public bool IsTheirs(int place) => Marshal.ReadByte(at, TheirsAt + place) != 0;
  public void SetTheirs(int place, bool on) { Marshal.WriteByte(at, TheirsAt + place, (byte)(on ? 1 : 0)); Thread.MemoryBarrier(); }
  public int[] Down() => [.. Enumerable.Range(0, GameKeys.Places).Where(IsDown)];
  public long Give(IntPtr process) => memory.Give(process, true);
  public void Dispose() => memory.Dispose();
}
