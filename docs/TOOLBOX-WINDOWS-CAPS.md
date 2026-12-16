# Limit one Windows development command

Use PowerShell 7.4 or later, x64. Use only reviewed, benign executables and
arguments. Use a separate work directory with no other work in progress.
Provide a reviewed SHA-256 from your trusted copy of the program.

    $task = @{
        Executable = 'C:\Tools\Python\python.exe'
        ExecutableSha256 = '<reviewed 64-character SHA-256>'
        WorkDirectory = 'C:\Scratch\OwnedTest'
        ArgumentVector = @('-I', '-B', '-c', 'raise SystemExit(0)')
        WallSeconds = 10
        MemoryMiB = 256
        CpuPercent = 25
        ProcessCount = 2
    }
    $plan = & ./tools/testing/toolbox-windows-caps.ps1 @task | ConvertFrom-Json
    # Review the complete task, its sources, and its program before continuing.
    & ./tools/testing/toolbox-windows-caps.ps1 @task -ApproveSha256 $plan.plan_sha256

The preview does not run a program. Approval binds the executable, its SHA-256,
working directory, argument array, limits, and both launcher files. The run
checks the executable again under a read-only handle before it starts the
process. Windows starts the process suspended. If assignment to the Job Object
fails, the launcher does not resume the process. The process starts without
inherited handles or caller variables. It gets only SystemRoot and WINDIR.

The Job Object restricts aggregate committed memory, simultaneous processes,
and CPU scheduling rate. The CPU percentage is relative to an enclosing
job's quota when applicable. The launcher waits up to the specified wall
time for the first process. It terminates remaining job members on exit
or timeout. It discards child output; the JSON result does not list arguments
or environment values. Exit codes: 0 passed or planned, 1 child failed,
2 refused, and 124 timed out. Child exit codes are separate JSON values.

This is not a security sandbox. It does not prevent file writes, network
access, registry changes, or access to other OS services. It does not set
disk limits or measure elapsed CPU cycles. It does not undo program
effects. Use a disposable sandbox for isolation. Review the full program,
its arguments, its input files, and its dependencies before each approval.
Do not use this launcher for untrusted code or pass credentials in arguments.

The synthetic native proof uses a supplied pinned Python executable. It
checks preview and stale approval behavior, exact argument bytes, omission
of caller environment variables, a harmless allocation refused by the
memory cap, and a sleeping descendant terminated by the wall limit.
Windows accepted the CPU limit in this test. The test does not benchmark
CPU rate. Do not run with a repository or real project as its work scope.

    ./harnesses/testing/test_toolbox_windows_caps.ps1 -Python C:\Tools\Python\python.exe

API reference: [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
and [CPU rate limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_cpu_rate_control_information).
