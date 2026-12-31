using System.Runtime.CompilerServices;

namespace Denbox;

static class Program {
  [STAThread]
  static int Main(string[] asked) {
    Reports.Off();   // before anything is started
    if (asked is ["--game-release"]) try { return Release(); } catch (Exception) { return 4; }   // lets go of the keys of a game if the app dies, see host/GameHands.cs. No message: nobody started it by hand
    Application.EnableVisualStyles();   // first, see app.config
    Application.SetCompatibleTextRenderingDefault(false);
    if (asked is ["--pages"]) try { return Pages(); } catch (Exception) { return 4; }   // the browser of the chat, see host/PagesWindow.cs. No message: whoever started it hears that it ended
    try {
      var paths = Paths.Default();
      if (asked is ["--close"]) return OneCopy.Close(paths.Root, AppContext.BaseDirectory) ? 0 : 1;   // see installer/DENBOX.iss
      return Unfit(paths, AppContext.BaseDirectory) is { } why ? Say(why) : Run(paths);
    }
    catch (Exception e) when (e is FileNotFoundException or FileLoadException) { return Say(Missing); }   // a DLL of the app; to .NET these are also an IOException
    catch (Exception e) when (e is IOException or UnauthorizedAccessException) {
      return Say("DENBOX AI could not open its data folder. Check that the disk has free space and that you may write to it.");
    }
  }

  const string Missing = "Some files of DENBOX AI are missing here.\n\nIf you opened it inside the ZIP: right-click the ZIP, choose “Extract All”, then open DENBOX AI in the new folder. " +
    "Otherwise run the installer of DENBOX AI again.\n\nYour chats are kept.";

  /// The names in the list of the packed app (tools/package.py) that the start needs. Names only, which is fast. Without the engine or a text the chats still open. An app that was just built has no list.
  static readonly string[] Kinds = [".exe", ".dll", ".pyd", ".py", ".json", ".html", ".config"];
  static IEnumerable<string> Listed(string app) {
    var list = Path.Combine(app, "SHA256SUMS.txt");
    if (!File.Exists(list)) return [];
    return File.ReadAllLines(list).Where(line => line.Length > 66).Select(line => line.Substring(66))   // the hash and two spaces
      .Where(name => !name.StartsWith("engine/", StringComparison.Ordinal) && Kinds.Any(kind => name.EndsWith(kind, StringComparison.Ordinal)));
  }

  /// Why the app cannot work from the folder it is in, or null. Windows opens a program inside a ZIP without the files beside it.
  internal static string? Unfit(Paths paths, string app) {
    if (!new[] { paths.Python, paths.ServiceScript, Path.Combine(paths.Web, "index.html"), Path.Combine(app, "Microsoft.Web.WebView2.Core.dll"), Path.Combine(app, "Microsoft.Web.WebView2.WinForms.dll") }.All(File.Exists)
      || !Listed(app).All(name => File.Exists(app + "/" + name)))
      return Missing;
    // Models run and files are read in a protected place, and that needs a disk with rights. A folder on another computer is not asked: Windows may take long to answer.
    var disk = Path.GetPathRoot(app)!;
    if (!disk.StartsWith("\\\\") && new DriveInfo(disk).DriveType != DriveType.Network && !OneCopy.Keeps(app))
      return "DENBOX AI cannot run an AI model or read your files from this disk. That is usual for USB sticks and memory cards.\n\n" +
        "Copy the whole folder to the PC's own disk, for example to Documents, and open DENBOX AI there.\n\nYour chats are kept.";
    return null;
  }

  /// A method of its own, because .NET looks for the files of WebView2 before the first line of a method that uses them.
  [MethodImpl(MethodImplOptions.NoInlining)]
  static int Run(Paths paths) {
    using var one = new OneCopy(paths.Root);
    switch (one.Take()) {
      case Start.Shown: return 0;
      case Start.Silent: return Say("DENBOX AI is already open but does not answer. It may still be closing, or be open in another session of this PC. Wait a moment and try again.");
    }
    var log = new Log(paths.LogFile);
    if (OneCopy.Open) log.Write("the data folder is open to others");
    if (!VisualC.Ready(log, Path.GetDirectoryName(paths.Python)!, Environment.SystemDirectory) || !WebView.Ready(log)) return 1;
    using var window = new MainWindow(paths, log);
    window.Shown += (_, _) => one.Listen(window, log);
    Application.Run(window);
    log.Write("end");
    return window.Failed ? 1 : 0;
  }

  /// Null: only the test program may open pages of this PC.
  [MethodImpl(MethodImplOptions.NoInlining)]
  static int Pages() => PagesWindow.Run(null);

  [MethodImpl(MethodImplOptions.NoInlining)]
  static int Release() => GameRelease.Run();

  static int Say(string text) { MessageBox.Show(text, "DENBOX AI", MessageBoxButtons.OK, MessageBoxIcon.Warning); return 1; }
}
