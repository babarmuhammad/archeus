// Helper for probe N-b2: tries to open a named pipe by its name and reports what Windows said.
//   nb2_helper <main|control> <pipe path> <dir>
// main: asks for read and write, then write, then read, closes what it got, reports, ends with 0.
// control: asks for read and write, writes one marker, reports, and stays alive until it is ended.
// The report is <dir>\<role>.txt with "name=value" lines; a value is 0 for opened, else the Windows error.
// Build: %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe -nologo -optimize+ -out:%TEMP%\nb2_helper.exe nb2_helper.cs
using System; using System.IO; using System.Runtime.InteropServices; using System.Text; using System.Threading;
static class Helper {
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern IntPtr CreateFileW(string name, uint access,
    uint share, IntPtr security, uint disposition, uint flags, IntPtr template);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(IntPtr h, byte[] buf, int n, out int written, IntPtr overlapped);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  const uint Read = 0x80000000, Write = 0x40000000;
  static readonly IntPtr Invalid = new IntPtr(-1);
  static readonly StringBuilder report = new StringBuilder();
  static void Say(string name, object value) { report.Append(name).Append('=').Append(value).Append('\n'); }

  static IntPtr Open(string pipe, uint access, string name) {
    var h = CreateFileW(pipe, access, 0, IntPtr.Zero, 3 /* OPEN_EXISTING */, 0, IntPtr.Zero);
    Say(name, h == Invalid ? Marshal.GetLastWin32Error() : 0);
    return h;
  }

  static int Main(string[] a) {
    string role = a[0], pipe = a[1], result = Path.Combine(a[2], role + ".txt");
    try {
      if (role == "main") {
        foreach (var ask in new[] { Tuple.Create("rw", Read | Write), Tuple.Create("w", Write), Tuple.Create("r", Read) }) {
          var h = Open(pipe, ask.Item2, ask.Item1);
          if (h != Invalid) CloseHandle(h);
        }
        Save(result);
        return 0;
      }
      var c = Open(pipe, Read | Write, "rw");
      if (c != Invalid) {
        var marker = Encoding.ASCII.GetBytes("NB2-CONTROL\n");
        int written;
        Say("write", WriteFile(c, marker, marker.Length, out written, IntPtr.Zero) ? 0 : Marshal.GetLastWin32Error());
      }
      Save(result);
      Thread.Sleep(120000);
      return 0;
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
