"""Networkless POSIX certificate staging; explicit renewal preserves all previous certificates."""

import argparse
import hashlib
import os
import ssl
from pathlib import Path
from shutil import copyfile
from uuid import uuid4

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--renew-certificates", action="store_true")
args = parser.parse_args()
for service, uid in (("api", 10001), ("postgres", 999), ("rabbitmq", 999)):
    output = Path("/output") / service
    source_folder = Path("/source") / service
    # A renewed leaf must still match the unchanged private key.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(source_folder / "server.crt"), str(source_folder / "server.key"))
    for name, source in (
        ("ca.crt", Path("/source/ca.crt")),
        ("server.crt", source_folder / "server.crt"),
        ("server.key", source_folder / "server.key"),
    ):
        destination = output / name
        changed = destination.exists() and destination.read_bytes() != source.read_bytes()
        if changed:
            if name != "server.crt" or not args.renew_certificates:
                raise SystemExit(
                    "Existing TLS asset differs; explicit certificate renewal required."
                )
            previous = output / (
                "previous-" + hashlib.sha256(destination.read_bytes()).hexdigest() + ".crt"
            )
            if not previous.exists():
                copyfile(destination, previous)
                os.chown(previous, uid, uid)
                os.chmod(previous, 0o644)
            staged = output / ("renewal-" + uuid4().hex + ".crt")
            copyfile(source, staged)
            os.chown(staged, uid, uid)
            os.chmod(staged, 0o644)
            os.replace(staged, destination)
        elif not destination.exists():
            copyfile(source, destination)
        os.chown(destination, uid, uid)
        os.chmod(destination, 0o600 if name.endswith(".key") else 0o644)
    os.chown(output, uid, uid)
    os.chmod(output, 0o700)
print("Pilot TLS files prepared; CA and private keys preserved.")
