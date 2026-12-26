"""One-time step before migration e5f3b8d1a624: merge all companies into one.

Run from the backend folder, with the backend stopped:

    python -m app.database.merge_companies --keep 1 --active 1 3 4

That is a trial run: it does the whole merge, prints the result and rolls
it back. To save the merge, take a backup first and add:

    --apply --backup PATH_TO_BACKUP_FILE

In one transaction it
- moves every row of the other companies to the kept company, whose id does
  not change (it is part of every pseudonymized token);
- leaves exactly the listed factories active, and keeps the data of the rest;
- deletes the other rows of the companies table, now unused.

No factory, user, dataset, event, prediction, notification or alert is
deleted: the row counts are compared before and after.
"""

import argparse
from pathlib import Path

from sqlalchemy import bindparam, inspect, text

from app.database.connection import engine


TABLES = (
    "users",
    "factories",
    "network_events",
    "uploaded_datasets",
    "predictions",
    "notifications",
    "security_alerts",
)
MAX_ACTIVE_FACTORIES = 3


class MergeError(RuntimeError):
    """The merge is not safe; nothing was saved."""


def _counts(connection) -> dict[str, int]:
    return {
        table: connection.execute(
            text(f"SELECT count(*) FROM {table}")).scalar()
        for table in TABLES
    }


def _check(connection, keep: int, active: list[int]) -> None:
    inspector = inspect(connection)

    referencing = {
        table for table in inspector.get_table_names()
        for key in inspector.get_foreign_keys(table)
        if key["referred_table"] == "companies"
    }

    if referencing != set(TABLES):
        raise MergeError(
            "Unexpected tables refer to companies: "
            f"{sorted(referencing ^ set(TABLES))}. Is this database at "
            "migration d4e2a7c9f513?")

    if connection.execute(
        text("SELECT count(*) FROM companies WHERE id = :keep"),
        {"keep": keep},
    ).scalar() != 1:
        raise MergeError(f"Company {keep} does not exist")

    if not 1 <= len(set(active)) <= MAX_ACTIVE_FACTORIES:
        raise MergeError(
            f"List between 1 and {MAX_ACTIVE_FACTORIES} active factories")

    known = set(connection.execute(
        text("SELECT id FROM factories")).scalars())

    if not set(active) <= known:
        raise MergeError(
            f"Unknown factories: {sorted(set(active) - known)}")

    # Their tokens contain the old company id and would never match again.
    pseudonymized = connection.execute(
        text("SELECT count(*) FROM uploaded_datasets "
             "WHERE pseudonymized AND company_id <> :keep"),
        {"keep": keep},
    ).scalar()

    if pseudonymized:
        raise MergeError(
            f"{pseudonymized} pseudonymized datasets belong to another "
            "company; moving them would break matching")


def merge(connection, keep: int, active: list[int]) -> dict:
    """Merge inside the caller's transaction; return what changed."""

    if connection.dialect.name == "postgresql":
        # Nobody may add rows while they are being moved.
        connection.execute(text(
            "LOCK TABLE companies, " + ", ".join(TABLES)
            + " IN SHARE ROW EXCLUSIVE MODE"))

    _check(connection, keep, active)
    before = _counts(connection)

    moved = {
        table: connection.execute(
            text(f"UPDATE {table} SET company_id = :keep "
                 "WHERE company_id <> :keep"),
            {"keep": keep},
        ).rowcount
        for table in TABLES
    }

    ids = bindparam("ids", expanding=True)
    deactivated = connection.execute(
        text("SELECT id, name FROM factories "
             "WHERE is_active AND id NOT IN :ids ORDER BY id")
        .bindparams(ids), {"ids": active}).all()
    connection.execute(
        text("UPDATE factories SET is_active = (id IN :ids)")
        .bindparams(ids), {"ids": active})

    removed = connection.execute(
        text("SELECT id, name FROM companies WHERE id <> :keep ORDER BY id"),
        {"keep": keep}).all()
    connection.execute(
        text("DELETE FROM companies WHERE id <> :keep"), {"keep": keep})

    after = _counts(connection)

    if after != before:
        raise MergeError(f"Row counts changed: {before} -> {after}")

    return {
        "moved": moved,
        "deactivated": [tuple(row) for row in deactivated],
        "removed_companies": [tuple(row) for row in removed],
        "rows": after,
    }


def main(arguments=None) -> None:
    parser = argparse.ArgumentParser(
        description="Merge all companies into one (trial run by default)")
    parser.add_argument("--keep", type=int, required=True)
    parser.add_argument("--active", type=int, nargs="+", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path)
    options = parser.parse_args(arguments)

    if options.apply and not (
        options.backup
        and options.backup.is_file()
        and options.backup.stat().st_size
    ):
        parser.error("--apply needs --backup with an existing backup file")

    print(f"Database: {engine.url.host}:{engine.url.port}/"
          f"{engine.url.database}")

    with engine.connect() as connection:
        transaction = connection.begin()

        try:
            result = merge(connection, options.keep, options.active)
        except MergeError as error:
            transaction.rollback()
            raise SystemExit(f"Stopped, nothing was saved: {error}")

        for name, value in result.items():
            print(f"{name}: {value}")

        if options.apply:
            transaction.commit()
            print("Saved. Next: python -m alembic upgrade head")
        else:
            transaction.rollback()
            print("Trial run: rolled back, nothing was saved.")


if __name__ == "__main__":
    main()
