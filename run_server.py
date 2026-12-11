"""
HRMS server (Windows friendly, no IIS/Apache needed).

Standalone (default, SERVER_MODE=standalone):
    Listens on 127.0.0.1 only, so the system opens on THIS computer only.
    The browser opens by itself. Double-clicking again while it runs just opens the browser.

Network (SERVER_MODE=network in .env):
    Other office computers open  http://<server-ip>:8000  in Chrome/Edge.

    .venv\\Scripts\\python run_server.py
    .venv\\Scripts\\python run_server.py --port 8001 --no-browser
"""
import argparse
import os
import socket
import sys
import threading
import webbrowser

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def lan_ips():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def already_running(port):
    """True if something is already listening on this computer's port (e.g. HRMS started earlier)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    parser = argparse.ArgumentParser(description="Police-15, Calling Center HRMS server")
    parser.add_argument("--host", default=os.environ.get("HOST"))
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    import django
    from django.conf import settings
    from django.core.management import call_command

    django.setup()   # also reads .env
    port = args.port or int(os.environ.get("PORT", "8000"))
    host = args.host or ("127.0.0.1" if settings.STANDALONE else "0.0.0.0")
    local_url = f"http://127.0.0.1:{port}/"
    open_browser = not args.no_browser and not os.environ.get("RENDER_EXTERNAL_HOSTNAME")

    if already_running(port):
        print(f" HRMS pehle se chal raha hai. Browser khol raha hoon: {local_url}")
        print(" (Agar koi aur software khul jaye to .env mein PORT=8001 likh dein.)")
        if open_browser:
            webbrowser.open(local_url)
        return

    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)

    from waitress import serve

    from config.wsgi import application

    print("=" * 64)
    print(" Police-15, Calling Center, Airport, Karachi - HRMS is running")
    print(f"   This computer : {local_url}")
    if settings.STANDALONE:
        print("   Standalone: sirf isi computer par chalta hai (network se band).")
    else:
        for ip in lan_ips():
            print(f"   Office network: http://{ip}:{port}/")
    print(" Is window ko band na karein (minimize kar dein). Band karne se HRMS ruk jayega.")
    print("=" * 64)
    sys.stdout.flush()
    if open_browser:
        threading.Timer(1.5, webbrowser.open, args=(local_url,)).start()
    serve(application, host=host, port=port, threads=args.threads, ident="Police15-HRMS")


if __name__ == "__main__":
    main()
