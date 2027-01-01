using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;

namespace Denbox.Tab;

/// DENBOX Tab: passes messages between the browser extension of DENBOX AI and the running app, and nothing else. The browser starts it (native messaging) and
/// ends it. It reads no message: it checks who starts it, who answers, and how long each message is. It does what tab/main.swift of the Mac app does, in the same order.
///
/// It lies in the folder "shared-tab" of the app's data, beside "word", the secret of this start of the app. The door is a named pipe, whose name comes from that secret (service/tabwin.py).
static class Program {
  const string Origin = "chrome-extension://olgmaoahgoiaikpbdfemgaojonmdcnjj/";   // the one extension it works for: the key in extension/manifest.json makes this name
  const int Most = 1024 * 1024, Greeting = 5000;
  static readonly Stream Browser = Console.OpenStandardInput(), Told = Console.OpenStandardOutput();
  static int settled;   // 1 as soon as the greeting has ended, in whichever way

  static int Main(string[] arguments) {
    if (arguments.Length == 0 || arguments[0] != Origin) return 2;
    using var person = WindowsIdentity.GetCurrent();
    var me = person.User!;
    var word = Word(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "word"), me);

    // From here on it has five seconds until both know each other.
    using var limit = new System.Threading.Timer(_ => { if (Interlocked.Exchange(ref settled, 1) == 0) Leave("stranger"); }, null, Greeting, Timeout.Infinite);
    using var app = Door(word, me);
    if (Take(app, 32) is not { } theirs) return Stranger();
    var mine = new byte[32];
    using (var random = RandomNumberGenerator.Create()) random.GetBytes(mine);
    // Both show that they know the secret, without saying it: a sum over it, over who speaks, and over a random number of each side. So an old answer is worth nothing.
    if (!Give(app, Joined(mine, Seal(word, "host", theirs, mine))) || Take(app, 32) is not { } proof || !Same(proof, Seal(word, "app", theirs, mine))) return Stranger();
    if (Interlocked.Exchange(ref settled, 1) != 0) Thread.Sleep(Timeout.Infinite);   // too late: the clock is just ending this

    // From here on messages only go through, whole ones. When one side ends, all ends.
    new Thread(() => { while (Message(app) is { } m && Give(Told, m)) { } Environment.Exit(0); }) { IsBackground = true }.Start();
    while (Message(Browser) is { } m && Give(app, m)) { }
    Environment.Exit(0);
    return 0;
  }

  /// The secret counts only if nobody else can read it: a plain file of this person, open to nobody but them, Windows itself and its administrators.
  static byte[] Word(string path, SecurityIdentifier me) {
    byte[]? word = null;
    try {
      if ((File.GetAttributes(path) & (FileAttributes.ReparsePoint | FileAttributes.Directory)) == 0) {
        using var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        if (file.Length == 32 && Ours(file.GetAccessControl(), me)) word = Take(file, 32);
      }
    }
    catch (Exception e) when (e is FileNotFoundException or DirectoryNotFoundException) { Leave("away"); }
    catch (Exception e) when (e is IOException or UnauthorizedAccessException or NotSupportedException or InvalidOperationException) { }
    if (word == null) Leave("stranger");
    return word!;
  }

  static bool Ours(FileSecurity rights, SecurityIdentifier me) {
    var admins = new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null);
    SecurityIdentifier[] allowed = [me, admins, new(WellKnownSidType.LocalSystemSid, null), new("S-1-3-4")];   // the last one stands for the owner
    var owner = rights.GetOwner(typeof(SecurityIdentifier));
    return (me.Equals(owner) || admins.Equals(owner))
      && rights.GetAccessRules(true, true, typeof(SecurityIdentifier)).Cast<FileSystemAccessRule>().All(r => r.AccessControlType == AccessControlType.Deny || allowed.Contains((SecurityIdentifier)r.IdentityReference));
  }

  /// The pipe of the running app. It must belong to this person; what stands behind it learns who connects and can do nothing in their name.
  static NamedPipeClientStream Door(byte[] word, SecurityIdentifier me) {
    string name;
    using (var sum = new HMACSHA256(word)) name = "DENBOX.Tab." + BitConverter.ToString(sum.ComputeHash(Encoding.ASCII.GetBytes("denbox-tab-1 door\n"))).Replace("-", "").ToLowerInvariant();
    var app = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous, TokenImpersonationLevel.Identification);
    var says = "stranger";
    try {
      app.Connect(1500);
      if (me.Equals(app.GetAccessControl().GetOwner(typeof(SecurityIdentifier)))) says = "";
    }
    catch (Exception e) when (e is TimeoutException or IOException) { says = "away"; }
    catch (Exception e) when (e is UnauthorizedAccessException or InvalidOperationException) { }
    if (says != "") Settle(says);
    return app;
  }

  static byte[] Seal(byte[] word, string who, byte[] a, byte[] b) {
    using var sum = new HMACSHA256(word);
    return sum.ComputeHash(Joined(Encoding.ASCII.GetBytes("denbox-tab-1 " + who + "\n"), a, b));
  }

  static byte[] Joined(params byte[][] parts) => parts.SelectMany(p => p).ToArray();

  /// Takes the same time whatever differs.
  static bool Same(byte[] a, byte[] b) {
    var differs = a.Length ^ b.Length;
    for (var i = 0; i < a.Length && i < b.Length; i++) differs |= a[i] ^ b[i];
    return differs == 0;
  }

  /// Exactly n bytes, or null when the other side is gone.
  static byte[]? Take(Stream from, int n) {
    var all = new byte[n];
    return Fill(from, all, 0) ? all : null;
  }

  static bool Fill(Stream from, byte[] all, int got) {
    try {
      while (got < all.Length) {
        var more = from.Read(all, got, all.Length - got);
        if (more <= 0) return false;
        got += more;
      }
      return true;
    }
    catch (Exception e) when (Gone(e)) { return false; }
  }

  static bool Give(Stream to, byte[] all) {
    try { to.Write(all, 0, all.Length); to.Flush(); return true; }
    catch (Exception e) when (Gone(e)) { return false; }
  }

  static bool Gone(Exception e) => e is IOException or OperationCanceledException or InvalidOperationException or UnauthorizedAccessException;

  /// One message: its length in four bytes as this processor writes numbers, then that many bytes.
  static byte[]? Message(Stream from) {
    if (Take(from, 4) is not { } head) return null;
    var n = BitConverter.ToUInt32(head, 0);
    if (n == 0 || n > Most) return null;
    var all = new byte[4 + (int)n];
    head.CopyTo(all, 0);
    return Fill(from, all, 4) ? all : null;
  }

  static int Stranger() { Settle("stranger"); return 0; }

  /// Ends the greeting with a word for the extension, unless the clock has done so.
  static void Settle(string says) {
    if (Interlocked.Exchange(ref settled, 1) != 0) Thread.Sleep(Timeout.Infinite);
    Leave(says);
  }

  static void Leave(string says) {
    var text = Encoding.ASCII.GetBytes("{\"op\":\"" + says + "\"}");
    Give(Told, Joined(BitConverter.GetBytes(text.Length), text));
    Environment.Exit(0);
  }
}
