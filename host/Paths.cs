using System.Diagnostics;

namespace Denbox;

/// Where the app's own files and the person's data are.
sealed class Paths(string app, string root) {
  public string Root => root;
  public string Web => Path.Combine(app, "web");              // the page, and nothing else
  public string Store => Path.Combine(app, "upstream", "store.py");
  public string Python => Path.Combine(app, "runtime", "python.exe");
  public string ServiceScript => Path.Combine(app, "service", "denbox_service.py");
  public string Data => Path.Combine(root, "data");           // chats; the service works here
  public string WebView => Path.Combine(root, "webview");     // WebView2's own files
  public string LogFile => Path.Combine(root, "host.log");

  /// The data is in the person's own local folder. DENBOX_DATA chooses another one, for tests and portable copies.
  public static Paths Default() {
    var other = Environment.GetEnvironmentVariable("DENBOX_DATA");
    return new(AppContext.BaseDirectory, Net48.Full(other) ? other! :
      Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "DENBOX AI"));
  }
}

/// A short local log of what the host did. It never holds chat text, and it is never sent anywhere.
sealed class Log {
  readonly string file;
  readonly object gate = new();
  readonly DateTime start = Process.GetCurrentProcess().StartTime.ToUniversalTime();

  public Log(string file) {
    this.file = file;
    Directory.CreateDirectory(Path.GetDirectoryName(file)!);
    if (File.Exists(file) && new FileInfo(file).Length > 1_000_000) File.Delete(file);
  }

  public void Write(string text) {
    lock (gate) try { File.AppendAllText(file, $"{DateTime.UtcNow:yyyy-MM-ddTHH:mm:ssZ} {(DateTime.UtcNow - start).TotalMilliseconds,6:0} ms  {text}\n"); }
      catch (IOException) { }   // a full disk must not close the app
  }
}
