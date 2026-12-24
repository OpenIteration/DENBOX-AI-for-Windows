using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace Denbox;

/// A Windows Job Object that ends every process in it when its handle is closed. Windows closes the handle also when this
/// program is killed. This is about lifetime only: it does not limit what the processes may read or send.
sealed class Job : IDisposable {
  readonly SafeFileHandle handle;

  public Job() {
    handle = CreateJobObjectW(IntPtr.Zero, null);
    if (handle.IsInvalid) throw new Win32Exception();
    var limits = new ExtendedLimits { Basic = { LimitFlags = KillOnClose } };
    if (!SetInformationJobObject(handle, ExtendedLimitInformation, ref limits, Marshal.SizeOf<ExtendedLimits>())) throw new Win32Exception();
  }

  public void Add(Process process) { if (!AssignProcessToJobObject(handle, process.SafeHandle)) throw new Win32Exception(); }
  public void Dispose() => handle.Dispose();

  const uint KillOnClose = 0x2000;
  const int ExtendedLimitInformation = 9;

  [StructLayout(LayoutKind.Sequential)]
  struct BasicLimits {
    public long PerProcessUserTimeLimit, PerJobUserTimeLimit; public uint LimitFlags; public nuint MinimumWorkingSetSize, MaximumWorkingSetSize;
    public uint ActiveProcessLimit; public nuint Affinity; public uint PriorityClass, SchedulingClass;
  }
  [StructLayout(LayoutKind.Sequential)]
  struct IoCounters { public ulong ReadOperations, WriteOperations, OtherOperations, ReadBytes, WriteBytes, OtherBytes; }
  [StructLayout(LayoutKind.Sequential)]
  struct ExtendedLimits {
    public BasicLimits Basic; public IoCounters Io; public nuint ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
  }

  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern SafeFileHandle CreateJobObjectW(IntPtr security, string? name);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetInformationJobObject(SafeFileHandle job, int kind, ref ExtendedLimits limits, int size);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool AssignProcessToJobObject(SafeFileHandle job, SafeProcessHandle process);
}
