"""Render every .puml in a folder to PNG and SVG with a local PlantUML jar.

Usage: python render_puml.py <folder-with-puml-files>

Jar lookup: $PLANTUML_JAR, then <research_papers>/tools/plantuml.jar.
Exit codes: 0 rendered, 1 a diagram failed, 2 setup problem (no java, no jar, no .puml).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # research_papers/


def find_jar() -> Path | None:
    env = os.environ.get("PLANTUML_JAR")
    for candidate in ([Path(env)] if env else []) + [ROOT / "tools" / "plantuml.jar"]:
        if candidate.is_file():
            return candidate
    return None


def find_java() -> str | None:
    # JAVA_HOME first: on this laptop the java.exe on PATH (Oracle javapath shim) crashes
    home = os.environ.get("JAVA_HOME")
    if home:
        for exe in ("java.exe", "java"):
            if (Path(home) / "bin" / exe).is_file():
                return str(Path(home) / "bin" / exe)
    return shutil.which("java")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    folder = Path(argv[0])
    sources = sorted(folder.glob("*.puml"))
    if not sources:
        print(f"no .puml files in {folder}")
        return 2
    java = find_java()
    if java is None:
        print("java not found: set JAVA_HOME or put java on PATH")
        return 2
    jar = find_jar()
    if jar is None:
        print(f"plantuml.jar not found: set PLANTUML_JAR or place it at {ROOT / 'tools' / 'plantuml.jar'}")
        return 2
    failed = 0
    for fmt in ("png", "svg"):
        # -failfast2 stops on the first syntax error instead of drawing an error image
        cmd = [java, "-jar", str(jar), f"-t{fmt}", "-charset", "UTF-8", "-failfast2", *map(str, sources)]
        result = subprocess.run(
            cmd, check=False, capture_output=True, text=True, encoding="utf-8", timeout=300
        )
        if result.returncode != 0:
            failed += 1
            print(f"{java} exited {result.returncode} for {fmt}\n{result.stdout}{result.stderr}")
    for src in sources:
        done = {fmt: src.with_suffix(f".{fmt}").is_file() for fmt in ("png", "svg")}
        failed += not all(done.values())
        print(f"{src.name}: png={done['png']} svg={done['svg']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
