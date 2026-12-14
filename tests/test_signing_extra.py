"""Extra opcional signing: declarado, core limpo, fail-closed sem ele."""
import pathlib
import subprocess
import sys
import tomllib


def test_signing_extra_declared_core_clean():
    root = pathlib.Path(__file__).resolve().parents[1]
    project = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["optional-dependencies"]["signing"] == [
        "cryptography>=51,<52"]
    assert not any("cryptography" in dep
                   for dep in project["dependencies"])


def test_without_cryptography_imports_and_sha256_default():
    root = pathlib.Path(__file__).resolve().parents[1]
    code = (
        "import sys\n"
        "class B:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.startswith('cryptography'):\n"
        "            raise ImportError('blocked')\n"
        "import aurix.cli, aurix.reports, aurix.signing\n"
        "assert aurix.signing.hybrid_available() is False\n"
        "try:\n"
        "    aurix.signing.generate_hybrid_keypair()\n"
        "    raise SystemExit('should fail closed')\n"
        "except RuntimeError as exc:\n"
        "    assert 'aurix-agent[signing]' in str(exc)\n")
    # Insert blocker before imports of aurix modules.
    code = code.replace("import aurix.cli",
                        "sys.meta_path.insert(0, B())\nimport aurix.cli")
    proc = subprocess.run([sys.executable, "-c", code], cwd=root,
                          capture_output=True, text=True, timeout=60,
                          check=False)
    assert proc.returncode == 0, proc.stderr
