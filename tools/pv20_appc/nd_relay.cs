// In-container relay for probe N-d: AF_UNIX listener -> one inherited pipe handle. Starts the CLI
// itself, after the listener is bound, and exits with the CLI's code. Relay errors: 200 + stage.
// "--tcp <port>" is the collector control: one loopback connect, exit 0 connected, 100 refused.
// Build: %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe -nologo -optimize+ nd_relay.cs
using System; using System.Diagnostics; using System.IO; using System.Net; using System.Net.Sockets;
using System.Runtime.InteropServices; using System.Text; using System.Threading; using Microsoft.Win32.SafeHandles;
class UnixEndPoint : EndPoint {
  readonly byte[] path; public UnixEndPoint(string p) { path = Encoding.UTF8.GetBytes(p); if (path.Length > 107) throw new ArgumentException("path"); }
  public override AddressFamily AddressFamily { get { return AddressFamily.Unix; } }
  public override SocketAddress Serialize() { var s = new SocketAddress(AddressFamily.Unix, 110); for (int i = 0; i < path.Length; i++) s[2 + i] = path[i]; return s; }
  public override EndPoint Create(SocketAddress a) { return this; }
}
static class Relay {
  [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetHandleInformation(IntPtr h, uint mask, uint flags);
  static int Main(string[] a) {
    if (a[0] == "--tcp") {
      try { using (var c = new TcpClient()) c.Connect("127.0.0.1", int.Parse(a[1])); return 0; }
      catch (SocketException e) { Console.WriteLine("tcp " + e.ErrorCode); return 100; }
    }
    int stage = 0;
    try {
      var h = new IntPtr(long.Parse(a[0]));
      if (!SetHandleInformation(h, 1, 0)) return 200;              // the CLI must not inherit Core's pipe
      stage = 1; var core = new FileStream(new SafeFileHandle(h, true), FileAccess.ReadWrite, 1, false);
      stage = 2; var l = new Socket(AddressFamily.Unix, SocketType.Stream, ProtocolType.Unspecified);
      stage = 3; l.Bind(new UnixEndPoint(a[1])); stage = 4; l.Listen(4);
      var t = new Thread(() => { try { Serve(l, core); } catch (Exception e) { Console.Error.WriteLine("relay fault " + Code(e)); } }); t.IsBackground = true; t.Start();
      stage = 5; var p = new ProcessStartInfo(a[2], string.Join(" ", a, 3, a.Length - 3)) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true };
      p.EnvironmentVariables["ANTHROPIC_UNIX_SOCKET"] = a[1];
      using (var c = Process.Start(p)) {   // a detached relay has no console to share: it copies the output
        c.StandardInput.Close();
        c.OutputDataReceived += (o, d) => { if (d.Data != null) Console.Out.WriteLine(d.Data); };
        c.ErrorDataReceived += (o, d) => { if (d.Data != null) Console.Error.WriteLine(d.Data); };
        c.BeginOutputReadLine(); c.BeginErrorReadLine(); c.WaitForExit(); return c.ExitCode; }
    } catch (Exception e) { Console.Error.WriteLine("relay stage " + stage + " " + Code(e)); return 200 + stage; }
  }
  static string Code(Exception e) {
    var s = e as SocketException;
    return e.GetType().Name + " " + (s != null ? s.ErrorCode : Marshal.GetHRForException(e));
  }
  static void Serve(Socket l, FileStream core) { while (!Turn(l, core)) { } }
  // one connection; false when it closed without a byte, so an early probe does not use up the turn
  static bool Turn(Socket l, FileStream core) {
    using (var s = l.Accept()) using (var n = new NetworkStream(s)) {
      var buf = new byte[65536]; var m = new MemoryStream(); int need = -1, r;
      while ((need < 0 || m.Length < need) && (r = n.Read(buf, 0, buf.Length)) > 0) {
        m.Write(buf, 0, r);
        if (need < 0) { var head = Encoding.ASCII.GetString(m.GetBuffer(), 0, (int)m.Length); int i = head.IndexOf("\r\n\r\n");
          if (i >= 0) { need = i + 4; foreach (var x in head.Substring(0, i).Split('\n')) if (x.StartsWith("content-length:", StringComparison.OrdinalIgnoreCase)) need += int.Parse(x.Substring(15).Trim()); } }
      }
      if (m.Length == 0) return false;
      core.Write(m.GetBuffer(), 0, (int)m.Length); core.Flush();
      try { while ((r = core.Read(buf, 0, buf.Length)) > 0) n.Write(buf, 0, r); } catch (IOException) { }  // broken pipe = end of answer
      return true;
    }
  }
}
