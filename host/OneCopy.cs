using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;

namespace Denbox;

enum Start { First, Shown, Silent }

/// One copy of the app at a time works with a data folder, which only its owner can open where the disk keeps rights. A second start brings the window of the
/// first to the front and ends. An open file marks the folder as taken: Windows lets go of it also when the app is killed.
sealed class OneCopy : IDisposable {
  /// The folder could not be closed to others, or its disk keeps no rights. The person is told (MainWindow.cs).
  public static bool Open { get; internal set; }
  readonly string root;
  readonly EventWaitHandle call, leave;   // carry nothing but "show yourself" and "close"
  static readonly Regex Uninstaller = new(@"\Aunins\d{3}\.exe\z", RegexOptions.IgnoreCase);   // as Inno Setup names it
  FileStream? hold;
  RegisteredWaitHandle? listening, leaving;

  public OneCopy(string root) {
    this.root = root;
    Private(root);
    foreach (var part in new[] { "data", "webview" }) Private(Path.Combine(root, part));
    if (!Keeps(root)) Open = true;
    call = Sign("", root);
    leave = Sign("close ", root);
  }

  static EventWaitHandle Sign(string what, string root) => new(false, EventResetMode.AutoReset, @"Local\DENBOX AI " + what + Net48.Hex(Encoding.UTF8.GetBytes(Path.GetFullPath(root).ToUpperInvariant()))[..32]);

  /// First: this copy may work. Shown: another one has been told, and took it. Silent: another one has the folder and does not answer,
  /// or it is still saving. A copy that is about to end does not answer, so its folder is waited for.
  public Start Take(int seconds = 10) {
    AllowSetForegroundWindow(uint.MaxValue);   // Windows lets only the program that was just started hand over the front
    var end = Net48.Now + seconds * 1000;
    for (var told = false; ; Thread.Sleep(100)) {
      try { hold = new(Path.Combine(root, "in-use"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None); call.Reset(); leave.Reset(); return Start.First; }
      catch (IOException e) when ((uint)e.HResult == 0x80070020) { }   // open in another copy
      if (told && !call.WaitOne(0)) return Start.Shown;
      if (Net48.Now > end) { call.Reset(); return Start.Silent; }
      call.Set();
      told = true;
    }
  }

  /// From now on a second start shows this window, until it closes.
  public void Listen(Form window, Log log) {
    listening = ThreadPool.RegisterWaitForSingleObject(call, (_, _) => {
      try {
        window.BeginInvoke(() => {
          log.Write("shown for a second start");
          if (window.WindowState == FormWindowState.Minimized) ShowWindow(window.Handle, 9);   // as large as it was before
          window.Activate();
        });
      }
      catch (InvalidOperationException) { }   // closed in between
    }, null, -1, false);
    leaving = ThreadPool.RegisterWaitForSingleObject(leave, (_, _) => {
      try { window.BeginInvoke(() => { log.Write("closed by the installer"); window.Close(); }); }
      catch (InvalidOperationException) { }
    }, null, -1, false);
    // When Windows ends it only asks at first, and another program can still say no. Then this window stays open and has to go on listening.
    window.FormClosing += (_, e) => { if (!e.Cancel && e.CloseReason != CloseReason.WindowsShutDown) { listening.Unregister(null); leaving.Unregister(null); } };
  }

  /// For the installer and the uninstaller: closes the copy that works with this folder, as its own X does, so that it saves what was typed. True when none
  /// is open any more, and no other program from the folder of the app runs either. Makes nothing.
  public static bool Close(string root, string app, int seconds = 30) {
    using var leave = Sign("close ", root);
    for (var end = Net48.Now + seconds * 1000; ; Thread.Sleep(200)) {
      if (!Used(Path.Combine(root, "in-use"))) { if (!Running(app)) { leave.Reset(); return true; } }
      else leave.Set();
      if (Net48.Now > end) { leave.Reset(); return false; }
    }
  }

  static bool Used(string file) {
    try { using var free = new FileStream(file, FileMode.Open, FileAccess.ReadWrite, FileShare.None); return false; }
    catch (UnauthorizedAccessException) { return true; }
    catch (IOException e) { return (uint)e.HResult == 0x80070020; }   // otherwise there is no such file, so no copy has worked here
  }

  /// Programs of other people are not looked at; Windows does not tell where they are. The uninstaller lies in the folder of the app and runs until all is
  /// removed, so it does not count: it is the one that asks.
  static bool Running(string app) {
    var found = false;
    var folder = app.TrimEnd('\\') + "\\";
    using var me = Process.GetCurrentProcess();
    foreach (var p in Process.GetProcesses()) using (p)
      try { found |= p.Id != me.Id && p.SessionId == me.SessionId && p.MainModule!.FileName is var file && file.StartsWith(folder, StringComparison.OrdinalIgnoreCase) && !Uninstaller.IsMatch(file.Substring(folder.Length)); }
      catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException) { }   // Windows' own, or it has just ended
    return found;
  }

  /// Makes the folder for this person, Windows itself and its administrators. The folder with the chats is also closed to others when
  /// it is already there. Any other one then stays as it is: DENBOX_DATA may name a place with other things in it.
  internal static void Private(string folder) {
    var there = new DirectoryInfo(folder);
    if (there.Exists && there.Name != "data") return;
    using var me = WindowsIdentity.GetCurrent();
    var rights = new DirectorySecurity();
    rights.SetAccessRuleProtection(true, false);
    SecurityIdentifier[] ours = [me.User!, new(WellKnownSidType.LocalSystemSid, null), new(WellKnownSidType.BuiltinAdministratorsSid, null)];
    foreach (var who in ours)
      rights.AddAccessRule(new FileSystemAccessRule(who, FileSystemRights.FullControl, InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
    if (!there.Exists) { there.Create(rights); return; }
    try {
      var now = there.GetAccessControl().GetAccessRules(true, true, typeof(SecurityIdentifier)).Cast<FileSystemAccessRule>();
      if (!now.All(r => ours.Contains((SecurityIdentifier)r.IdentityReference))) there.SetAccessControl(rights);
    }   // Windows passes it on to the files that take their rights from the folder
    catch (Exception e) when (e is UnauthorizedAccessException or IOException or InvalidOperationException or NotSupportedException) { Open = true; }   // a disk without rights, such as a USB stick
  }

  /// Whether the disk of a folder keeps rights at all. FAT and exFAT, as on most USB sticks, do not: there everybody can open every file, and Windows need not
  /// say so when rights are set. When Windows does not answer, it counts as no.
  internal static bool Keeps(string folder) {
    var disk = new StringBuilder(1024);
    return GetVolumePathNameW(folder, disk, disk.Capacity) && GetVolumeInformationW(disk.ToString(), IntPtr.Zero, 0, IntPtr.Zero, IntPtr.Zero, out var can, IntPtr.Zero, 0) && (can & 8) != 0;   // FILE_PERSISTENT_ACLS
  }

  public void Dispose() { listening?.Unregister(null); leaving?.Unregister(null); hold?.Dispose(); call.Dispose(); leave.Dispose(); }

  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool GetVolumePathNameW(string path, StringBuilder disk, int size);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool GetVolumeInformationW(string disk, IntPtr name, int nameSize, IntPtr serial, IntPtr longest, out uint can, IntPtr system, int systemSize);
  [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(uint process);
  [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int how);
}
