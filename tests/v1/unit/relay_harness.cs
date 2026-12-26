// Test only, compiled together with archeus/node/relay/relay.cs: the same code with standard
// input and output as the stream to Core. The child gets the error output instead, and
// is told the two handle values it must not have.
using System;
using System.Runtime.InteropServices;

static class Harness
{
    [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int which);
    [DllImport("kernel32.dll")] static extern bool SetStdHandle(int which, IntPtr handle);

    static int Main(string[] args)
    {
        IntPtr input = GetStdHandle(-10), output = GetStdHandle(-11);
        SetStdHandle(-10, GetStdHandle(-12));
        SetStdHandle(-11, GetStdHandle(-12));
        Environment.SetEnvironmentVariable("HARNESS_IN", input.ToInt64().ToString());
        Environment.SetEnvironmentVariable("HARNESS_OUT", output.ToInt64().ToString());
        var command = new string[args.Length - 1];
        Array.Copy(args, 1, command, 0, command.Length);
        int code = Relay.Run(input, output, args[0], command);
        return code;
    }
}
