"""Tests for the one-time merge of all companies into one."""

import pytest
from sqlalchemy import create_engine, text

from app.database import merge_companies
from app.database.merge_companies import TABLES, MergeError, merge


EXTRA_COLUMNS = {
    "factories": ", name TEXT, is_active BOOLEAN",
    "uploaded_datasets": ", pseudonymized BOOLEAN DEFAULT 0",
}


@pytest.fixture
def connection():
    engine = create_engine("sqlite://")

    with engine.connect() as connection:
        connection.execute(text(
            "CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT)"))
        connection.execute(text(
            "INSERT INTO companies VALUES (1, 'A'), (2, 'B'), (3, 'C')"))

        for table in TABLES:
            connection.execute(text(
                f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, "
                "company_id INTEGER REFERENCES companies (id)"
                f"{EXTRA_COLUMNS.get(table, '')})"))

            if table != "factories":
                connection.execute(text(
                    f"INSERT INTO {table} (company_id) VALUES (1), (2)"))

        connection.execute(text(
            "INSERT INTO factories VALUES (1, 1, 'f1', 1), (3, 2, 'f3', 1), "
            "(4, 2, 'f4', 1), (5, 3, 'f5', 0), (7, 1, 'f7', 1), "
            "(8, 3, 'f8', 1)"))
        connection.commit()
        yield connection

    engine.dispose()


def column(connection, query):
    return connection.execute(text(query)).scalars().all()


def test_merge_moves_everything_and_deletes_no_data(connection):
    result = merge(connection, keep=1, active=[1, 3, 4])

    assert column(connection, "SELECT id FROM companies") == [1]

    for table in TABLES:
        assert set(column(
            connection, f"SELECT company_id FROM {table}")) == {1}

    assert column(connection, "SELECT id FROM factories ORDER BY id") == [
        1, 3, 4, 5, 7, 8]
    assert column(
        connection, "SELECT id FROM factories WHERE is_active ORDER BY id"
    ) == [1, 3, 4]
    assert result["deactivated"] == [(7, "f7"), (8, "f8")]
    assert result["removed_companies"] == [(2, "B"), (3, "C")]


@pytest.mark.parametrize("keep, active, message", [
    (9, [1], "Company 9 does not exist"),
    (1, [1, 99], "Unknown factories"),
    (1, [1, 3, 4, 7], "between 1 and 3"),
])
def test_wrong_choices_are_refused(connection, keep, active, message):
    with pytest.raises(MergeError, match=message):
        merge(connection, keep=keep, active=active)


def test_pseudonymized_data_of_another_company_is_refused(connection):
    connection.execute(text(
        "UPDATE uploaded_datasets SET pseudonymized = 1 "
        "WHERE company_id = 2"))

    with pytest.raises(MergeError, match="pseudonymized"):
        merge(connection, keep=1, active=[1])


def test_unknown_reference_to_companies_is_refused(connection):
    connection.execute(text(
        "CREATE TABLE extra (company_id INTEGER REFERENCES companies (id))"))

    with pytest.raises(MergeError, match="extra"):
        merge(connection, keep=1, active=[1])


def test_apply_needs_an_existing_backup(tmp_path):
    choices = ["--keep", "1", "--active", "1", "--apply"]

    for extra in ([], ["--backup", str(tmp_path / "missing.dump")]):
        with pytest.raises(SystemExit) as error:
            merge_companies.main(choices + extra)

        assert error.value.code == 2
