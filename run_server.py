"""
Production server for the office network (Windows friendly, no IIS/Apache needed).

    .venv\\Scripts\\python run_server.py            -> http://<server-ip>:8000
    .venv\\Scripts\\python run_server.py --port 80

Other office computers open  http://<server-ip>:8000  in Chrome/Edge.
"""
import argparse
import os
import socket
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def lan_ips():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def main():
    parser = argparse.ArgumentParser(description="Police-15, Calling Center HRMS server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()

    import django
    from django.core.management import call_command

    django.setup()
    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)

    from waitress import serve

    from config.wsgi import application

    print("=" * 60)
    print(" Police-15, Calling Center, Airport, Karachi - HRMS is running")
    print(f"   This computer : http://127.0.0.1:{args.port}")
    for ip in lan_ips():
        print(f"   Office network: http://{ip}:{args.port}")
    print(" Press Ctrl+C to stop.")
    print("=" * 60)
    sys.stdout.flush()
    serve(application, host=args.host, port=args.port, threads=args.threads, ident="Police15-HRMS")


if __name__ == "__main__":
    main()
