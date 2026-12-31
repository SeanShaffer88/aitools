#!/usr/bin/env python3
"""Compare two explicitly selected ripgrep-compatible Linux executables."""
import argparse
import ctypes as C
import gzip
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixture(root):
    """Use only deterministic artificial files in a new temporary directory."""
    (root / '.git').mkdir()
    (root / '.gitignore').write_text('ignored/\n*.skip\n')
    (root / 'ignored').mkdir()
    files = {
        'ignored/sample.txt': b'NEEDLE hit ignored\n', '.hidden.txt': b'NEEDLE hit hidden\n',
        'no.skip': b'NEEDLE hit skip\n', 'binary.bin': b'\0\0NEEDLE binary\0',
        'simple.txt': 'NEEDLE one\nsecond line\nneedle three\nNEEDLE four\ncafé\n'.encode(),
        'crlf.txt': b'NEEDLE crlf\r\nother\r\n', 'two words.txt': b'NEEDLE literal\n',
        'multi.txt': b'start\nend\n', 'compressed.gz': gzip.compress(b'NEEDLE zipped\n', mtime=0),
    }
    for name, content in files.items():
        (root / name).write_bytes(content)
    for d in range(16):
        folder = root / f'src{d:02}'
        folder.mkdir()
        for f in range(64):
            lines = [f'fn calculate_{d}_{f}_{i}() {{ let value = {i*f+d}; /* synthetic only */ }}\n'
                     for i in range(256)]
            if f % 7 == 0:
                lines[42] = '// NEEDLE rare_match\n'
            if f % 5 == 0:
                lines[77] = '// TODO common_match\n'
            (folder / f'unit{f:03}.rs').write_text(''.join(lines), encoding='utf-8')


def network_filter():
    """Export a seccomp rule set denying network socket creation and connections."""
    lib = C.CDLL('libseccomp.so.2')
    lib.seccomp_init.argtypes = [C.c_uint32]
    lib.seccomp_init.restype = C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [C.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = C.c_int
    lib.seccomp_rule_add.argtypes = [C.c_void_p, C.c_uint32, C.c_int, C.c_uint]
    lib.seccomp_rule_add.restype = C.c_int
    lib.seccomp_export_bpf.argtypes = [C.c_void_p, C.c_int]
    lib.seccomp_export_bpf.restype = C.c_int
    lib.seccomp_release.argtypes = [C.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)
    if not ctx:
        raise RuntimeError('Cannot initialize network restriction')
    fd = os.memfd_create('deny-network')
    try:
        for name in (b'socket', b'connect', b'bind', b'listen', b'accept', b'accept4'):
            nr = lib.seccomp_syscall_resolve_name(name)
            if nr < 0 or lib.seccomp_rule_add(ctx, 0x00050000 | 1, nr, 0) != 0:
                raise RuntimeError('Cannot restrict ' + name.decode())
        if lib.seccomp_export_bpf(ctx, fd) != 0:
            raise RuntimeError('Cannot export network restriction')
    except BaseException:
        os.close(fd)
        raise
    finally:
        lib.seccomp_release(ctx)
    return fd


def json_matches(output):
    matches = []
    for line in output.splitlines():
        event = json.loads(line)
        if event['type'] == 'match':
            d = event['data']
            matches.append((d['path']['text'], d['line_number'], d['lines']['text'],
                            tuple((s['start'], s['end'], s['match'].get('text')) for s in d['submatches'])))
    return sorted(matches)


CASES = [
    ('keyword', ['--json', 'NEEDLE', '.'], 'json'),
    ('case insensitive', ['--json', '-i', 'needle', '.'], 'json'),
    ('literal', ['--json', '-F', 'NEEDLE', '.'], 'json'),
    ('unicode', ['--json', 'café', '.'], 'json'),
    ('lookahead', ['--json', '-P', 'NEE(?=DLE)', '.'], 'json'),
    ('globs', ['--json', '-g', '*.rs', '-g', '!src00/**', 'NEEDLE', '.'], 'json'),
    ('hidden and ignored', ['--json', '-uu', 'NEEDLE', '.'], 'json'),
    ('files', ['--files', '.'], 'lines'),
    ('counts', ['-c', 'NEEDLE', '.'], 'lines'),
    ('context', ['-n', '-H', '-C', '1', 'NEEDLE', 'simple.txt'], 'lines'),
    ('multiline', ['--json', '-U', 'start\nend', 'multi.txt'], 'json'),
    ('compressed', ['--json', '-z', 'NEEDLE', 'compressed.gz'], 'json'),
    ('no-match', ['--json', 'UNFINDABLE_TOKEN', '.'], 'json'),
    ('invalid regex', ['[', '.'], 'error'),
]


def normalize(result, mode):
    if mode == 'json':
        return json_matches(result.stdout)
    if mode == 'lines':
        return sorted(result.stdout.splitlines())
    return []


def require_benchmark_reference(label, exit_code, rows):
    # The generated fixture has exactly 16 directories and 10 rare or 13 common
    # matches per directory; an empty/failing reference must never time as success.
    expected_exit, expected_count = {'rare': (0, 160), 'missing': (1, 0), 'common': (0, 208)}[label]
    if exit_code != expected_exit or len(rows) != expected_count:
        raise RuntimeError(label + ' reference result does not match the synthetic fixture; no timing conclusion')


def evaluate(args, data, fd, hashes):
    base = ['bwrap', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
            '--die-with-parent', '--ro-bind', '/usr', '/usr', '--ro-bind', '/bin', '/bin',
            '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64', '--dev', '/dev',
            '--proc', '/proc', '--tmpfs', '/tmp', '--dir', '/tool',
            '--ro-bind', str(args.baseline), '/tool/baseline', '--ro-bind', str(args.candidate), '/tool/candidate',
            '--ro-bind', str(data), '/data', '--chdir', '/data', '--clearenv',
            '--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'HOME', '/tmp',
            '--seccomp', str(fd)]

    def run(command):
        os.lseek(fd, 0, 0)
        return subprocess.run(base + command, pass_fds=(fd,), capture_output=True, timeout=15)

    probe = run(['/usr/bin/python3', '-c',
                 'import os,socket\nif os.path.exists("/home"): raise RuntimeError("home visible")\n'
                 'try: socket.socket(); raise AssertionError("network allowed")\n'
                 'except PermissionError: print("isolated")'])
    if probe.returncode != 0 or probe.stdout.strip() != b'isolated':
        raise RuntimeError('Isolation probe failed; no candidate run: ' + probe.stderr.decode(errors='replace'))
    versions = {}
    for tool in ('baseline', 'candidate'):
        result = run(['/tool/' + tool, '--version'])
        if result.returncode != 0 or not result.stdout.strip():
            raise RuntimeError(tool + ' version check failed; no search tests')
        versions[tool] = result.stdout.decode(errors='replace').splitlines()[0]

    cases = []
    for label, command, mode in CASES:
        try:
            a = run(['/tool/baseline'] + command)
            b = run(['/tool/candidate'] + command)
            av, bv = normalize(a, mode), normalize(b, mode)
            expected = 2 if mode == 'error' else 1 if label == 'no-match' else 0
            same = a.returncode == b.returncode == expected and av == bv
            if expected == 0 and not av:
                same = False  # Do not pass a positive case with no matching evidence.
            row = dict(case=label, passed=same, baseline_exit=a.returncode, candidate_exit=b.returncode,
                       baseline_results=len(av), candidate_results=len(bv))
            if not same:
                row['baseline_only'] = repr(next(iter(set(av)-set(bv)), None))[:300]
                row['candidate_only'] = repr(next(iter(set(bv)-set(av)), None))[:300]
        except (ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            row = dict(case=label, passed=False, error=str(exc))
        cases.append(row)
        print(json.dumps(row, ensure_ascii=False))

    benchmarks = []
    if all(row['passed'] for row in cases):
        for label, pattern in [('rare', 'rare_match'), ('missing', 'UNFINDABLE_TOKEN'), ('common', 'common_match')]:
            command = ['--json', '-g', '*.rs', pattern, '.']
            expected = run(['/tool/baseline'] + command)
            expected_rows = json_matches(expected.stdout)
            require_benchmark_reference(label, expected.returncode, expected_rows)
            timings = {k: [] for k in ('baseline', 'candidate')}
            for i in range(args.runs):
                order = list(timings) if i % 2 == 0 else list(reversed(timings))
                for tool in order:
                    start = time.perf_counter()
                    result = run(['/tool/' + tool] + command)
                    elapsed = (time.perf_counter() - start) * 1000
                    if result.returncode != expected.returncode or json_matches(result.stdout) != expected_rows:
                        raise RuntimeError(label + ' benchmark output differs; no timing conclusion')
                    timings[tool].append(round(elapsed, 3))
            row = dict(workload=label, matches=len(expected_rows), runs_ms=timings,
                       median_ms={k: round(statistics.median(v), 3) for k, v in timings.items()})
            benchmarks.append(row)
            print(json.dumps(row))
    return dict(versions=versions, binary_sha256=hashes, files=sum(p.is_file() for p in data.rglob('*')),
                bytes=sum(p.stat().st_size for p in data.rglob('*') if p.is_file()), cases=cases, benchmarks=benchmarks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ('baseline', 'candidate'):
        parser.add_argument('--' + label, required=True, type=Path)
        parser.add_argument('--' + label + '-sha256', required=True)
    parser.add_argument('--report', required=True, type=Path, help='New JSON output; must not exist')
    parser.add_argument('--runs', type=int, default=7, choices=range(1, 10))
    args = parser.parse_args()
    if args.report.exists():
        parser.error('report already exists')
    hashes = {}
    for label in ('baseline', 'candidate'):
        path = getattr(args, label).resolve(strict=True)
        if not path.is_file() or not os.access(path, os.X_OK):
            parser.error(label + ' must be an executable regular file')
        actual = digest(path)
        if actual.lower() != getattr(args, label + '_sha256').lower():
            parser.error(label + ' hash mismatch')
        setattr(args, label, path)
        hashes[label] = actual
    with tempfile.TemporaryDirectory(prefix='search-cli-parity-') as temp:
        root = Path(temp)
        fixture(root)
        fd = network_filter()
        try:
            report = evaluate(args, root, fd, hashes)
        finally:
            os.close(fd)
        if any(digest(getattr(args, k)) != v for k, v in hashes.items()):
            raise RuntimeError('Executable changed during test')
        with args.report.open('x', encoding='utf-8') as out:
            json.dump(report, out, indent=2)
            out.write('\n')
    return 0 if all(c['passed'] for c in report['cases']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
