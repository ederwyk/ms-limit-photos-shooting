"""Script para gerar o executável com PyInstaller na plataforma atual."""

import platform
import subprocess
import sys

APP_NAME = "LimitPhotosShooting"

def main():
    system = platform.system()
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--name", APP_NAME,
        "app.py",
    ]

    # No macOS e Windows, adiciona --windowed para não abrir terminal
    if system in ("Darwin", "Windows"):
        cmd.insert(3, "--windowed")

    print(f"Gerando executável para {system}...")
    print(f"Comando: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)
    print(f"\nExecutável gerado em dist/")


if __name__ == "__main__":
    main()
