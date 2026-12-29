// The relay beside the CLI (P20-18). The CLI speaks HTTP to a socket file; Core holds the other
// end of one pipe. Each connection is one stream of the frames in archeus/node/pipe_channel.py.
//
//   relay.exe <pipe handle> <socket file> <program> [argument ...]
//
// Ends with the program's exit code, or 250 when it could not run it. It logs no byte of a
// request or an answer. A connection is set to reset when it closes, however it closes (this
// program dying included): only an answer Core ended whole is closed in the ordinary way, so
// that a cut answer, which may announce no length, never reads as a complete one.
// The compiler is the one that comes with Windows: C# 5.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

class SocketFile : EndPoint
{
    readonly byte[] path;

    public SocketFile(string name)
    {
        path = Encoding.UTF8.GetBytes(name);
        if (path.Length > 107) throw new ArgumentException("the socket path is too long");
    }

    public override AddressFamily AddressFamily { get { return AddressFamily.Unix; } }

    public override SocketAddress Serialize()
    {
        var address = new SocketAddress(AddressFamily.Unix, 110);
        for (int i = 0; i < path.Length; i++) address[2 + i] = path[i];
        return address;
    }

    public override EndPoint Create(SocketAddress address) { return this; }
}

static class Relay
{
    const byte Open = 1, Data = 2, End = 3, Reset = 4;
    const int MaxFrame = 64 * 1024;
    const int Streams = 8;              // as pipe_transport.MAX_STREAMS
    const int Connections = 32;         // accepted at once; the rest wait in the backlog
    const int Pending = 8 << 20;        // of one answer, held for a CLI that is not reading it
    const int Look = 1000 * 1000;       // microseconds one wait for the CLI's bytes lasts

    [DllImport("kernel32.dll")] static extern bool SetHandleInformation(IntPtr h, uint mask, uint flags);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int which);
    [DllImport("kernel32.dll")]
    static extern bool PeekNamedPipe(IntPtr h, IntPtr buffer, int size, IntPtr read, out int there, IntPtr left);

    static IntPtr input, output;
    static FileStream reading, sending;
    static readonly object writing = new object();      // a frame goes out whole, and ids in order
    static readonly object table = new object();        // taken after writing, never before it
    static readonly Dictionary<uint, Connection> open = new Dictionary<uint, Connection>();
    static uint last;
    static int connections;
    static volatile bool over;                          // the pipe has ended

    static int Main(string[] args)
    {
        long handle;
        if (args.Length < 3 || !long.TryParse(args[0], out handle)) return Fail("arguments");
        for (int which = -12; which <= -10; which++)        // the CLI is given those
            if (GetStdHandle(which) == new IntPtr(handle)) return Fail("handle");
        var command = new string[args.Length - 2];
        Array.Copy(args, 2, command, 0, command.Length);
        return Run(new IntPtr(handle), new IntPtr(handle), args[1], command);
    }

    // fromCore and toCore are the same handle for a pipe; two for the test's standard streams.
    internal static int Run(IntPtr fromCore, IntPtr toCore, string path, string[] command)
    {
        // the system would look for a bare name, and run a batch file through cmd.exe, where an
        // argument can carry a second command
        string program = command[0];
        if (program.Length < 4 || program[1] != ':' || (program[2] != '\\' && program[2] != '/')
            || !program.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
            return Fail("program");
        input = fromCore;
        output = toCore;
        string stage = "handle";
        try
        {
            // before anything is started: the CLI must not hold Core's pipe
            if (!SetHandleInformation(input, 1, 0) || !SetHandleInformation(output, 1, 0))
                return Fail(stage);
            reading = new FileStream(new SafeFileHandle(input, false), FileAccess.Read, 1);
            sending = new FileStream(new SafeFileHandle(output, false), FileAccess.Write, 1);
            stage = "socket";
            var listener = new Socket(AddressFamily.Unix, SocketType.Stream, ProtocolType.Unspecified);
            SetHandleInformation(listener.Handle, 1, 0);
            listener.Bind(new SocketFile(path));
            listener.Listen(Connections);
            Start(() => Accept(listener));
            Start(FromCore);
            stage = "start";
            var arguments = new StringBuilder();
            for (int i = 1; i < command.Length; i++) arguments.Append(Quote(command[i])).Append(' ');
            var start = new ProcessStartInfo(program, arguments.ToString()) { UseShellExecute = false };
            // inherited as it is: ProcessStartInfo's own list throws on Path beside PATH
            Environment.SetEnvironmentVariable("ANTHROPIC_UNIX_SOCKET", path);
            using (var child = Process.Start(start))
            {
                child.WaitForExit();            // ending resets what is still open
                return child.ExitCode;
            }
        }
        catch (Exception e) { return Fail(stage + " " + e.GetType().Name); }
    }

    static int Fail(string what)
    {
        Console.Error.WriteLine("relay failed: " + what);
        return 250;
    }

    // one argument as the C runtime splits a command line
    static string Quote(string s)
    {
        if (s.Length > 0 && s.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0) return s;
        var quoted = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in s)
        {
            if (c == '\\') { slashes++; continue; }
            quoted.Append('\\', c == '"' ? slashes * 2 + 1 : slashes).Append(c);
            slashes = 0;
        }
        return quoted.Append('\\', slashes * 2).Append('"').ToString();
    }

    static void Start(ThreadStart work)
    {
        new Thread(work) { IsBackground = true }.Start();
    }

    // ── the pipe ──

    static bool Send(byte kind, uint id, byte[] payload, int size)
    {
        var frame = new byte[9 + size];
        frame[0] = kind;
        for (int i = 0; i < 4; i++)
        {
            frame[1 + i] = (byte)(id >> (24 - 8 * i));
            frame[5 + i] = (byte)(size >> (24 - 8 * i));
        }
        if (size > 0) Buffer.BlockCopy(payload, 0, frame, 9, size);
        lock (writing)
        {
            if (over) return false;
            try
            {
                sending.Write(frame, 0, frame.Length);
                return true;
            }
            catch (IOException) { }
        }
        PipeEnded();
        return false;
    }

    // Exactly n bytes, or false when the pipe ended. The handle is synchronous, where a read that
    // waits would hold back every write: so it looks first, and reads only what is there.
    static bool Read(byte[] to, int n, Stopwatch quiet)
    {
        for (int at = 0; at < n; )
        {
            int there;
            if (over || !PeekNamedPipe(input, IntPtr.Zero, 0, IntPtr.Zero, out there, IntPtr.Zero))
                return false;
            if (there == 0)
            {
                // spins briefly inside a burst; a sleep is up to one tick of the system timer
                Thread.Sleep(quiet.ElapsedMilliseconds < 2 ? 0 : 1);
                continue;
            }
            int done = reading.Read(to, at, Math.Min(there, n - at));
            if (done == 0) return false;
            at += done;
            quiet.Restart();
        }
        return true;
    }

    static uint Number(byte[] b, int at)
    {
        return (uint)(b[at] << 24 | b[at + 1] << 16 | b[at + 2] << 8 | b[at + 3]);
    }

    static void FromCore()
    {
        var head = new byte[9];
        var quiet = Stopwatch.StartNew();
        try
        {
            while (Read(head, 9, quiet))
            {
                byte kind = head[0];
                uint id = Number(head, 1), size = Number(head, 5);
                if (kind == Data ? size == 0 || size > MaxFrame : size != 0 || (kind != End && kind != Reset))
                    break;
                var payload = new byte[size];
                if (size > 0 && !Read(payload, (int)size, quiet)) break;
                Connection connection;
                lock (table)
                {
                    if (id == 0 || id > last) break;
                    if (!open.TryGetValue(id, out connection)) continue;
                    if (kind != Data)           // Core's last frame of a stream: its place is free
                    {
                        open.Remove(id);
                        Monitor.PulseAll(table);
                    }
                }
                if (kind == Data) connection.Take(payload);
                else if (kind == End) connection.Whole();
                else connection.Cut();
            }
        }
        catch (IOException) { }
        finally { PipeEnded(); }
    }

    // The connections are cut first: a write may be waiting on a Core that no longer reads.
    static void PipeEnded()
    {
        List<Connection> cut;
        lock (table)
        {
            if (over) return;
            over = true;
            cut = new List<Connection>(open.Values);
            open.Clear();
            Monitor.PulseAll(table);
        }
        foreach (var connection in cut) connection.Cut();
        lock (writing)
        {
            CloseHandle(input);                 // Core learns of it here
            if (output != input) CloseHandle(output);
        }
    }

    // ── the CLI's side ──

    static void Accept(Socket listener)
    {
        while (true)
        {
            lock (table)
                while (connections >= Connections) Monitor.Wait(table);
            Socket socket = null;
            try
            {
                socket = listener.Accept();
                socket.LingerState = new LingerOption(true, 0);
            }
            catch (SocketException)             // one that was gone before it was taken
            {
                if (socket != null) socket.Close();
                Thread.Sleep(10);
                continue;
            }
            lock (table) connections++;
            var connection = new Connection(socket);
            Start(connection.FromCli);
        }
    }

    class Connection
    {
        readonly Socket socket;
        readonly Queue<byte[]> queue = new Queue<byte[]>();
        readonly ManualResetEvent silent = new ManualResetEvent(false);    // the CLI sends no more
        int pending;
        uint id;
        bool whole, cut;

        public Connection(Socket accepted) { socket = accepted; }

        public void FromCli()
        {
            var buffer = new byte[MaxFrame];
            try
            {
                int n;
                while (true)
                {
                    // never a read that simply blocks: on a socket file one now and then misses
                    // that the CLI closed, and its place would be lost. Waiting anew finds it.
                    while (!socket.Poll(Look, SelectMode.SelectRead)) { }
                    if ((n = socket.Receive(buffer)) <= 0) break;
                    if (!(id != 0 || Opened()) || !Send(Data, id, buffer, n)) break;
                }
                if (n == 0 && id != 0) Send(End, id, null, 0);
            }
            catch (SocketException) { Fail(); }
            catch (ObjectDisposedException) { }         // closed here, and Core was told why
            finally
            {
                silent.Set();
                if (id == 0) Close();                   // no request, so nothing will answer
            }
        }

        // the stream starts with its first byte, and waits while the wire has no place.
        // A request the CLI gives up while it waits still goes to Core: on a socket file a close
        // looks like a half-close (both hang up, neither has an error) until something is written
        // to it, and nothing but Core's answer may be.
        bool Opened()
        {
            while (true)
            {
                lock (writing)                          // the OPENs go out in the order of the ids
                {
                    bool free;
                    lock (table)
                    {
                        if (over) return false;
                        free = open.Count < Streams;
                        if (free) open[id = ++last] = this;
                    }
                    if (free)
                    {
                        Start(ToCli);
                        return Send(Open, id, null, 0);
                    }
                }
                lock (table)
                    while (!over && open.Count >= Streams) Monitor.Wait(table);
            }
        }

        public void Take(byte[] data)
        {
            lock (queue)
            {
                if (cut) return;
                if (pending + data.Length <= Pending)
                {
                    queue.Enqueue(data);
                    pending += data.Length;
                    Monitor.Pulse(queue);
                    return;
                }
            }
            Cut();                                      // its own thread tells Core
        }

        public void Whole() { lock (queue) { whole = true; Monitor.Pulse(queue); } }

        public void Cut()
        {
            lock (queue)
            {
                if (cut) return;
                cut = true;
                queue.Clear();
                Monitor.Pulse(queue);
            }
            Close();                                    // a reset; also ends a blocked send
        }

        void Fail()
        {
            Cut();                              // first: the send may have to wait its turn
            if (id != 0) Send(Reset, id, null, 0);
        }

        void ToCli()
        {
            try
            {
                while (true)
                {
                    byte[] data;
                    lock (queue)
                    {
                        while (queue.Count == 0 && !whole && !cut) Monitor.Wait(queue);
                        if (cut) break;
                        data = queue.Count == 0 ? null : queue.Dequeue();
                    }
                    if (data == null)
                    {
                        socket.LingerState = new LingerOption(false, 0);
                        socket.Shutdown(SocketShutdown.Send);
                        silent.WaitOne(5000);           // closing under unread bytes would reset
                        Close();
                        return;
                    }
                    socket.Send(data);                  // blocks until all of it is taken
                    lock (queue) pending -= data.Length;
                }
            }
            catch (SocketException) { }
            catch (ObjectDisposedException) { }
            Fail();                                     // the answer did not arrive whole
        }

        int closed;

        void Close()
        {
            if (Interlocked.Exchange(ref closed, 1) != 0) return;
            socket.Close();
            lock (table)
            {
                connections--;
                Monitor.PulseAll(table);
            }
        }
    }
}
