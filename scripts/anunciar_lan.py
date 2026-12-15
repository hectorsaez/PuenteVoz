"""Anuncia el servidor PuenteVoz en la red local (mDNS / DNS-SD, servicio «_puentevoz._tcp»).

La app PuenteVoz (android-webview) lo busca al arrancar, así que no necesita saber la IP del
portátil: si cambia la red, lo encuentra solo. No da acceso a nada: la app solo se conecta si el
servidor presenta la clave cuya huella lleva dentro, y el servidor sigue exigiendo su token.

    uv run --no-project --with zeroconf python scripts/anunciar_lan.py --ip 192.168.1.20 --puerto 8000

Lo arranca scripts/servidor_android.sh en modo red local y lo para al salir.
"""
import argparse
import signal
import socket
import threading

from zeroconf import IPVersion, ServiceInfo, Zeroconf

TIPO = "_puentevoz._tcp.local."


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ip", required=True)
    p.add_argument("--puerto", type=int, required=True)
    args = p.parse_args()

    equipo = socket.gethostname().split(".")[0]
    info = ServiceInfo(TIPO, f"PuenteVoz ({equipo}).{TIPO}", addresses=[socket.inet_aton(args.ip)],
                       port=args.puerto, properties={"protocolo": "https", "ruta": "/"},
                       server=f"{equipo}.local.")
    zc = Zeroconf(interfaces=[args.ip], ip_version=IPVersion.V4Only)
    zc.register_service(info)
    print(f"Anunciado en la red local: {args.ip}:{args.puerto} (servicio {TIPO.rstrip('.')})", flush=True)
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    parar.wait()
    zc.unregister_service(info)
    zc.close()


if __name__ == "__main__":
    main()
