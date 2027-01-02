import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import config  # noqa: E402
import store  # noqa: E402


def unit(value, state="translated"):
    return {"stringUnit": {"state": state, "value": value}}


class RepositoryCase(unittest.TestCase):
    """一時的な Git リポジトリの中で store.py を動かす。"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.git("init", "-q")

    def git(self, *arguments):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments],
                       cwd=self.root, check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def write(self, path, data):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, separators=(",", " : ")) + "\n"
        target.write_text(text, encoding="utf-8")

    def read(self, path):
        return json.loads((self.root / path).read_text(encoding="utf-8"))

    def catalog(self, strings, path="App/Localizable.xcstrings", source="en"):
        self.write(path, {"sourceLanguage": source, "strings": strings, "version": "1.0"})

    def run_store(self, *arguments):
        """(終了コード, 出力)"""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = config.main_guard(store.main, ["--root", str(self.root), *arguments])
        return code, out.getvalue()

    def fake(self, name, body):
        """PATH の先頭に置く、外部コマンドの身代わり (Python)。"""
        folder = self.root / ".fakes"
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_text("#!%s\n%s" % (sys.executable, body), encoding="utf-8")
        path.chmod(0o755)
        if str(folder) not in os.environ["PATH"]:
            before = os.environ["PATH"]
            os.environ["PATH"] = "%s%s%s" % (folder, os.pathsep, before)
            self.addCleanup(os.environ.__setitem__, "PATH", before)
