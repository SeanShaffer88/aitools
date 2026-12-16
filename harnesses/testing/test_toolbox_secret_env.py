import ctypes
import os
from pathlib import Path
import sys
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/testing"))
from toolbox_secret_env import Credential, bindings_digest, clean_environment, read_windows_vault
from toolbox_secret_env import scoped_environment


class SecretPolicy(unittest.TestCase):
    def test_default_filters_secret_and_launcher_overrides(self):
        data = {"PATH": "ordinary", "GH_TOKEN": "sample-secret", "PYTHONPATH": "inject",
                "GIT_CONFIG_COUNT": "1", "JAVA_HOME": "build"}
        self.assertEqual(clean_environment(data), {"PATH": "ordinary", "JAVA_HOME": "build"})

    def test_binding_requires_exact_approval_and_workflow(self):
        bindings = {"SAMPLE_TOKEN": {"source": "env", "reference": "SAMPLE_TOKEN"}}
        env = {"SAMPLE_TOKEN": "dummy-value", "OTHER_TOKEN": "not forwarded", "PATH": "ordinary"}
        sha = "a" * 64
        approval = bindings_digest("sample", sha, bindings)
        self.assertEqual(scoped_environment("sample", sha, bindings, approval, env),
                         {"SAMPLE_TOKEN": "dummy-value", "PATH": "ordinary"})
        with self.assertRaises(ValueError):
            scoped_environment("different", sha, bindings, approval, env)
        with self.assertRaises(ValueError):
            scoped_environment("sample", "b" * 64, bindings, approval, env)
        with self.assertRaises(ValueError):
            scoped_environment("sample", sha, bindings, approval, {})

    def test_vault_scope_and_no_early_lookup(self):
        calls = []
        entry = {"SAMPLE_TOKEN": {"source": "windows-vault", "reference": "Toolbox/sample/test"}}
        sha = "a" * 64
        def lookup(name):
            calls.append(name)
            return "test-only"
        with self.assertRaises(ValueError):
            scoped_environment("sample", sha, entry, "0" * 64, {}, lookup)
        self.assertEqual(calls, [])
        self.assertEqual(scoped_environment("sample", sha, entry, bindings_digest("sample", sha, entry),
                                            {}, lookup), {"SAMPLE_TOKEN": "test-only"})
        self.assertEqual(calls, ["Toolbox/sample/test"])
        with self.assertRaises(ValueError):
            bindings_digest("outside", sha, entry)

    @unittest.skipUnless(sys.platform == "win32" and os.environ.get("TOOLBOX_TEST_WINDOWS_VAULT") == "1",
                         "opt in to a disposable, synthetic Windows vault entry")
    def test_real_windows_vault(self):
        target = "Toolbox/sample/test-" + uuid.uuid4().hex
        disposable = "synthetic-no-secret".encode("utf-16-le")
        buf = ctypes.create_string_buffer(disposable)
        item = Credential(type=1, target=target, size=len(disposable), blob=ctypes.addressof(buf),
                          persist=1, user="synthetic")
        dll = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        dll.CredWriteW.argtypes = (ctypes.POINTER(Credential), ctypes.c_uint32)
        dll.CredWriteW.restype = ctypes.c_int
        dll.CredDeleteW.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32)
        dll.CredDeleteW.restype = ctypes.c_int
        self.assertTrue(dll.CredWriteW(ctypes.byref(item), 0))
        try:
            self.assertEqual(read_windows_vault(target), "synthetic-no-secret")
        finally:
            self.assertTrue(dll.CredDeleteW(target, 1, 0))
        with self.assertRaises(ValueError):
            read_windows_vault(target)


if __name__ == "__main__":
    unittest.main()
