"""Create or update an individual account in the local, ignored users.json file."""

import argparse
import getpass
import hmac
import json
import os
import tempfile
from pathlib import Path

from app.core.config import get_settings
from app.repositories.accounts import connect, migrate
from app.security.auth import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Añadir usuario local de SIGMA")
    parser.add_argument("username", help="Cédula o identificador")
    parser.add_argument("name", help="Nombre visible")
    parser.add_argument("--file", type=Path, default=Path(__file__).with_name("users.json"))
    args = parser.parse_args()
    if not 5 <= len(args.username) <= 30 or not args.name.strip():
        parser.error("El identificador debe tener entre 5 y 30 caracteres y el nombre no puede estar vacío.")
    password = getpass.getpass("Contraseña nueva: ")
    if len(password) < 12:
        parser.error("La contraseña debe tener al menos 12 caracteres.")
    confirmation = getpass.getpass("Confirma la contraseña nueva: ")
    if not hmac.compare_digest(password, confirmation):
        parser.error("Las contraseñas no coinciden. La cuenta no se modificó.")
    if get_settings().database_url:
        migrate()
        with connect() as connection:
            connection.execute(
                "INSERT INTO sigma_users (username, display_name, password_hash) VALUES (%s, %s, %s) "
                "ON CONFLICT (username) DO UPDATE SET display_name = EXCLUDED.display_name, password_hash = EXCLUDED.password_hash",
                (args.username, args.name.strip(), hash_password(password)),
            )
        print("Cuenta guardada en PostgreSQL")
        return
    accounts = json.loads(args.file.read_text(encoding="utf-8")) if args.file.exists() else {}
    if not isinstance(accounts, dict):
        parser.error("El archivo de usuarios no tiene un formato válido.")
    accounts[args.username] = {"name": args.name.strip(), "password_hash": hash_password(password)}
    args.file.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=args.file.parent, prefix=".users-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(accounts, output, ensure_ascii=False, indent=2)
        os.replace(temporary, args.file)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(f"Cuenta guardada en {args.file}")


if __name__ == "__main__":
    main()
