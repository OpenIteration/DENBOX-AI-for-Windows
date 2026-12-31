namespace Denbox;

/// Which addresses may open in the window. The app has one page, and everything else stays out.
static class Policy {
  // .example is reserved (RFC 6761), so no real site can ever have this name.
  public const string Host = "app.denbox.example";
  public const string Page = "https://" + Host + "/index.html";

  /// The app's own page, also with a #part. Exact on purpose: another file, port or user name is not the app.
  public static bool IsPage(string? address) => address != null && address.Split('#')[0] == Page;

  /// Frames show previews that the page itself holds as data. They get no bridge (adapter.js) and no network (the page's policy).
  public static bool Frame(string? address) => address != null &&
    (address is "about:blank" or "about:srcdoc" || address.StartsWith("data:", StringComparison.OrdinalIgnoreCase));

  /// A source that the person has asked to see: a page of the web in their own browser, and nothing that would start a program, open a file or carry a name and a password.
  public static bool Link(string? address) => address is { Length: > 0 and <= 2000 } && !address.Any(c => c < ' ' || c == '"' || c == '\\') &&
    Uri.TryCreate(address, UriKind.Absolute, out var u) && u.Scheme is "https" or "http" && u.IsDefaultPort && u.UserInfo == "" && u.Host.Contains('.') && u.HostNameType == UriHostNameType.Dns;

  /// Files of the page: only from the app's own folder. Pictures and fonts that the page holds as data can be longer than an address that Uri reads here.
  public static bool Resource(string? address) =>
    address != null && (address.StartsWith("data:", StringComparison.OrdinalIgnoreCase) || address.StartsWith("blob:", StringComparison.OrdinalIgnoreCase) ||
      Uri.TryCreate(address, UriKind.Absolute, out var u) && u.Scheme == "https" && u.Host == Host && u.IsDefaultPort && u.UserInfo == "");
}
