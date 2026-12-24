using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace Denbox;

/// Explains that a part from Microsoft is missing or too old, and where to get it. Nothing is downloaded or installed by this app itself.
static class MissingPart {
  const int Again = 100, Open = 101;   // the two own buttons

  /// True for "Try again", false when the person gives up. A long address is cut off by Windows in the message, so take a short one.
  public static bool Ask(bool old, string need, string get, string address) {
    Told told = (_, what, button, _, _) => {
      if (what != 2 || (long)button != Open) return 0;   // TDN_BUTTON_CLICKED
      try { Process.Start(new ProcessStartInfo("https://" + address) { UseShellExecute = true })?.Dispose(); } catch (Win32Exception) { }   // no browser on this PC
      return 1;   // the message stays
    };
    var texts = new[] { "Try again", "Open Microsoft's page" }.Select(Marshal.StringToHGlobalUni).ToArray();
    var buttons = Marshal.AllocHGlobal(2 * Marshal.SizeOf<Button>());
    try {
      for (var n = 0; n < 2; n++) Marshal.StructureToPtr(new Button { Id = Again + n, Text = texts[n] }, buttons + n * Marshal.SizeOf<Button>(), false);
      var message = new Message {
        Size = Marshal.SizeOf<Message>(), Flags = 8, CommonButtons = 0x20,   // it can be closed with Escape, and has Windows' own button "Close"
        Title = "DENBOX AI", Icon = (IntPtr)0xFFFF,   // TD_WARNING_ICON
        Heading = old ? "A part from Microsoft is too old" : "A part from Microsoft is missing",
        Text = $"{need} Your chats are not affected.\n\n1. {get}\n2. Install it.\n3. Choose Try again.\n\n" +
          "No internet on this PC? Download the installer on another PC and bring it here, for example on a USB stick. The address is:\n" + address,
        ButtonCount = 2, Buttons = buttons, DefaultButton = Again, Callback = Marshal.GetFunctionPointerForDelegate(told)
      };
      Marshal.ThrowExceptionForHR(TaskDialogIndirect(ref message, out var pressed, IntPtr.Zero, IntPtr.Zero));
      GC.KeepAlive(told);
      return pressed == Again;
    }
    finally { Marshal.FreeHGlobal(buttons); foreach (var t in texts) Marshal.FreeHGlobal(t); }
  }

  delegate int Told(IntPtr window, uint what, IntPtr button, IntPtr more, IntPtr data);

  // As in Windows' commctrl.h, where both are packed.
  [StructLayout(LayoutKind.Sequential, Pack = 1)]
  struct Button { public int Id; public IntPtr Text; }
  [StructLayout(LayoutKind.Sequential, Pack = 1, CharSet = CharSet.Unicode)]
  struct Message {
    public int Size; public IntPtr Parent, Instance; public int Flags, CommonButtons; public string? Title; public IntPtr Icon; public string? Heading, Text;
    public int ButtonCount; public IntPtr Buttons; public int DefaultButton, RadioCount; public IntPtr Radios; public int DefaultRadio;
    public string? Tick, More, MoreOpen, MoreClosed; public IntPtr FooterIcon; public string? Footer; public IntPtr Callback, Data; public int Width;
  }

  [DllImport("comctl32.dll", CharSet = CharSet.Unicode)] static extern int TaskDialogIndirect(ref Message message, out int pressed, IntPtr radio, IntPtr tick);
}
