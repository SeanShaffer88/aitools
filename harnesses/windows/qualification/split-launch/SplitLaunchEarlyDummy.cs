internal static class SplitLaunchEarlyDummy {
    // Fixed naturally exiting child; no UI, input, profile or filesystem access.
    static int Main(string[] args){return args.Length==0?0:2;}
}
