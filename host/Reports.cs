using System.Runtime.InteropServices;

namespace Denbox;

/// After a crash, Windows can make a report with parts of the program's memory, and chat text can be in it. This asks Windows not to.
/// Programs started from here inherit the first setting: the service, the reader of files and the model engine. SECURITY.md says what stays.
static class Reports {
  public static void Off() {
    SetErrorMode(GetErrorMode() | 1 | 2);   // SEM_FAILCRITICALERRORS, SEM_NOGPFAULTERRORBOX: "The system does not invoke Windows Error Reporting"
    WerSetFlags(1);   // WER_FAULT_REPORTING_FLAG_NOHEAP, should there be a report all the same. Each program sets it for itself, see quiet() in service/windows.py
  }

  [DllImport("kernel32.dll")] internal static extern uint GetErrorMode();
  [DllImport("kernel32.dll")] static extern uint SetErrorMode(uint mode);
  [DllImport("kernel32.dll")] static extern int WerSetFlags(uint flags);
}
