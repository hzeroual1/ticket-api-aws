"""Assemble the Lambda package in build/lambda. Terraform zips that folder.

Packages are fetched for Lambda's platform (Linux arm64, Python 3.13), so the build also
works on Windows and macOS.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "build" / "lambda"


def pip_install(*args: str) -> None:
    command = [sys.executable, "-m", "pip", "install", "--quiet", "--target", str(TARGET)]
    subprocess.run([*command, *args], check=True)


def main() -> None:
    shutil.rmtree(TARGET, ignore_errors=True)
    pip_install(
        "--platform", "manylinux2014_aarch64",
        "--implementation", "cp",
        "--python-version", "3.13",
        "--only-binary", ":all:",
        "-r", str(ROOT / "requirements-lambda.txt"),
    )  # fmt: skip
    # ticket-api is pure Python and built from git; its dependencies are installed above.
    pip_install("--upgrade", "--no-deps", "-r", str(ROOT / "requirements-api.txt"))
    shutil.copytree(
        ROOT / "src" / "ticket_api_aws",
        TARGET / "ticket_api_aws",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for cache in TARGET.rglob("__pycache__"):
        shutil.rmtree(cache)
    shutil.rmtree(TARGET / "bin", ignore_errors=True)
    print(f"Lambda package ready in {TARGET}")


if __name__ == "__main__":
    main()
