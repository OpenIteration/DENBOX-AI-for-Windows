using System.Diagnostics;
using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;

namespace Denbox.Tests;

/// DENBOX Tab.exe (tab/Program.cs), started as a browser starts it, against a pipe that is made here and can lie. The pipe of the real service, the entries of the browsers and the way through both
/// are in tests/test_tabwin.py. No browser is started or changed.
static partial class Checks {
  const string Extension = "chrome-extension://olgmaoahgoiaikpbdfemgaojonmdcnjj/";

  static void Tab(string app, string folder) {
    Console.WriteLine("the program for the shared tab");
    Directory.CreateDirectory(folder);
    var program = Path.Combine(folder, "DENBOX Tab.exe"); var word = Path.Combine(folder, "word");
    File.Copy(Path.Combine(app, "tab", "DENBOX Tab.exe"), program);   // a copy that stands alone, as in the data folder
    using var person = WindowsIdentity.GetCurrent();
    var me = person.User!;
    var secret = Some(32);

    // Who starts it.
    string[][] strangers = [[], ["chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/"], ["--parent-window=5", Extension], [Extension.TrimEnd('/')], [Extension.ToUpperInvariant()]];
    foreach (var arguments in strangers) {
      var (code, said) = Alone(program, arguments);
      Is(code == 2 && said.Length == 0, "started for somebody else it ends without a word", $"{arguments.Length} {code} {said.Length}");
    }

    // The secret.
    Is(Word(program) == "away", "without a secret the app is not running");
    File.WriteAllBytes(word, secret);
    Closed(word, me);
    Is(Word(program) == "away", "a secret without a pipe: the app is not running");
    File.WriteAllBytes(word, Some(31));
    Is(Word(program) == "stranger", "a secret of another length is none");
    File.WriteAllBytes(word, secret);
    var open = File.GetAccessControl(word);
    open.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.WorldSid, null), FileSystemRights.Read, AccessControlType.Allow));
    File.SetAccessControl(word, open);
    Is(Word(program) == "stranger", "a secret that others can read is none");
    File.Delete(word);
    Directory.CreateDirectory(word);
    Is(Word(program) == "stranger", "and a folder with its name is none");
    Directory.Delete(word);
    File.WriteAllBytes(word, secret);
    Closed(word, me);

    // Who answers.
    using (var pipe = Door(secret, me, mine: false)) Is(Word(program) == "stranger", "a pipe that this person may not open");
    var other = Greeted(program, secret, me, (theirs, mine) => Seal(Some(32), "app", theirs, mine));
    Is(other == "stranger", "somebody who does not know the secret", other);
    other = Greeted(program, secret, me, (theirs, mine) => Seal(secret, "host", theirs, mine));
    Is(other == "stranger", "its own words sent back", other);
    var clock = Stopwatch.StartNew();
    other = Greeted(program, secret, me, (_, _) => null);
    Is(other == "stranger" && clock.ElapsedMilliseconds is > 3000 and < 20000, "somebody who says nothing: not waited for longer than five seconds", $"{other} {clock.ElapsedMilliseconds} ms");

    // What goes through.
    string[][] browsers = [[Extension], [Extension, "--parent-window=5"]];   // Chrome on Windows gives a second argument
    foreach (var arguments in browsers)
      using (var line = new Between(program, secret, me, arguments)) {
        Is(line.Proved, "it proves that it knows the secret");
        var small = Encoding.UTF8.GetBytes("{\"op\":\"hello\",\"v\":1,\"n\":1,\"é\":\"\n\r\u001a\"}");   // the bytes that a text stream of Windows would change
        line.Browser.Write(Framed(small), 0, small.Length + 4); line.Browser.Flush();
        Is(Same(Whole(line.App), small), "a message of the browser arrives as it was");
        line.App.Write(Framed(small), 0, small.Length + 4);
        Is(Same(Whole(line.Told), small), "and one of the app, too");
        if (arguments.Length > 1) {
          var big = Some(1024 * 1024);
          var way = Task.Run(() => { line.App.Write(Framed(big), 0, big.Length + 4); });
          Is(Same(Whole(line.Told), big) && way.Wait(5000), "the longest message goes through whole");
        }
        line.Browser.Close();
        Is(line.Ends() == 0, "when the browser closes, it ends");
      }
    foreach (var (length, name) in new[] { (0, "a message without a length"), (1024 * 1024 + 1, "one that is too long"), (-1, "one with a mad length") }) {
      using (var line = new Between(program, secret, me, Extension)) {
        line.Browser.Write(BitConverter.GetBytes(length), 0, 4); line.Browser.Flush();
        var got = Whole(line.App);
        Is(got == null && line.Ends() == 0, name + " of the browser ends it, and nothing of it reaches the app");
      }
      using (var line = new Between(program, secret, me, Extension)) {
        line.App.Write(BitConverter.GetBytes(length), 0, 4);
        Is(Whole(line.Told) == null && line.Ends() == 0, name + " of the app ends it, too");
      }
    }
    using (var line = new Between(program, secret, me, Extension)) {
      line.Browser.Write(Framed(Some(100)), 0, 50); line.Browser.Close();
      Is(Whole(line.App) == null && line.Ends() == 0, "half a message is not passed on");
    }
    using (var line = new Between(program, secret, me, Extension)) {
      line.App.Dispose();
      Is(line.Ends() == 0, "when the app closes, it ends");
    }
  }

  static byte[] Some(int n) { var all = new byte[n]; using var random = RandomNumberGenerator.Create(); random.GetBytes(all); return all; }
  static bool Same(byte[]? a, byte[] b) => a != null && a.SequenceEqual(b);
  static byte[] Framed(byte[] body) => [.. BitConverter.GetBytes(body.Length), .. body];
  static byte[] Seal(byte[] word, string who, byte[] a, byte[] b) { using var sum = new HMACSHA256(word); return sum.ComputeHash([.. Encoding.ASCII.GetBytes("denbox-tab-1 " + who + "\n"), .. a, .. b]); }

  /// The rights that a file in the data folder has: this person, Windows and its administrators.
  static void Closed(string file, SecurityIdentifier me) {
    var rights = new FileSecurity();
    rights.SetAccessRuleProtection(true, false);
    SecurityIdentifier[] ours = [me, new(WellKnownSidType.LocalSystemSid, null), new(WellKnownSidType.BuiltinAdministratorsSid, null)];
    foreach (var who in ours) rights.AddAccessRule(new FileSystemAccessRule(who, FileSystemRights.FullControl, AccessControlType.Allow));
    File.SetAccessControl(file, rights);
  }

  /// The app's end of the pipe, as service/tabwin.py names it. mine: whether this person may open it.
  static NamedPipeServerStream Door(byte[] secret, SecurityIdentifier me, bool mine = true) {
    using var sum = new HMACSHA256(secret);
    var name = "DENBOX.Tab." + BitConverter.ToString(sum.ComputeHash(Encoding.ASCII.GetBytes("denbox-tab-1 door\n"))).Replace("-", "").ToLowerInvariant();
    var rights = new PipeSecurity();
    rights.SetOwner(me);
    rights.AddAccessRule(new PipeAccessRule(mine ? me : new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null), PipeAccessRights.FullControl, AccessControlType.Allow));
    return new NamedPipeServerStream(name, PipeDirection.InOut, 1, PipeTransmissionMode.Byte, PipeOptions.Asynchronous, 65536, 65536, rights);
  }

  static byte[]? Exactly(Stream from, int n) {
    var all = new byte[n];
    try { for (var got = 0; got < n;) { var read = from.ReadAsync(all, got, n - got); if (!read.Wait(15000) || read.Result == 0) return null; got += read.Result; } }
    catch (Exception e) when (e is IOException or AggregateException or InvalidOperationException) { return null; }
    return all;
  }

  static byte[]? Whole(Stream from) {
    if (Exactly(from, 4) is not { } head) return null;
    var n = BitConverter.ToInt32(head, 0);
    return n > 0 && n <= 1024 * 1024 ? Exactly(from, n) : null;
  }

  static Process Started(string program, string[] arguments) {
    var start = Net48.Start(program, arguments);
    start.RedirectStandardInput = start.RedirectStandardOutput = start.CreateNoWindow = true;
    return Process.Start(start)!;
  }

  static (int Code, byte[] Said) Alone(string program, params string[] arguments) {
    using var p = Started(program, arguments);
    var said = new MemoryStream(); var all = p.StandardOutput.BaseStream.CopyToAsync(said);
    if (!p.WaitForExit(15000)) { p.Kill(); return (-1, []); }
    all.Wait(5000);
    return (p.ExitCode, said.ToArray());
  }

  /// The one word that it sends the extension before it ends.
  static string Word(string program) { var (code, said) = Alone(program, Extension); return code == 0 ? Op(said) : $"exit code {code}"; }
  static string Op(byte[] said) {
    var text = said.Length > 4 && BitConverter.ToInt32(said, 0) == said.Length - 4 ? Encoding.UTF8.GetString(said, 4, said.Length - 4) : "";
    return text is "{\"op\":\"away\"}" or "{\"op\":\"stranger\"}" ? text.Split('"')[3] : $"{said.Length} bytes";
  }

  /// What it says to somebody who answers the greeting in this way; null is no answer.
  static string Greeted(string program, byte[] secret, SecurityIdentifier me, Func<byte[], byte[], byte[]?> answer) {
    using var pipe = Door(secret, me);
    var there = pipe.WaitForConnectionAsync();
    using var p = Started(program, [Extension]);
    if (!there.Wait(15000)) { p.Kill(); return "it did not come"; }
    var theirs = Some(32);
    pipe.Write(theirs, 0, 32);
    if (Exactly(pipe, 64) is not { } first) { p.Kill(); return "it said nothing"; }
    var proof = answer(theirs, first.Take(32).ToArray());
    if (proof != null) pipe.Write(proof, 0, proof.Length);
    var said = Whole(p.StandardOutput.BaseStream);
    if (!p.WaitForExit(15000)) { p.Kill(); return "it did not end"; }
    return said == null ? "nothing" : Op(Framed(said));
  }

  /// The program between a browser and an app that know each other.
  sealed class Between : IDisposable {
    public readonly NamedPipeServerStream App;
    readonly Process process;
    public readonly bool Proved;
    public Stream Browser => process.StandardInput.BaseStream;
    public Stream Told => process.StandardOutput.BaseStream;

    public Between(string program, byte[] secret, SecurityIdentifier me, params string[] arguments) {
      App = Door(secret, me);
      var there = App.WaitForConnectionAsync();
      process = Started(program, arguments);
      if (!there.Wait(15000)) return;
      var theirs = Some(32);
      App.Write(theirs, 0, 32);
      if (Exactly(App, 64) is not { } first) return;
      var mine = first.Take(32).ToArray();
      Proved = first.Skip(32).SequenceEqual(Seal(secret, "host", theirs, mine));
      App.Write(Seal(secret, "app", theirs, mine), 0, 32);
    }

    /// Its exit code, or -1 when it goes on.
    public int Ends() => process.WaitForExit(10000) ? process.ExitCode : -1;

    public void Dispose() { App.Dispose(); if (!process.WaitForExit(5000)) process.Kill(); process.Dispose(); }
  }
}
