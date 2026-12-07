"""Create the first local administrator without command-line passwords."""
import argparse
import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import hash_password, normalize_login
from app.config import Settings
from app.db import build_engine, enforce_mode
from app.models import User

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["create-admin"])
    parser.add_argument("--login", required=True)
    args = parser.parse_args()
    try:
        login = normalize_login(args.login)
        password = getpass.getpass("Пароль: ")
        if password != getpass.getpass("Повторите пароль: "):
            raise ValueError("Пароли не совпадают")
        encoded = hash_password(password)
    except ValueError as exc:
        parser.error(str(exc))
    settings=Settings.from_env()
    engine = build_engine(settings)
    try:
        enforce_mode(engine,settings)
        with Session(engine) as db:
            if db.scalar(select(User.id).where(User.login == login)):
                parser.error("Логин уже существует")
            db.add(User(login=login, password_hash=encoded, role="admin", active=True))
            try:
                db.commit()
            except IntegrityError:
                parser.error("Логин уже существует")
        print("Администратор создан")
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()
