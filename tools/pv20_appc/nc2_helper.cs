// Helper for probe N-c2: one program, three roles. It is told a handle NUMBER, writes one marker to
// it first of all, and reports what Windows said in <dir>\<tag>.<role>.txt as "name=value" lines.
// Under strict handle checks Windows raises 0xC0000008 where it returns error 6 elsewhere: the code
// of a raised exception is reported in the same field.
//   nc2_helper <chosen|bystander|grandchild> <handle> <dir> <tag> [grandchild]
// chosen: with "grandchild", then removes inheritance, starts the grandchild with inheritance on,
// and ends; without it (the control), just ends.
// bystander and grandchild: then stay alive until the probe's Job ends them.
// Exit codes of chosen: 0 done, 101 inheritance not removed, 102 grandchild not started, 103 write failed.
// Build: %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe -nologo -optimize+ -out:%TEMP%\nc2_helper.exe nc2_helper.cs
using System; using System.IO; using System.Runtime.InteropServices; using System.Text; using System.Threading;
static class Helper {
  [StructLayout(LayoutKind.Sequential)] struct StartupInfo {
    public int cb; public IntPtr reserved, desktop, title; public int x, y, xSize, ySize, xChars, yChars, fill, flags;
    public short show, reserved2; public IntPtr reservedPtr, stdIn, stdOut, stdErr; }
  [StructLayout(LayoutKind.Sequential)] struct ProcessInfo { public IntPtr process, thread; public int pid, tid; }
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(IntPtr h, byte[] buf, int n, out int written, IntPtr overlapped);
  [DllImport("kernel32.dll", SetLastError = true)] static extern uint GetFileType(IntPtr h);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetHandleInformation(IntPtr h, uint mask, uint flags);
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool CreateProcessW(string app, StringBuilder command,
    IntPtr processAttributes, IntPtr threadAttributes, bool inherit, uint flags, IntPtr env, string cwd, ref StartupInfo si, out ProcessInfo pi);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

  static readonly StringBuilder report = new StringBuilder();
  static void Say(string name, object value) { report.Append(name).Append('=').Append(value).Append('\n'); }

  static int Main(string[] a) {
    string role = a[0], dir = a[2], tag = a[3];
    string result = Path.Combine(dir, tag + "." + role + ".txt");
    try {
      // the handle is never wrapped or closed: only the end of this process may close it
      var h = new IntPtr(long.Parse(a[1]));
      var marker = Encoding.ASCII.GetBytes(("NC2-" + tag + "-" + role + "\n").ToUpperInvariant());
      int written; bool ok = false; uint err;
      try { ok = WriteFile(h, marker, marker.Length, out written, IntPtr.Zero); err = ok ? 0 : (uint)Marshal.GetLastWin32Error(); }
      catch (SEHException) { err = (uint)Marshal.GetExceptionCode(); }
      Say("write_ok", ok ? 1 : 0); Say("write_err", err);
      uint type;
      try { type = GetFileType(h); } catch (SEHException) { type = (uint)Marshal.GetExceptionCode(); }
      Say("file_type", type);
      if (role != "chosen") { Save(result); Thread.Sleep(120000); return 0; }
      int code = ok ? 0 : 103;
      if (a.Length < 5 || a[4] != "grandchild") { Save(result); return code; }
      if (!SetHandleInformation(h, 1, 0)) { Say("noinherit_err", Marshal.GetLastWin32Error()); code = 101; }
      else {
        var si = new StartupInfo(); si.cb = Marshal.SizeOf(typeof(StartupInfo));
        ProcessInfo pi;
        var command = new StringBuilder("\"" + typeof(Helper).Assembly.Location + "\" grandchild " + a[1] + " \"" + dir + "\" " + tag);
        if (!CreateProcessW(null, command, IntPtr.Zero, IntPtr.Zero, true, 0x8 /* DETACHED_PROCESS */, IntPtr.Zero, null, ref si, out pi)) {
          Say("spawn_err", Marshal.GetLastWin32Error()); code = 102; }
        else { Say("grandchild_pid", pi.pid); CloseHandle(pi.thread); CloseHandle(pi.process); }
      }
      Save(result);
      return code;
    } catch (Exception e) {
      // type and code only: a message could hold a path
      Say("exception", e.GetType().Name + " " + Marshal.GetHRForException(e));
      try { Save(result); } catch (Exception) { }
      return 110;
    }
  }

  // the probe must never read half a report
  static void Save(string path) { File.WriteAllText(path + ".tmp", report.ToString()); File.Move(path + ".tmp", path); }
}
