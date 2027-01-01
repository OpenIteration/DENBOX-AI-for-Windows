using System.Collections.Concurrent;
using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace Denbox;

/// Runs the Python service and exchanges one-line messages with it through its input and output. No port, no pipe name: nobody
/// else can connect to that. (Once a browser is allowed, the service has a pipe of its own for the one shared tab, service/tabwin.py.) The events come from background threads.
sealed class Service(Paths paths, Contract contract, Log log) : IDisposable {
  const int Waiting = 256;   // requests without an answer yet; the page never needs this many, so more means that something is stuck
  static readonly string[] Kept = ["SystemRoot", "SystemDrive", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "NUMBER_OF_PROCESSORS", "DENBOX_NO_NET"];
  readonly Job job = new();
  readonly Process process = new();
  readonly BlockingCollection<byte[]> queue = new();
  readonly ConcurrentDictionary<long, string> open = new();
  Thread? writer, reader;
  long last;
  volatile bool stopping;
  long heard;

  public event Action<JsonElement[]>? Pages;
  public event Action<string>? Ended;
  public int Id => process.Id;

  public void Start() {
    Directory.CreateDirectory(paths.Data);
    var start = process.StartInfo = Net48.Start(paths.Python, "-I", "-B", "-X", "utf8", paths.ServiceScript, paths.Store);
    start.WorkingDirectory = paths.Data; start.CreateNoWindow = true; start.StandardErrorEncoding = Encoding.UTF8;
    start.RedirectStandardInput = start.RedirectStandardOutput = start.RedirectStandardError = true;
    // Only what Python needs, so passwords that other programs keep in the environment do not travel along.
    var before = Kept.Select(k => (k, Environment.GetEnvironmentVariable(k))).ToArray();
    start.Environment.Clear();
    foreach (var (k, v) in before) if (v != null) start.Environment[k] = v;
    process.ErrorDataReceived += (_, e) => { if (e.Data != null) log.Write("service: " + (e.Data.Length > 300 ? e.Data[..300] : e.Data)); };
    Net48.NoMark();
    process.Start();
    // The service starts nothing by itself before its first request, and that is sent after this line.
    try { job.Add(process); } catch { process.Kill(); throw; }
    process.BeginErrorReadLine();
    writer = new Thread(Write) { IsBackground = true, Name = "to service" }; writer.Start();
    reader = new Thread(Read) { IsBackground = true, Name = "from service" }; reader.Start();
  }

  /// Hands a checked page message to the service. Never waits. Call it from one thread only.
  public void Send(string action, JsonElement body) {
    if (stopping || open.Count >= Waiting) throw new Fault("busy");
    var line = contract.Request(last + 1, body);
    if (contract.Latest(action)) foreach (var (old, what) in open) if (what == action && open.TryUpdate(old, "", what)) queue.Add(contract.Cancel(old));   // once each
    open[++last] = action;
    queue.Add(line);
  }

  /// The actions that have no answer yet, and when the last line came. For Watch.
  internal string[] Open => [.. open.Values];
  internal long Heard => Interlocked.Read(ref heard);

  /// Ends a service that hangs, as a crash would. Then Ended comes.
  internal void End() {
    log.Write("service does not answer and is ended");
    try { process.Kill(); } catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { }   // it has just ended by itself
  }

  /// For the tests: the calls that have no answer yet.
  internal IEnumerable<string> Unanswered => open.Values;

  /// Just before the PC sleeps: the model goes out of the memory. Windows waits two seconds for a program, so this waits a little less.
  public void Sleep() {
    var (action, _, body) = contract.Page("{\"action\":\"sleep\"}");
    Send(action, body);
    log.Write(SpinWait.SpinUntil(() => stopping || !open.Values.Contains(action), 1500) ? "ready for sleep" : "not ready for sleep in time");
  }

  void Write() {
    try {
      using var input = process.StandardInput.BaseStream;   // closing it tells the service to save and end
      foreach (var line in queue.GetConsumingEnumerable()) { input.Write(line, 0, line.Length); input.Flush(); }
    }
    catch (IOException) { }   // the service is gone; the reader notices and says so
  }

  void Read() {
    var why = "ended";
    try {
      var lines = new Lines(process.StandardOutput.BaseStream, contract.AnswerBytes);
      while (lines.Next() is { } raw) {
        Interlocked.Exchange(ref heard, Net48.Now);
        var (type, id, pages, code) = contract.Answer(raw);
        if (type == "ready") { log.Write("service ready"); continue; }
        if (type == "step") { if (!stopping) Pages?.Invoke(pages); continue; }
        if (id == 0) { why = code!; break; }
        if (!open.TryRemove(id, out var action)) throw new Fault("id");
        if (code == "cancelled") continue;
        if (code != null) {
          log.Write($"service refused {action}: {code}");
          pages = [JsonSerializer.SerializeToElement(new { notice = code == "too_large" ? "That is too large to show at once." : "That did not work." })];
        }
        if (pages.Length > 0 && !stopping) Pages?.Invoke(pages);
      }
    }
    catch (Fault e) { why = "sent " + e.Code; }
    catch (IOException) { }
    catch (ObjectDisposedException) { }
    if (stopping) return;
    log.Write("service " + why);
    Ended?.Invoke(why);
  }

  /// Ends the service: first in order, so it can save, and after five seconds by force.
  public void Dispose() {
    if (stopping) return;
    stopping = true;
    queue.CompleteAdding();
    if (writer != null) {
      var inOrder = process.WaitForExit(5000);
      log.Write(inOrder ? $"service ended, code {process.ExitCode}" : "service did not end in time and was stopped");
    }
    job.Dispose();   // also ends anything the service may have left behind
  }
}

/// Reads lines of limited length, so a broken service cannot fill the memory.
sealed class Lines(Stream source, int limit) {
  readonly byte[] block = new byte[65536];
  int at, end;

  /// The next line without its end, or null when there is no more. Half a line at the end is dropped: its writer stopped in the middle.
  public byte[]? Next() {
    var line = new MemoryStream();
    while (true) {
      if (at == end) { at = 0; end = source.Read(block, 0, block.Length); if (end == 0) return null; }
      var stop = Array.IndexOf(block, (byte)'\n', at, end - at);
      line.Write(block, at, (stop < 0 ? end : stop) - at);
      if (line.Length > limit) throw new Fault("too_large");
      if (stop < 0) { at = end; continue; }
      at = stop + 1;
      return line.ToArray();
    }
  }
}
