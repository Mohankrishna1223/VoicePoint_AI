"""Launch the local Hey Meo agent without a server or dashboard."""
from pathlib import Path
import subprocess


def launch():
    root = Path(__file__).resolve().parent
    binary = root / "Meo.exe"
    sources = [root / name for name in ("Chrome.cs", "Commands.cs", "Meo.cs", "build.ps1")]
    if not binary.exists() or any(p.stat().st_mtime > binary.stat().st_mtime for p in sources):
        subprocess.run(["powershell.exe", "-NoProfile", "-File", str(root / "build.ps1")],
                       cwd=root, check=True)
    subprocess.Popen([str(binary)], cwd=root)


if __name__ == "__main__":
    launch()
else:
    # Keep the existing uvicorn main:app entry point for camera users.
    from dashboard import app
