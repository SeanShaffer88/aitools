import platform
import sys

def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--version" in args:
        print("win11-py-app 0.1.0 (win-x64)")
        return 0
    print(f"Hello Windows 11 x64 Python ({platform.machine()})")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
