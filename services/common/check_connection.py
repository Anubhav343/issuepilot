"""Connects to the development and test databases and prints database name and server version.
The password is masked in the printed URL; a connection error means the compose stack is down or the URL is wrong.
"""

from sqlalchemy import create_engine, make_url, text

from services.common.config import database_url, test_database_url


def check(label: str, url: str) -> None:
    engine = create_engine(url)
    safe_url = make_url(url).render_as_string(hide_password=True)

    with engine.connect() as connection:
        row = connection.execute(text("SELECT current_database(), version()")).one()

    print(f"{label}: {safe_url}")
    print(f"  database: {row[0]}")
    print(f"  server:   {row[1].split(',')[0]}")

    engine.dispose()


if __name__ == "__main__":
    check("development", database_url())
    check("test", test_database_url())
