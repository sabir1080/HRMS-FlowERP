"""Build the Windows installer folder and the in-app update zip.

    python installer/build.py --version 2026.12.11.7 --out build            (update zip + app folder)
    python installer/build.py --version ... --out build --python-embed      (also bundle Python, Windows only)

Output (in --out):
    app/                      program files (from git), with version.txt
    python/                   embeddable Python + packages        (with --python-embed)
    HRMS-update-<ver>.zip     upload this in HRMS: Administration -> Backup & Update
Inno Setup (installer/hrms.iss) turns app/ + python/ into HRMS-Setup-<ver>.exe.
"""
import argparse
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_VERSION = "3.12.8"
# Never shipped: developer-only or cloud-only files.
SKIP = {"render.yaml", "start_server.bat", "firewall_setup.bat", ".gitattributes", ".gitignore", "CLAUDE.md"}
SKIP_DIRS = ("installer/", ".github/")


def tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    for name in out.splitlines():
        if name in SKIP or name.startswith(SKIP_DIRS):
            continue
        if (ROOT / name).is_file():
            yield name


def build_app(out: Path, version: str) -> Path:
    app = out / "app"
    if app.exists():
        shutil.rmtree(app)
    for name in tracked_files():
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (app / "version.txt").write_text(version, encoding="utf-8")
    return app


def build_update_zip(app: Path, out: Path, version: str) -> Path:
    z = out / f"HRMS-update-{version}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(app.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                zf.write(f, f.relative_to(app).as_posix())
    return z


def build_python(out: Path):
    """Windows embeddable Python with the requirements installed into Lib/site-packages."""
    py = out / "python"
    if py.exists():
        shutil.rmtree(py)
    py.mkdir(parents=True)
    url = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
    tmp = out / "python-embed.zip"
    urllib.request.urlretrieve(url, tmp)
    with zipfile.ZipFile(tmp) as zf:
        zf.extractall(py)
    tmp.unlink()
    pth = next(py.glob("python3*._pth"))
    stem = pth.stem  # e.g. python312
    pth.write_text(f"{stem}.zip\n.\nLib\\site-packages\n..\\app\nimport site\n", encoding="utf-8")
    site = py / "Lib" / "site-packages"
    site.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-compile", "--target", str(site),
                    "-r", str(ROOT / "requirements.txt")], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--out", default="build")
    ap.add_argument("--python-embed", action="store_true")
    args = ap.parse_args()
    out = (ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    app = build_app(out, args.version)
    z = build_update_zip(app, out, args.version)
    print(f"app folder : {app}")
    print(f"update zip : {z} ({z.stat().st_size // 1024} KB)")
    if args.python_embed:
        build_python(out)
        print(f"python     : {out / 'python'}")


if __name__ == "__main__":
    main()
