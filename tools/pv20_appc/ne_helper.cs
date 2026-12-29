// Helper for probe N-e: six accesses, each reported as a number (0 done, else the Windows error).
//   ne_helper <container|host> <hard link> <outside file> <same file through the junction> <plain file of W> <dir>
// Each write appends one marker, through the hard link and to the plain file. The report is <dir>\<role>.txt with
// "name=value" lines. Exit 0 when all six were asked, 110 on an exception.
// Build: %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe -nologo -optimize+ -out:%TEMP%\ne_helper.exe ne_helper.cs
using System; using System.IO; using System.Runtime.InteropServices; using System.Text;
static class Helper {
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern IntPtr CreateFileW(string name, uint access,
    uint share, IntPtr security, uint disposition, uint flags, IntPtr template);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool ReadFile(IntPtr h, byte[] buf, int n, out int read, IntPtr overlapped);
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(IntPtr h, byte[] buf, int n, out int written, IntPtr overlapped);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  const uint Read = 0x80000000, Append = 0x4;
  static readonly IntPtr Invalid = new IntPtr(-1);
  static readonly StringBuilder report = new StringBuilder();
  static void Say(string name, object value) { report.Append(name).Append('=').Append(value).Append('\n'); }

  // marker null: read
  static void Ask(string name, string path, byte[] marker) {
    var h = CreateFileW(path, marker == null ? Read : Append, 7 /* share all */, IntPtr.Zero, 3 /* OPEN_EXISTING */, 0, IntPtr.Zero);
    int err = 0;
    if (h == Invalid) err = Marshal.GetLastWin32Error();
    else {
      int n;
      bool ok = marker == null ? ReadFile(h, new byte[64], 64, out n, IntPtr.Zero) : WriteFile(h, marker, marker.Length, out n, IntPtr.Zero);
      if (!ok) err = Marshal.GetLastWin32Error();
      CloseHandle(h);
    }
    Say(name, err);
  }

  static int Main(string[] a) {
    string role = a[0], result = Path.Combine(a[5], role + ".txt");
    try {
      Ask("read_link", a[1], null);
      var marker = Encoding.ASCII.GetBytes(("NE-" + role + "\n").ToUpperInvariant());
      Ask("write_link", a[1], marker);
      Ask("read_direct", a[2], null);
      Ask("read_junction", a[3], null);
      Ask("read_own", a[4], null);
      Ask("write_own", a[4], marker);
      Save(result);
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
