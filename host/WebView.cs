using Microsoft.Web.WebView2.Core;

namespace Denbox;

/// Looks for the WebView2 Runtime, the part of Windows that draws the window, and helps when it is missing or too old.
static class WebView {
  /// The first version with everything MainWindow.cs uses; the newest of it is the filter for requests of every kind of source.
  const string Needed = "122.0.2365.46";
  const string Download = "developer.microsoft.com/microsoft-edge/webview2";

  /// The version that is there, or null.
  public static string? Version() {
    try { return CoreWebView2Environment.GetAvailableBrowserVersionString(); } catch (WebView2RuntimeNotFoundException) { return null; }
  }

  public static bool Enough(string? version) => version != null && CoreWebView2Environment.CompareBrowserVersions(version, Needed) >= 0;

  /// Asks until it is there. False when the person gives up.
  public static bool Ready(Log log) {
    for (;;) {
      var version = Version();
      log.Write("start, WebView2 " + (version ?? "missing"));
      if (Enough(version)) return true;
      if (!MissingPart.Ask(version != null, "DENBOX AI needs the Microsoft Edge WebView2 Runtime to draw its window.",
        "Get the “Evergreen Standalone Installer” for x64 from Microsoft.", Download)) return false;
    }
  }
}
