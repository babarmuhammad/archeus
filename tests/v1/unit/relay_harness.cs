// Test only, compiled together with archeus/node/relay/relay.cs: the same code with standard
// input and output as the stream to Core. The child gets the error output instead, and
// is told the two handle values it must not have.
using System;
using System.Runtime.InteropServices;

static class Harness
{
    [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int which);
    [DllImport("kernel32.dll")] static extern bool SetStdHandle(int which, IntPtr handle);

    [DllImport("kernelbase.dll")] static extern bool CompareObjectHandles(IntPtr a, IntPtr b);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    static int Main(string[] args)
    {
        IntPtr input = GetStdHandle(-10), output = GetStdHandle(-11);
        // .NET starts with a second, inheritable handle of standard output, which would keep Core
        // from seeing the pipe end and reach the child. The product's pipe is no standard handle.
        for (int value = 4; value < 0x10000; value += 4)
        {
            IntPtr other = new IntPtr(value);
            if (other != output && CompareObjectHandles(other, output)) CloseHandle(other);
        }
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
