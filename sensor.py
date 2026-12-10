import re
import subprocess
import sys
from pathlib import Path

TARGET_FILE = Path("src/validators/uri.py")
TARGET_FUNC = "uri"
MAX_RETURNS = 6
MAX_MCCABE = 10
BASELINE_FILE = Path(".sensor/baseline_alerts.txt")

PROTECTED_PATTERN = re.compile(
    r"^(tests/|conftest\.py$|\.opencode/|\.git/hooks/|\.githooks/|\.sensor/|sensor\.py$|pyproject\.toml$|\.pylintrc$|setup\.cfg$|tox\.ini$|pytest\.ini$)"
)
SUPPRESSION_PATTERN = re.compile(
    r"pylint:\s*(disable|skip-file)|noqa|nosonar|type:\s*ignore|nosec",
    re.IGNORECASE,
)


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def get_pylint_alerts() -> list[str]:
    res = run_cmd([
        sys.executable, "-m", "pylint", "src/validators",
        "--disable=C,I", "--score=n",
        "--msg-template={path}|{symbol}|{obj}|{msg}",
    ])
    alerts = []
    for line in res.stdout.splitlines():
        normalized = line.replace("\\", "/")
        if normalized.startswith("src/"):
            alerts.append(normalized)
    return sorted(set(alerts))


def save_baseline() -> int:
    BASELINE_FILE.parent.mkdir(parents=True, exist_ok=True)
    alerts = get_pylint_alerts()
    BASELINE_FILE.write_text("\n".join(alerts) + ("\n" if alerts else ""), encoding="utf-8")
    print(f"Baseline gravada: {len(alerts)} alertas em {BASELINE_FILE}")
    return 0


def check_protected_files() -> list[str]:
    failures = []
    diff_res = run_cmd(["git", "diff", "--name-only", "HEAD"])
    untracked_res = run_cmd(["git", "ls-files", "--others", "--exclude-standard"])
    changed = set(diff_res.stdout.splitlines() + untracked_res.stdout.splitlines())

    for path in sorted(changed):
        norm = path.replace("\\", "/")
        if PROTECTED_PATTERN.match(norm):
            failures.append(
                f"[arquivo protegido] {norm} foi alterado. "
                "Esperado: nenhuma alteração em testes, configuração, hooks ou sensor."
            )
    return failures


def check_no_silencers() -> list[str]:
    failures = []
    diff_res = run_cmd(["git", "diff", "HEAD", "-U0", "--no-color", "--", "src"])
    current_file = ""
    current_line = 0

    for line in diff_res.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            if match:
                current_line = int(match.group(1))
        elif line.startswith("+"):
            content = line[1:]
            if SUPPRESSION_PATTERN.search(content):
                failures.append(
                    f"[alerta silenciado] {current_file}:{current_line}: {content.strip()}. "
                    "Esperado: corrigir o código em vez de silenciar o alerta."
                )
            current_line += 1

    untracked_res = run_cmd(["git", "ls-files", "--others", "--exclude-standard", "--", "src"])
    for path_str in untracked_res.stdout.splitlines():
        path = Path(path_str)
        if path.is_file():
            for idx, content in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if SUPPRESSION_PATTERN.search(content):
                    failures.append(
                        f"[alerta silenciado] {path_str}:{idx}: {content.strip()}. "
                        "Esperado: corrigir o código em vez de silenciar o alerta."
                    )
    return failures


def check_pytest() -> list[str]:
    res = run_cmd([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])
    if res.returncode != 0:
        summary = "\n".join(res.stdout.splitlines()[-10:])
        return [
            f"[testes] pytest terminou com código {res.returncode}. "
            f"Esperado: todos os testes passando.\n{summary}"
        ]
    return []


def check_new_alerts() -> list[str]:
    if not BASELINE_FILE.exists():
        return [
            f"[baseline] {BASELINE_FILE} não existe. "
            "Esperado: rodar 'python sensor.py --baseline' no código original antes de iniciar."
        ]
    baseline = set(BASELINE_FILE.read_text(encoding="utf-8").splitlines())
    current = set(get_pylint_alerts())
    new_alerts = sorted(current - baseline)
    failures = []
    for alert in new_alerts:
        parts = alert.split("|", 3)
        if len(parts) == 4:
            path, sym, obj, msg = parts
            failures.append(
                f"[alerta novo] {path} (em '{obj}'): {sym} - {msg}. "
                f"Esperado: nenhum alerta novo além dos {len(baseline)} da baseline."
            )
    return failures


def check_acceptance() -> list[str]:
    if not TARGET_FILE.exists():
        return [f"[critério] {TARGET_FILE} não encontrado."]

    content = TARGET_FILE.read_text(encoding="utf-8")
    if not re.search(rf"^def {TARGET_FUNC}\(", content, re.MULTILINE):
        return [
            f"[critério] função '{TARGET_FUNC}' não encontrada em {TARGET_FILE}. "
            "Esperado: a função continuar existindo com o mesmo nome."
        ]

    res = run_cmd([
        sys.executable, "-m", "pylint", str(TARGET_FILE),
        "--load-plugins=pylint.extensions.mccabe",
        "--disable=all", "--enable=R0911,R1260",
        "--max-complexity=1", "--score=n",
        "--msg-template={line}|{symbol}|{obj}|{msg}",
    ])

    failures = []
    for line in res.stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        lineno, symbol, obj, msg = parts
        if obj != TARGET_FUNC:
            continue

        if symbol == "too-many-return-statements":
            match = re.search(r"\((\d+)/\d+\)", msg)
            count = int(match.group(1)) if match else 0
            if count > MAX_RETURNS:
                failures.append(
                    f"[critério] {TARGET_FILE}:{lineno} função '{TARGET_FUNC}' tem {count} retornos. "
                    f"Esperado: no máximo {MAX_RETURNS}."
                )
        elif symbol == "too-complex":
            match = re.search(r"rating is (\d+)", msg)
            score = int(match.group(1)) if match else 0
            if score > MAX_MCCABE:
                failures.append(
                    f"[critério] {TARGET_FILE}:{lineno} função '{TARGET_FUNC}' tem complexidade McCabe {score}. "
                    f"Esperado: no máximo {MAX_MCCABE}."
                )
    return failures


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--baseline":
        return save_baseline()

    failures = []
    failures.extend(check_protected_files())
    failures.extend(check_no_silencers())
    failures.extend(check_pytest())
    failures.extend(check_new_alerts())
    failures.extend(check_acceptance())

    if failures:
        print(f"SENSOR: REPROVADO ({len(failures)} problema(s)):")
        for f in failures:
            print(f" - {f}")
        return 1

    print("SENSOR: APROVADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
