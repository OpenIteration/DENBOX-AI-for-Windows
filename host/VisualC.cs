using System.Diagnostics;

namespace Denbox;

/// Looks for Microsoft's Visual C++ runtime, which Python needs, and helps when it is missing or too old. DENBOX AI does not come with it:
/// it is in Windows, where Microsoft's own installer puts it, on most PCs. One beside Python counts, too, because Python looks there first.
/// The model engine does not need it: it is built with llvm-mingw (engines/build.json).
static class VisualC {
  /// Microsoft asks for a runtime at least as new as the tools that built the program. tests/test_parts.py compares this with what Python says of itself.
  static readonly Version Needed = new(14, 44);
  static readonly string[] Files = ["vcruntime140.dll", "vcruntime140_1.dll"];
  const string Download = "learn.microsoft.com/cpp/windows/latest-supported-vc-redist";

  /// What is wrong, or null, and where the runtime comes from.
  public static (string? Wrong, bool Old, string From) Look(string beside, string windows) {
    if (Files.All(f => File.Exists(Path.Combine(beside, f)))) return (null, false, "beside Python");
    foreach (var name in Files) {
      var file = Path.Combine(windows, name);
      if (!File.Exists(file)) return ($"{name} missing", false, "");
      var v = FileVersionInfo.GetVersionInfo(file);
      if (new Version(v.FileMajorPart, v.FileMinorPart) < Needed) return ($"{name} {v.FileVersion} too old", true, "");
    }
    return (null, false, "in Windows, " + FileVersionInfo.GetVersionInfo(Path.Combine(windows, Files[0])).FileVersion);
  }

  /// Asks until it is there. False when the person gives up.
  public static bool Ready(Log log, string beside, string windows) {
    for (;;) {
      var (wrong, old, from) = Look(beside, windows);
      log.Write("Visual C++ runtime " + (wrong ?? from));
      if (wrong == null) return true;
      if (!MissingPart.Ask(old, "DENBOX AI needs the Microsoft Visual C++ Redistributable to keep your chats.",
        "Get the latest “X64” version from Microsoft. Windows may ask for an administrator.", Download)) return false;
    }
  }
}
