"""Extra opcional `signing` (cryptography) sem quebrar install base.

Problema: assinatura hibrida depende de cryptography com ML-DSA, mas
pyproject nao declarava a dependencia em lugar nenhum -- quem instala
o pacote nao descobre como habilitar, e a versao testada (51.0.1 no
ambiente) nao estava registrada. Braco: extra opcional
signing = ["cryptography>=51,<52"] (faixa ancorada na versao
verificada localmente; sem download nao se afirma suporte de versoes
nao testadas), core dependencies intactas, erro fail-closed aponta o
extra, README documenta o fluxo CLI.

Gate fixado ANTES de implementar/rodar (2026-12-14): PASSOU iff
extra signing existe com cryptography>=51,<52 AND dependencies core
sem cryptography AND versao instalada satisfaz a faixa e
hybrid_available() AND subprocesso com cryptography bloqueada importa
aurix.cli/reports/signing, hybrid_available()=False, gerar keypair
levanta RuntimeError citando aurix-agent[signing] AND report default
sha256 escreve/verifica valid nesse subprocesso sem cryptography.
Miss=FALHOU; opt-in.
"""
from __future__ import annotations

import importlib.metadata
import json
import pathlib
import subprocess
import sys
import tomllib
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
THRESHOLDS = {
    "gate": "extra signing cryptography>=51,<52 AND core sem "
            "cryptography AND instalada satisfaz+hybrid_available "
            "AND sem cryptography: imports ok, fail-closed citando "
            "extra, sha256 default valid",
    "fixed_before_running": "2026-12-14"}
BLOCKED = """
import sys
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name == "cryptography" or name.startswith("cryptography."):
            raise ImportError("blocked for test")
        return None
sys.meta_path.insert(0, _Block())
for mod in [m for m in sys.modules if m.startswith("cryptography")]:
    del sys.modules[mod]
import tempfile, pathlib
import aurix.cli, aurix.reports, aurix.signing
from aurix.orchestrator import TaskResult
out = {"hybrid_available": aurix.signing.hybrid_available()}
try:
    aurix.signing.generate_hybrid_keypair()
    out["error"] = None
except RuntimeError as exc:
    out["error"] = str(exc)
with tempfile.TemporaryDirectory() as tmp:
    aurix.reports.write_run_report(
        tmp, "run.json", task="t",
        result=TaskResult("completed", "ok", 1, []), provider="Fake")
    out["sha256_valid"] = aurix.reports.verify_run_report(
        tmp, "run.json")["valid"]
print(__import__("json").dumps(out))
"""


def main():
    root = pathlib.Path(__file__).resolve().parents[1]
    project = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extra = project.get("optional-dependencies", {}).get("signing", [])
    core = project["dependencies"]
    installed = importlib.metadata.version("cryptography")
    major = int(installed.split(".")[0])
    from aurix.signing import hybrid_available

    proc = subprocess.run([sys.executable, "-c", BLOCKED], cwd=root,
                          capture_output=True, text=True, timeout=60,
                          check=False)
    blocked = json.loads(proc.stdout.strip().splitlines()[-1]) \
        if proc.returncode == 0 else {}
    checks = {
        "extra_declared": extra == ["cryptography>=51,<52"],
        "core_without_cryptography":
            not any("cryptography" in dep for dep in core),
        "installed_satisfies": 51 <= major < 52 and hybrid_available(),
        "blocked_imports_ok": proc.returncode == 0,
        "blocked_fail_closed_cites_extra":
            blocked.get("hybrid_available") is False
            and "aurix-agent[signing]" in (blocked.get("error") or ""),
        "blocked_sha256_default_valid":
            blocked.get("sha256_valid") is True,
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {
        "experiment": "signing-optional-extra",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS, "checks": checks, "verdict": verdict,
        "numbers": {"extra": extra, "core_dependencies": core,
                    "installed_cryptography": installed,
                    "blocked": blocked},
        "limit": "faixa ancorada na versao testada localmente; "
                 "versoes fora dela nao afirmadas sem teste"}
    out = (pathlib.Path(__file__).parent
           / "results-signing-extra-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["numbers"]), checks, verdict)


if __name__ == "__main__":
    main()
