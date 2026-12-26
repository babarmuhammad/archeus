// Test only: the evidence for how the relay waits, run by hand (test_relay, ARCHEUS_SOCKET_CONTROL).
// A client closes within 0.4 ms of the other side beginning to receive, again and again, and the
// receives that never come back are counted: `plain` blocks in Receive, `poll` waits first.
using System;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

class SocketPath : EndPoint
{
    readonly byte[] path;
    public SocketPath(string name) { path = Encoding.UTF8.GetBytes(name); }
    public override AddressFamily AddressFamily { get { return AddressFamily.Unix; } }
    public override SocketAddress Serialize()
    {
        var address = new SocketAddress(AddressFamily.Unix, 110);
        for (int i = 0; i < path.Length; i++) address[2 + i] = path[i];
        return address;
    }
    public override EndPoint Create(SocketAddress address) { return this; }
}

static class Control
{
    static Socket New() { return new Socket(AddressFamily.Unix, SocketType.Stream, ProtocolType.Unspecified); }

    static void Main(string[] args)        // socket file, plain|poll, seconds
    {
        var listener = New();
        listener.Bind(new SocketPath(args[0]));
        listener.Listen(32);
        bool poll = args[1] == "poll";
        var random = new Random(1);
        int span = (int)(Stopwatch.Frequency * 4 / 10000), closes = 0, never = 0;
        var run = Stopwatch.StartNew();
        while (run.Elapsed.TotalSeconds < int.Parse(args[2]) && never < 20)
        {
            var client = New();
            client.Connect(new SocketPath(args[0]));
            var server = listener.Accept();
            var over = new ManualResetEvent(false);
            new Thread(() =>
            {
                try
                {
                    do { while (poll && !server.Poll(1000000, SelectMode.SelectRead)) { } }
                    while (server.Receive(new byte[100]) > 0);
                }
                catch (SocketException) { }
                catch (ObjectDisposedException) { }
                over.Set();
            }) { IsBackground = true }.Start();
            var spin = Stopwatch.StartNew();
            int until = random.Next(span);
            while (spin.ElapsedTicks < until) { }
            client.Close();
            closes++;
            if (over.WaitOne(2000)) server.Close();
            else never++;
        }
        Console.WriteLine(closes + " " + never);
    }
}
