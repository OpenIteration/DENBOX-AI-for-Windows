using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

namespace Denbox;

/// One object of Windows, seen through one interface, whose methods are called by their place in it, as service/ocr.py does. .NET Framework has no names for these without a package. The places and
/// identifiers are those of Windows' own headers; Faces has them all, and tests/game.ps1 asks Windows for the same.
sealed class WinThing(IntPtr at) : IDisposable {
  /// name: (identifier, the methods that are called here, by their place). The first three places belong to IUnknown, and three more to every interface of the Windows Runtime.
  internal static readonly Dictionary<string, (string Id, string Methods)> Faces = new() {
    ["Windows.Graphics.Capture.IGraphicsCaptureItemInterop"] = ("3628e81b-3cac-4c60-b7f4-23ce0e0c3356", "CreateForWindow=3"),
    ["Windows.Graphics.Capture.IGraphicsCaptureItem"] = ("79c3f95b-31f7-4ec2-a464-632ef5d30760", "get_Size=7"),
    ["Windows.Graphics.Capture.IDirect3D11CaptureFramePoolStatics2"] = ("589b103f-6bbc-5df5-a991-02e28b3b66d5", "CreateFreeThreaded=6"),
    ["Windows.Graphics.Capture.IDirect3D11CaptureFramePool"] = ("24eb6d22-1975-422e-82e7-780dbd8ddf24", "TryGetNextFrame=7 CreateCaptureSession=10"),
    ["Windows.Graphics.Capture.IDirect3D11CaptureFrame"] = ("fa50c623-38da-4b32-acf3-fa9734ad800e", "get_Surface=6 get_SystemRelativeTime=7 get_ContentSize=8"),
    ["Windows.Graphics.Capture.IGraphicsCaptureSession"] = ("814e42a9-f70f-4ad7-939b-fddcc6eb880d", "StartCapture=6"),
    ["Windows.Graphics.Capture.IGraphicsCaptureSession2"] = ("2c39ae40-7d2e-5044-804e-8b6799d4cf9e", "put_IsCursorCaptureEnabled=7"),
    ["Windows.Graphics.Capture.IGraphicsCaptureSessionStatics"] = ("2224a540-5974-49aa-b232-0882536f4cb5", "IsSupported=6"),
    ["Windows.Graphics.DirectX.Direct3D11.IDirect3DDevice"] = ("a37624ab-8d5f-4650-9d3e-9eae3d9bc670", ""),
    ["Windows.Foundation.IClosable"] = ("30d5a829-7fa4-4026-83bb-d75bae4ea99e", "Close=6"),
    ["Windows.Foundation.IAsyncInfo"] = ("00000036-0000-0000-c000-000000000046", "get_Status=7"),
    ["Windows.Media.Ocr.IOcrEngineStatics"] = ("5bffa85a-3384-3540-9940-699120d428a8", "get_MaxImageDimension=6 TryCreateFromLanguage=9 TryCreateFromUserProfileLanguages=10"),
    ["Windows.Media.Ocr.IOcrEngine"] = ("5a14bc41-5b76-3140-b680-8825562683ac", "RecognizeAsync=6"),
    ["Windows.Media.Ocr.IOcrResult"] = ("9bd235b2-175b-3d6a-92e2-388c206e2f63", "get_Lines=6"),
    ["Windows.Media.Ocr.IOcrLine"] = ("0043a16f-e31f-3a24-899c-d444bd088124", "get_Words=6 get_Text=7"),
    ["Windows.Media.Ocr.IOcrWord"] = ("3c2a477a-5cd9-3525-ba2a-23d1e0a68a1d", "get_BoundingRect=6"),
    ["Windows.Globalization.ILanguageFactory"] = ("9b0252ac-0c27-44f8-b792-9793fb66c63e", "CreateLanguage=6"),
    ["Windows.Security.Cryptography.ICryptographicBufferStatics"] = ("320b7e22-3cb0-4cdf-8663-1d28910065eb", "CreateFromByteArray=9"),
    ["Windows.Graphics.Imaging.ISoftwareBitmapStatics"] = ("df0385db-672f-4a9d-806e-c2442f343e86", "CreateCopyFromBuffer=9"),
    // Of Direct3D and DXGI, from d3d11.h, dxgi.h and windows.graphics.directx.direct3d11.interop.h.
    ["IDXGIDevice"] = ("54ec77fa-1377-44e6-8c32-88fd5f44c84c", ""),
    ["IDirect3DDxgiInterfaceAccess"] = ("a9b3d012-3df2-4ee3-b8d1-8695f457d3c1", "GetInterface=3"),
    ["ID3D11Device"] = ("db6f6ddb-ac77-4e88-8253-819df9bbf140", "CreateTexture2D=5"),
    ["ID3D11Texture2D"] = ("6f15aaf2-d208-4e89-9ab4-489535d34f9c", "GetDesc=10"),
    ["ID3D11DeviceContext"] = ("c0bfa96c-e089-44fb-8eaf-26f8796190da", "Map=14 Unmap=15 CopyResource=47")
  };

  public IntPtr At { get; private set; } = at != IntPtr.Zero ? at : throw new COMException("nothing came", unchecked((int)0x80004003));

  public T Slot<T>(int place) where T : Delegate => (T)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(Marshal.ReadIntPtr(At), place * IntPtr.Size), typeof(T));
  public static void Fine(int result) { if (result < 0) throw new COMException("Windows refused", result); }

  public static Guid Id(string face) => new(Faces[face].Id);

  /// The same object through another interface, or null when it does not have it.
  public WinThing? Seen(string face) { var id = Id(face); return Slot<Asks>(0)(At, ref id, out var it) < 0 ? null : new(it); }
  public WinThing As(string face) => Seen(face) ?? throw new COMException("Windows has no " + face, unchecked((int)0x80004002));
  /// A method that takes nothing and gives another object.
  public WinThing Get(int place) => MayGet(place) ?? throw new COMException("nothing came", unchecked((int)0x80004003));
  public WinThing? MayGet(int place) { Fine(Slot<Gives>(place)(At, out var it)); return it == IntPtr.Zero ? null : new(it); }
  /// A method that takes one object and gives another.
  public WinThing With(int place, IntPtr other) { Fine(Slot<Takes>(place)(At, other, out var it)); return new(it); }
  public string Text(int place) { Fine(Slot<Gives>(place)(At, out var text)); try { return Read(text); } finally { _ = WindowsDeleteString(text); } }

  /// What an operation gives that Windows does on another thread. GetResults is the third method of every operation.
  public WinThing Result() {
    using var info = As("Windows.Foundation.IAsyncInfo");
    var get = info.Slot<GivesInt>(7);
    var end = Net48.Now + 30_000;
    int state;
    while (true) {
      Fine(get(info.At, out state));
      if (state != 0) break;
      if (Net48.Now > end) throw new COMException("Windows did not answer", unchecked((int)0x800705B4));
      Thread.Sleep(2);
    }
    if (state != 1) throw new COMException("Windows could not do it", unchecked((int)0x80004005));
    return Get(8);
  }

  /// Ends what the object does. Giving it back alone is not enough for a capture.
  public void End() { using var close = Seen("Windows.Foundation.IClosable"); if (close != null) _ = close.Slot<Does>(6)(close.At); }

  public void Dispose() {
    if (At == IntPtr.Zero) return;
    Slot<Counts>(2)(At);
    At = IntPtr.Zero;
  }

  /// Every thread that calls the Windows Runtime says so first. That it was said already in another way does not matter.
  public static void Begin() => _ = RoInitialize(1);
  public static WinThing Factory(string name, string face) {
    var text = Hold(name);
    try { var id = Id(face); Fine(RoGetActivationFactory(text, ref id, out var it)); return new(it); }
    finally { _ = WindowsDeleteString(text); }
  }
  public static IntPtr Hold(string text) { Fine(WindowsCreateString(text, text.Length, out var it)); return it; }
  public static void LetGo(IntPtr text) => _ = WindowsDeleteString(text);
  static string Read(IntPtr text) { var at = WindowsGetStringRawBuffer(text, out var n); return at == IntPtr.Zero ? "" : Marshal.PtrToStringUni(at, (int)n); }

  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int Asks(IntPtr me, ref Guid face, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint Counts(IntPtr me);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int Does(IntPtr me);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int Gives(IntPtr me, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int GivesInt(IntPtr me, out int it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int GivesLong(IntPtr me, out long it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int GivesByte(IntPtr me, out byte it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int TakesByte(IntPtr me, byte it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int Takes(IntPtr me, IntPtr other, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int At_(IntPtr me, uint place, out IntPtr it);

  [DllImport("combase.dll")] static extern int RoInitialize(int how);
  [DllImport("combase.dll")] static extern int RoGetActivationFactory(IntPtr name, ref Guid face, out IntPtr factory);
  [DllImport("combase.dll", CharSet = CharSet.Unicode)] static extern int WindowsCreateString(string text, int length, out IntPtr made);
  [DllImport("combase.dll")] static extern int WindowsDeleteString(IntPtr text);
  [DllImport("combase.dll")] static extern IntPtr WindowsGetStringRawBuffer(IntPtr text, out uint length);
}

/// Where pictures of one window come from. Next: whether there was a new one; it goes to `take` with the time at which it stood on the screen, and whether the window has another size than before.
interface IGameSource : IDisposable {
  string Name { get; }
  bool Next(Action<GamePicture, long, bool> take);
  /// Whether the window still looks as in the last picture when Next has no new one.
  bool Stands { get; }
  /// The last picture whole.
  Bitmap? Whole();
}

/// Windows.Graphics.Capture, from Windows 10 1903 on: the window alone, also when something lies over it, without the pointer and without anything else of the screen. Windows 11 may draw a coloured
/// line around the window meanwhile; it is left there, because it is true.
sealed class GameGraphics : IGameSource {
  [StructLayout(LayoutKind.Sequential)] struct Size32 { public int W, H; }
  [StructLayout(LayoutKind.Sequential)] struct Form { public uint Width, Height, Levels, Count, Format, Samples, Quality, Usage, Bind, Cpu, More; }   // D3D11_TEXTURE2D_DESC
  [StructLayout(LayoutKind.Sequential)] struct Mapped { public IntPtr Data; public uint Row, Depth; }   // D3D11_MAPPED_SUBRESOURCE
  const int Bgra = 87, Buffers = 3;   // DXGI_FORMAT_B8G8R8A8_UNORM, which DirectXPixelFormat has with the same number

  readonly List<WinThing> kept = [];
  readonly WinThing device, context, drawer, item;
  WinThing? pool, session, staging;
  bool waiting, sure, grown;   // for the first picture of a session; that nothing was lost; that the window became larger and nobody was told yet
  long came;
  Size32 size, held, shown;   // of the pool, of the staging texture, and of the picture in it

  public string Name => "Windows.Graphics.Capture";
  public bool Stands => !waiting;

  WinThing Keep(WinThing it) { kept.Add(it); return it; }

  public GameGraphics(IntPtr window) {
    WinThing.Begin();
    try {
      using (var statics = WinThing.Factory("Windows.Graphics.Capture.GraphicsCaptureSession", "Windows.Graphics.Capture.IGraphicsCaptureSessionStatics")) {
        WinThing.Fine(statics.Slot<WinThing.GivesByte>(6)(statics.At, out var can));
        if (can == 0) throw new COMException("not supported", unchecked((int)0x80004001));
      }
      // The graphics card, or without one Windows' own drawing.
      if (D3D11CreateDevice(IntPtr.Zero, 1, IntPtr.Zero, 0x20, IntPtr.Zero, 0, 7, out var made, out _, out var with) < 0) WinThing.Fine(D3D11CreateDevice(IntPtr.Zero, 5, IntPtr.Zero, 0x20, IntPtr.Zero, 0, 7, out made, out _, out with));
      device = Keep(new(made));
      context = Keep(new(with));
      using (var dxgi = device.As("IDXGIDevice")) {
        WinThing.Fine(CreateDirect3D11DeviceFromDXGIDevice(dxgi.At, out var plain));
        using var it = new WinThing(plain);
        drawer = Keep(it.As("Windows.Graphics.DirectX.Direct3D11.IDirect3DDevice"));
      }
      using (var interop = WinThing.Factory("Windows.Graphics.Capture.GraphicsCaptureItem", "Windows.Graphics.Capture.IGraphicsCaptureItemInterop")) {
        var id = WinThing.Id("Windows.Graphics.Capture.IGraphicsCaptureItem");
        WinThing.Fine(interop.Slot<ForWindow>(3)(interop.At, window, ref id, out var it));
        item = Keep(new(it));
      }
      WinThing.Fine(item.Slot<GivesSize>(7)(item.At, out size));
      if (size.W < 1 || size.H < 1) throw new COMException("an empty window", unchecked((int)0x80004005));
      Begin(size);
    }
    catch { Dispose(); throw; }
  }

  /// A new session. Windows gives its first picture at once, also of a window that draws nothing.
  void Begin(Size32 of) {
    End();
    (size, waiting, came) = (of, true, GameClock.Now);
    using (var pools = WinThing.Factory("Windows.Graphics.Capture.Direct3D11CaptureFramePool", "Windows.Graphics.Capture.IDirect3D11CaptureFramePoolStatics2")) {
      WinThing.Fine(pools.Slot<CreatePool>(6)(pools.At, drawer.At, Bgra, Buffers, size, out var it));
      pool = new(it);
    }
    session = pool.With(10, item.At);
    using (var more = session.Seen("Windows.Graphics.Capture.IGraphicsCaptureSession2")) if (more != null) _ = more.Slot<WinThing.TakesByte>(7)(more.At, 0);   // the pointer is not in the pictures
    WinThing.Fine(session.Slot<WinThing.Does>(6)(session.At));
  }
  void End() {
    try { session?.End(); pool?.End(); } catch (COMException) { }
    session?.Dispose(); pool?.Dispose();
    session = pool = null;
  }

  public bool Next(Action<GamePicture, long, bool> take) {
    // Only the newest counts. Each has to be given back, or no other comes.
    WinThing? frame = null;
    while (pool!.MayGet(7) is { } next) { frame?.End(); frame?.Dispose(); frame = next; }
    if (frame == null) {
      // A picture for which no buffer was free is lost, and when the window then draws nothing more, the last one here is older than what is on the screen. So after a quarter of a second without
      // any, it is asked for once more.
      if (!waiting && !sure && GameClock.Now - came > 250 * GameClock.Ms) { sure = true; Begin(size); }
      return false;
    }
    if (!waiting) sure = false;
    (waiting, came) = (false, GameClock.Now);
    Size32? now = null;
    try {
      WinThing.Fine(frame.Slot<WinThing.GivesLong>(7)(frame.At, out var time));   // a TimeSpan: tenths of a microsecond on the clock of GameClock
      WinThing.Fine(frame.Slot<GivesSize>(8)(frame.At, out var content));
      using var surface = frame.Get(6);
      using var access = surface.As("IDirect3DDxgiInterfaceAccess");
      var id = WinThing.Id("ID3D11Texture2D");
      WinThing.Fine(access.Slot<GivesFace>(3)(access.At, ref id, out var it));
      using var texture = new WinThing(it);
      texture.Slot<Describe>(10)(texture.At, out var form);
      if (staging == null || held.W != form.Width || held.H != form.Height) {
        staging?.Dispose(); staging = null;
        held = new() { W = (int)form.Width, H = (int)form.Height };
        var plain = new Form { Width = form.Width, Height = form.Height, Levels = 1, Count = 1, Format = form.Format, Samples = 1, Usage = 3, Cpu = 0x20000 };   // D3D11_USAGE_STAGING, D3D11_CPU_ACCESS_READ
        WinThing.Fine(device.Slot<CreateTexture>(5)(device.At, ref plain, IntPtr.Zero, out var made));
        staging = new(made);
      }
      context.Slot<CopyAll>(47)(context.At, staging.At, texture.At);
      shown = new() { W = Math.Min(content.W, held.W), H = Math.Min(content.H, held.H) };   // right after the window became smaller, the picture stands in a part of the texture
      var other = content.W != size.W || content.H != size.H;
      var whole = content.W <= held.W && content.H <= held.H;   // right after it became larger, a part of the window is missing. The next picture has it all
      if (whole && shown.W > 0 && shown.H > 0) { var told = other || grown; grown = false; Read(p => take(p, time * 100, told)); }
      if (!whole) grown = true;
      if (other && content.W > 0 && content.H > 0) now = content;
      return whole;
    }
    finally {
      frame.End(); frame.Dispose();
      if (now is { } of) Begin(of);
    }
  }

  void Read(Action<GamePicture> with) {
    WinThing.Fine(context.Slot<Map>(14)(context.At, staging!.At, 0, 1, 0, out var m));   // D3D11_MAP_READ
    try { with(new(m.Data, shown.W, shown.H, (int)m.Row)); }
    finally { context.Slot<Unmap>(15)(context.At, staging.At, 0); }
  }

  public Bitmap? Whole() {
    if (staging == null || shown.W < 1 || shown.H < 1) return null;
    Bitmap? made = null;
    Read(p => made = p.Copy());
    return made;
  }

  public void Dispose() {
    End();
    staging?.Dispose(); staging = null;
    for (var i = kept.Count - 1; i >= 0; i--) kept[i].Dispose();
    kept.Clear();
  }

  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int ForWindow(IntPtr me, IntPtr window, ref Guid face, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int GivesSize(IntPtr me, out Size32 it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int CreatePool(IntPtr me, IntPtr device, int format, int buffers, Size32 size, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int GivesFace(IntPtr me, ref Guid face, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void Describe(IntPtr me, out Form form);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int CreateTexture(IntPtr me, ref Form form, IntPtr first, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void CopyAll(IntPtr me, IntPtr to, IntPtr from);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int Map(IntPtr me, IntPtr what, uint part, int how, uint more, out Mapped it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void Unmap(IntPtr me, IntPtr what, uint part);
  [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(IntPtr card, int kind, IntPtr own, uint flags, IntPtr levels, uint count, uint version, out IntPtr device, out int level, out IntPtr context);
  [DllImport("d3d11.dll")] static extern int CreateDirect3D11DeviceFromDXGIDevice(IntPtr device, out IntPtr made);
}

/// The other way, where the first one is missing or fails: the window is asked to draw itself into a picture. A game that draws straight to the screen gives black here, and then black is what is told.
sealed class GamePrint(IntPtr window) : IGameSource {
  Bitmap? last;
  Size was;
  (Size Whole, Rectangle Seen) odd;
  long since;

  public string Name => "PrintWindow";
  public bool Stands => false;   // each time the window is asked, so no picture means that nobody knows

  public bool Next(Action<GamePicture, long, bool> take) {
    if (IsHungAppWindow(window) || Measure() is not { } now) return false;   // a window that does not answer would hold this up
    var (whole, seen) = now;
    int w = whole.Width, h = whole.Height;
    if (w < 1 || h < 1 || w > 16384 || h > 16384 || seen.Width < 1 || seen.Height < 1) return false;
    if (!Fits(whole, seen)) {
      if (odd != now) (odd, since) = (now, GameClock.Now);
      if (GameClock.Now - since < 500 * GameClock.Ms) return false;   // a window that really is so stays so
    }
    var asked = GameClock.Now;   // it was drawn after this moment, so the picture is never told newer than it is
    using var all = new Bitmap(w, h, PixelFormat.Format32bppRgb);
    using (var g = Graphics.FromImage(all)) {
      var to = g.GetHdc();
      try { if (!PrintWindow(window, to, 2)) return false; }   // PW_RENDERFULLCONTENT
      finally { g.ReleaseHdc(to); }
    }
    if (Measure() != now) return false;   // it got another size meanwhile; the next picture is right again
    seen.Intersect(new(0, 0, w, h));
    if (seen.Width < 1 || seen.Height < 1) return false;
    var cut = all.Clone(seen, PixelFormat.Format32bppRgb);
    last?.Dispose();
    last = cut;
    var data = cut.LockBits(new(0, 0, seen.Width, seen.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
    try { take(new(data.Scan0, seen.Width, seen.Height, data.Stride), asked, was != Size.Empty && was != seen.Size); }
    finally { cut.UnlockBits(data); }
    was = seen.Size;
    return true;
  }

  /// The size of the window with the see-through edge that Windows keeps around it, and what can be seen of it, which is the picture of the other way too.
  (Size, Rectangle)? Measure() {
    if (!GetWindowRect(window, out var r)) return null;
    var whole = new Size(r.Right - r.Left, r.Bottom - r.Top);
    return (whole, GameWindow.Frame(window) is { } f ? new Rectangle(f.X - r.Left, f.Y - r.Top, f.Width, f.Height) : new Rectangle(Point.Empty, whole));
  }

  /// Whether the two belong together. Windows changes them one after the other, so in a window that has just got another size one of them can be the old one: then what can be seen reaches over the edge,
  /// or the edge is wider than any is.
  internal static bool Fits(Size whole, Rectangle seen) => seen.X >= -2 && seen.Y >= -2 && seen.Right <= whole.Width + 2 && seen.Bottom <= whole.Height + 2 && whole.Width - seen.Width <= 64 && whole.Height - seen.Height <= 64;

  public Bitmap? Whole() => last == null ? null : new Bitmap(last);
  public void Dispose() { last?.Dispose(); last = null; }

  [StructLayout(LayoutKind.Sequential)] struct Box { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Box box);
  [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr window, IntPtr to, uint how);
  [DllImport("user32.dll")] static extern bool IsHungAppWindow(IntPtr window);
}

/// Takes pictures on a thread of its own, at most so many in a second, and hands them to the eyes.
sealed class GameCapture : IDisposable {
  readonly object gate = new();   // the source is used by one thread at a time
  readonly GameEyes eyes;
  readonly IntPtr window;
  readonly int fps;
  readonly Action lost;
  readonly Thread thread;
  readonly ManualResetEventSlim begun = new(false);
  IGameSource? source;
  volatile bool off;
  long seq, ns;
  string why = "";

  public string Name { get { lock (gate) return source?.Name ?? ""; } }
  /// Why the first way was not used, or nothing. For the log.
  public string Why => why;

  public GameCapture(GameEyes eyes, IntPtr window, int fps, Action lost, bool print = false) {
    this.eyes = eyes; this.window = window; this.fps = fps; this.lost = lost;
    if (print) why = "asked for";
    thread = new Thread(Run) { IsBackground = true, Name = "game pictures", Priority = ThreadPriority.AboveNormal };
    thread.Start();
  }

  /// Whether it can take pictures at all. The first one comes a moment later.
  public bool Begun() { begun.Wait(8000); lock (gate) return source != null; }

  void Run() {
    try {
      lock (gate) source = Open();
      begun.Set();
      long each = 1000 * GameClock.Ms / Math.Max(1, fps), last = 0;
      while (!off) {
        var now = GameClock.Now;
        if (now - last >= each) {
          var came = false;
          lock (gate) if (!off) came = source.Next(Take);
          if (came) last = now;
          // Windows gives a picture only when the window has drawn. Without a new one it still looks as before, up to a moment ago; but not when it is minimised or does not answer any more.
          else if (source.Stands && !IsIconic(window) && !IsHungAppWindow(window)) {
            var at = now - Math.Max(each, 100 * GameClock.Ms);   // a picture comes some 40 ms after it stood on the screen, so what changed since then is not known yet
            lock (gate) if (!off && eyes.Still(at) is > 0 and var n) { (seq, ns) = (n, at); last = now; }
          }
        }
        Thread.Sleep(4);
      }
    }
    catch (Exception e) when (e is ExternalException or ArgumentException or InvalidOperationException) { if (!off) { why = e.GetType().Name + " " + e.HResult.ToString("x8"); lost(); } }
    finally { begun.Set(); lock (gate) { source?.Dispose(); source = null; } }
  }

  IGameSource Open() {
    if (why == "")
      try { return new GameGraphics(window); }
      catch (Exception e) when (e is COMException or DllNotFoundException or EntryPointNotFoundException) { why = e.GetType().Name + " " + e.HResult.ToString("x8"); }
    return new GamePrint(window);
  }

  /// The newest picture shows how the window looks since then. One that came late, after it was said that nothing had changed, therefore counts from that moment on.
  void Take(GamePicture p, long at, bool resized) {
    at = Math.Max(Math.Min(at, GameClock.Now), ns + 1);
    if (eyes.Take(p, at, resized) is > 0 and var n) (seq, ns) = (n, at);
  }

  /// The last picture whole, with its number and time. The caller lets go of it.
  public (Bitmap Image, long Seq, long Ns)? Whole() {
    lock (gate) return seq > 0 && source?.Whole() is { } image ? (image, seq, ns) : null;
  }

  public void Dispose() { off = true; if (Thread.CurrentThread != thread) thread.Join(3000); }

  [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
  [DllImport("user32.dll")] static extern bool IsHungAppWindow(IntPtr window);
}

/// Windows' own text recognition on a picture of the game, on this PC. The points go in as they are, and no file is read. (service/ocr.py does the same for files, in a closed place.)
static class GameReader {
  [StructLayout(LayoutKind.Sequential)] struct Box { public float X, Y, W, H; }
  const string East = "\u2e80-\u303f\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef";   // signs of Chinese and Japanese, between which no space is written

  /// Lines with their places in 0 to 1 of the whole picture, from the top left. Null: this Windows has no text recognition for the languages of the person, or refused. Windows does not say how sure it
  /// is of a line, so `sure` is always 0.5 here, which means that nobody knows.
  public static List<Said>? Read(Bitmap image, double[][] regions, string[] langs) {
    WinThing.Begin();
    try {
      using var statics = WinThing.Factory("Windows.Media.Ocr.OcrEngine", "Windows.Media.Ocr.IOcrEngineStatics");
      WinThing.Fine(statics.Slot<WinThing.GivesInt>(6)(statics.At, out var most));
      using var engine = Engine(statics, langs);
      if (engine == null) return null;
      List<Said> lines = [];
      foreach (var r in regions) {
        if (GameEyes.Part(image.Size, r[0], r[1], Math.Min(r[2], 1 - r[0]), Math.Min(r[3], 1 - r[1])) is not { } part) continue;
        var (w, h) = GameEyes.Fit(part.Width, part.Height, most, most);
        using var bits = Bits(image, part, w, h);
        using var run = engine.With(6, bits.At);
        using var result = run.Result();
        using var found = result.Get(6);
        foreach (var line in Each(found)) using (line) {
          if (lines.Count == 200) return lines;
          if (Line(line, part, image.Size, w, h) is { } said) lines.Add(said);
        }
      }
      return lines;
    }
    catch (Exception e) when (e is COMException or DllNotFoundException or EntryPointNotFoundException) { return null; }
  }

  static WinThing? Engine(WinThing statics, string[] langs) {
    if (langs.Length > 0) {
      using var languages = WinThing.Factory("Windows.Globalization.Language", "Windows.Globalization.ILanguageFactory");
      foreach (var name in langs) {
        var text = WinThing.Hold(name);
        try {
          if (languages.Slot<WinThing.Takes>(6)(languages.At, text, out var it) < 0) continue;   // no language of that name
          using var language = new WinThing(it);
          if (statics.Slot<WinThing.Takes>(9)(statics.At, language.At, out var made) >= 0 && made != IntPtr.Zero) return new(made);
        }
        finally { WinThing.LetGo(text); }
      }
    }
    return statics.MayGet(10);
  }

  static WinThing Bits(Bitmap image, Rectangle part, int w, int h) {
    using var small = GameEyes.Scaled(image, part, w, h);
    var raw = new byte[w * h * 4];
    var data = small.LockBits(new(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
    try { for (var y = 0; y < h; y++) Marshal.Copy(data.Scan0 + y * data.Stride, raw, y * w * 4, w * 4); }
    finally { small.UnlockBits(data); }
    for (var i = 3; i < raw.Length; i += 4) raw[i] = 255;
    using var buffers = WinThing.Factory("Windows.Security.Cryptography.CryptographicBuffer", "Windows.Security.Cryptography.ICryptographicBufferStatics");
    WinThing.Fine(buffers.Slot<FromBytes>(9)(buffers.At, (uint)raw.Length, raw, out var it));
    using var buffer = new WinThing(it);
    using var bitmaps = WinThing.Factory("Windows.Graphics.Imaging.SoftwareBitmap", "Windows.Graphics.Imaging.ISoftwareBitmapStatics");
    WinThing.Fine(bitmaps.Slot<FromBuffer>(9)(bitmaps.At, buffer.At, 87, w, h, out var made));   // BitmapPixelFormat.Bgra8
    return new(made);
  }

  /// The parts of a list of the Windows Runtime (IVectorView: GetAt, get_Size).
  static IEnumerable<WinThing> Each(WinThing list) {
    WinThing.Fine(list.Slot<WinThing.GivesInt>(7)(list.At, out var n));
    for (uint i = 0; i < n; i++) {
      WinThing.Fine(list.Slot<WinThing.At_>(6)(list.At, i, out var it));
      yield return new(it);
    }
  }

  static Said? Line(WinThing line, Rectangle part, Size whole, int w, int h) {
    var text = Regex.Replace(line.Text(7), $"(?<=[{East}]) +(?=[{East}])", "").Trim();
    if (text == "") return null;
    float left = float.MaxValue, top = float.MaxValue, right = 0, foot = 0;
    using var words = line.Get(6);
    foreach (var word in Each(words)) using (word) {
      WinThing.Fine(word.Slot<GivesBox>(6)(word.At, out var b));
      (left, top, right, foot) = (Math.Min(left, b.X), Math.Min(top, b.Y), Math.Max(right, b.X + b.W), Math.Max(foot, b.Y + b.H));
    }
    if (right <= left || foot <= top) return null;
    double X(double x) => Math.Max(0, Math.Min(1, (part.X + x * part.Width / w) / whole.Width));
    double Y(double y) => Math.Max(0, Math.Min(1, (part.Y + y * part.Height / h) / whole.Height));
    return new() { ["text"] = GameMessages.Short(text, 300), ["x"] = X(left), ["y"] = Y(top), ["w"] = X(right) - X(left), ["h"] = Y(foot) - Y(top), ["sure"] = 0.5 };
  }

  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int GivesBox(IntPtr me, out Box it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int FromBytes(IntPtr me, uint size, [In, MarshalAs(UnmanagedType.LPArray)] byte[] raw, out IntPtr it);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int FromBuffer(IntPtr me, IntPtr buffer, int format, int w, int h, out IntPtr it);
}
