using System.ComponentModel;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Denbox;

/// The two things that “Do the rest” cannot do from the service (docs/DO_THE_REST.md): open the finished index in another program and read the window that shows it, and show a folder.
/// Everything the service starts ends with it, so the window does it. What is opened is looked at first: only a table that DENBOX wrote as an index, under the name of one, is opened,
/// and no program, link or other kind of file. It runs on the thread of the window; only the reading of the other window is on a Worker.
sealed class RestWindow(ITarget target, Action<string, JsonElement> send, Action<string> say, Action<string> log) {
  /// How long the other program may take until its window shows the index, and one reading of it.
  internal int Patience = 25_000, Look = 9_000;
  /// For the tests: called in place of starting a program.
  internal Action<string, string>? Opened;
  const string Head = "Original file,Result,New name,Reason,";   // rest_files.HEAD
  long last;

  static string? Text(JsonElement x, string name) => x.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

  /// Looks at a page before the window gets it. True: it was for this side alone, and the page does not see it.
  public bool FromService(JsonElement page) {
    if (page.TryGetProperty("restShow", out var folder)) { Show(folder.ValueKind == JsonValueKind.String ? folder.GetString() : null); return true; }
    if (!page.TryGetProperty("restOpen", out var open)) return false;
    if (open.ValueKind == JsonValueKind.Object && open.TryGetProperty("step", out var n) && n.ValueKind == JsonValueKind.Number && n.TryGetInt64(out var step) && step > last) { last = step; Open(step, Text(open, "path"), Text(open, "app")); }
    return true;
  }

  /// Whether this file is an index as DENBOX writes it. Its name is one, it is no link, and its first line is that of an index.
  internal static bool Index(string? path) {
    if (path == null || !Regex.IsMatch(path, @"\A([A-Za-z]:|\\\\[^\\/:*?""<>|]+)\\") || path.IndexOfAny(['/', '"', '\r', '\n']) >= 0 || path.IndexOf(':', 2) >= 0) return false;
    if (!Regex.IsMatch(Path.GetFileName(path), @"\AIndex( \(\d{1,3}\))?\.csv\z")) return false;
    try {
      if (!File.Exists(path) || File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint)) return false;
      using var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
      using var reader = new StreamReader(file, new UTF8Encoding(false), true);
      var first = new char[Head.Length];
      return reader.ReadBlock(first, 0, first.Length) == first.Length && new string(first) == Head;
    }
    catch (Exception x) when (x is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException) { return false; }
  }

  /// Whether the title of a window is that of this file. Windows may leave out the ending, and an editor may put a sign before the name.
  internal static bool Titled(string title, string name) {
    title = title.TrimStart('*', '●', ' ');
    var bare = Path.GetFileNameWithoutExtension(name);
    return title.StartsWith(name, StringComparison.OrdinalIgnoreCase) || title.Equals(bare, StringComparison.OrdinalIgnoreCase) || Regex.IsMatch(title, "\\A" + Regex.Escape(bare) + @"\s+[-–—]\s", RegexOptions.IgnoreCase);
  }

  async void Open(long step, string? path, string? app) {
    if (app is not ("notepad" or "usual") || !Index(path)) { Reply(step, "refused"); return; }
    try {
      if (Opened != null) Opened(path!, app);
      else {
        // Notepad comes from the folder of Windows itself, never from a folder that is searched. The path was looked at above and has no quotation mark in it.
        var start = app == "notepad" ? new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "notepad.exe"), "\"" + path + "\"") { UseShellExecute = false } : new ProcessStartInfo(path!) { UseShellExecute = true };
        Process.Start(start)?.Dispose();
      }
    }
    catch (Exception x) when (x is Win32Exception or IOException or InvalidOperationException) { Reply(step, "refused"); return; }
    var (name, end, seen) = (Path.GetFileName(path!), Net48.Now + Patience, false);
    while (Net48.Now < end && step == last) {
      await Task.Delay(500);
      var worker = new Worker();   // its own, for a program that hangs must not hold up a task
      var gate = new Gate();
      var work = worker.Do(() => {
        var found = target.List().FirstOrDefault(c => Titled(c.Title, name));
        return (Choice: found, Read: found == null ? null : target.Read(found, gate));
      });
      worker.Leave();
      if (await Task.WhenAny(work, Task.Delay(Look)) != work) { gate.Leave(); _ = work.ContinueWith(t => t.Exception, TaskScheduler.Default); continue; }
      if (work.IsFaulted) { log("rest: " + work.Exception!.GetBaseException().GetType().Name); continue; }   // only the kind
      var (choice, read) = work.Result;
      if (choice == null) continue;
      seen = true;
      if (read is { State: "read", Text: { } text } && text.Length > name.Length + 60) { Reply(step, "read", choice.App, text); return; }
    }
    if (step == last) Reply(step, seen ? "barred" : "gone");
  }

  void Reply(long step, string state, string? app = null, string? text = null) {
    var made = new Dictionary<string, object?> { ["action"] = "restSeen", ["step"] = step, ["state"] = state };
    if (app != null) made["app"] = app;
    if (text != null) made["text"] = text;
    try { send("restSeen", JsonSerializer.SerializeToElement(made)); } catch (Fault x) { log("rest: " + x.Code); }   // the service waits for a while and then says so itself
  }

  /// With the sign at its end it can only be a folder, so nothing is started by it.
  void Show(string? folder) {
    var done = false;
    try {
      if (folder != null && Path.IsPathRooted(folder) && Directory.Exists(folder)) {
        folder = folder.TrimEnd('\\') + '\\';
        if (Opened != null) Opened(folder, "folder"); else Process.Start(new ProcessStartInfo(folder) { UseShellExecute = true })?.Dispose();
        done = true;
      }
    }
    catch (Exception x) when (x is Win32Exception or IOException or InvalidOperationException or ArgumentException) { }
    if (!done) say("Windows did not open the folder. It may have been moved or deleted.");
  }
}
