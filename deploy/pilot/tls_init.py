"""Networkless key copy into POSIX volumes; never modifies Windows sources."""

import os
from pathlib import Path
from shutil import copyfile

for service, uid in (("api", 10001), ("postgres", 999), ("rabbitmq", 999)):
    output = Path("/output") / service
    for name, source in (
        ("ca.crt", Path("/source/ca.crt")),
        ("server.crt", Path("/source") / service / "server.crt"),
        ("server.key", Path("/source") / service / "server.key"),
    ):
        destination = output / name
        if destination.exists() and destination.read_bytes() != source.read_bytes():
            raise SystemExit("Existing TLS asset differs; explicit renewal is required.")
        if not destination.exists():
            copyfile(source, destination)
        os.chown(destination, uid, uid)
        os.chmod(destination, 0o600 if name.endswith(".key") else 0o644)
    os.chown(output, uid, uid)
    os.chmod(output, 0o700)
print("Pilot TLS files prepared; source identities unchanged.")
