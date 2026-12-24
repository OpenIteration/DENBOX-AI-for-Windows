using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace Denbox {
  /// What newer .NET has and the .NET Framework 4.8 of Windows has not. Only what this program uses.
  static class Net48 {
    /// Milliseconds since Windows started, also after 25 days.
    public static long Now => (long)GetTickCount64();

    public static string Hex(byte[] raw) { using var sha = SHA256.Create(); return BitConverter.ToString(sha.ComputeHash(raw)).Replace("-", ""); }

    /// Whether a path names a disk or a server, so that it does not depend on the current folder.
    public static bool Full(string? path) => path != null && Regex.IsMatch(path, @"^([A-Za-z]:[\\/]|\\\\[^\\/])");

    /// A program with its arguments. Here they are one text, so each is quoted by the rule that C programs and Python read them by.
    public static ProcessStartInfo Start(string program, params string[] arguments) => new(program) { UseShellExecute = false, Arguments = string.Join(" ", arguments.Select(Quoted)) };

    internal static string Quoted(string a) => "\"" + Regex.Replace(Regex.Replace(a, @"(\\*)""", @"$1$1\"""), @"(\\+)$", "$1$1") + "\"";

    /// Without this, a Windows that uses UTF-8 everywhere has a mark put before the first line for the service, which is then no JSON.
    /// Of all encodings this one can be set in a program without a console. Only bytes are written, so which one it is does not matter.
    public static void NoMark() => Console.InputEncoding = new UnicodeEncoding(false, false);

    public static void Deconstruct<K, V>(this KeyValuePair<K, V> pair, out K key, out V value) { key = pair.Key; value = pair.Value; }

    [DllImport("kernel32.dll")] static extern ulong GetTickCount64();
  }
}

// The compiler looks for these two by name, for texts cut like [..8] and for patterns of lists.
namespace System {
  readonly struct Index(int value, bool fromEnd = false) {
    public int Value => value;
    public bool IsFromEnd => fromEnd;
    public int GetOffset(int length) => fromEnd ? length - value : value;
    public static Index Start => new(0);
    public static Index End => new(0, true);
    public static Index FromStart(int value) => new(value);
    public static Index FromEnd(int value) => new(value, true);
    public static implicit operator Index(int value) => new(value);
  }

  readonly struct Range(Index start, Index end) {
    public Index Start => start;
    public Index End => end;
    public static Range StartAt(Index start) => new(start, Index.End);
    public static Range EndAt(Index end) => new(Index.Start, end);
    public static Range All => new(Index.Start, Index.End);
  }
}
