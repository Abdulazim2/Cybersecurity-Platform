"""Tests for the single-company scope and the three-factory limit."""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.database.connection import Base
from app.models.company import Company
from app.models.factory import Factory
from app.services.company import (
    CompanySetupError,
    get_company,
    refuse_multiple_companies,
)
from app.services.pseudonymization import Pseudonymizer
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


MIGRATION = (
    Path(__file__).parent
    / "alembic/versions/e5f3b8d1a624_single_company.py"
)


def create_factory(client, user_id, name):
    return client.post(
        "/factories/", headers=make_headers(user_id), json={"name": name}
    )


def active_count():
    db = TestingSessionLocal()

    try:
        return db.query(Factory).filter(Factory.is_active.is_(True)).count()
    finally:
        db.close()


# The fixture starts with two active factories.
@pytest.mark.parametrize("role", ["admin_id", "super_admin_id"])
def test_fourth_active_factory_is_rejected(test_environment, role):
    client, data = test_environment

    assert create_factory(client, data[role], "Three").status_code == 201

    fourth = create_factory(client, data[role], "Four")

    assert fourth.status_code == 409
    assert "at most 3" in fourth.json()["detail"]
    assert active_count() == 3


def test_deactivated_factory_frees_a_place(test_environment):
    client, data = test_environment
    admin = data["admin_id"]

    third = create_factory(client, admin, "Three").json()
    assert create_factory(client, admin, "Four").status_code == 409

    deleted = client.delete(
        f"/factories/{third['id']}", headers=make_headers(admin)
    )
    assert deleted.status_code == 200
    assert create_factory(client, admin, "Four").status_code == 201
    assert create_factory(client, admin, "Five").status_code == 409


def test_factory_cannot_be_reactivated_past_the_limit(test_environment):
    client, data = test_environment

    response = client.put(
        f"/factories/{data['factory_id']}",
        headers=make_headers(data["admin_id"]),
        json={"is_active": True},
    )

    assert response.status_code == 422


def test_choosing_a_company_for_a_user_is_rejected(test_environment):
    client, data = test_environment

    response = client.post(
        "/users/register",
        headers=make_headers(data["super_admin_id"]),
        json={
            "username": "chosen_company",
            "email": "chosen@example.com",
            "password": "TestPassword123!",
            "role_id": data["analyst_role_id"],
            "company_id": data["company_id"],
        },
    )

    assert response.status_code == 422


def test_no_table_or_response_has_a_company_id(test_environment):
    client, data = test_environment
    headers = make_headers(data["super_admin_id"])

    for table in Base.metadata.tables.values():
        assert "company_id" not in table.columns, table.name

    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    for name, schema in schemas.items():
        assert "company_id" not in schema.get("properties", {}), name

    assert "company_id" not in client.get(
        "/auth/me", headers=headers).json()


def test_startup_refuses_several_companies(test_environment):
    db = TestingSessionLocal()

    try:
        refuse_multiple_companies(db)

        db.add(Company(name="Second"))
        db.flush()

        with pytest.raises(CompanySetupError, match="holds 2 companies"):
            refuse_multiple_companies(db)

        with pytest.raises(CompanySetupError):
            get_company(db)
    finally:
        db.rollback()
        db.close()


def test_token_values_never_change():
    # Fixed values: a failure means stored tokens would stop matching.
    pseudonymizer = Pseudonymizer(b"k" * 32, 1)

    assert pseudonymizer.token("ip", "10.0.0.5") == "ip-ebac0a35fdb7"
    assert pseudonymizer.token("user", "M.Hassan") == "user-fce9e7a110a6"


# ---------------------------------------------------------------- migration

@pytest.fixture
def migration():
    """The migration bound to a small in-memory SQLite database."""

    spec = importlib.util.spec_from_file_location("single_company", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    engine = create_engine("sqlite://")

    with engine.connect() as connection:
        connection.execute(text(
            "CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT)"))

        for table, indexed in module.TABLES.items():
            extra = ", is_active BOOLEAN" if table == "factories" else ""
            connection.execute(text(
                f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, "
                "company_id INTEGER NOT NULL REFERENCES companies (id)"
                f"{extra})"))

            if indexed:
                connection.execute(text(
                    f"CREATE INDEX ix_{table}_company_id "
                    f"ON {table} (company_id)"))

        with Operations.context(MigrationContext.configure(connection)):
            yield module, connection

    engine.dispose()


def add_rows(connection, companies, active, inactive=0):
    for company_id in companies:
        connection.execute(
            text("INSERT INTO companies VALUES (:id, :name)"),
            {"id": company_id, "name": f"Company {company_id}"})

    for is_active in [True] * active + [False] * inactive:
        connection.execute(
            text("INSERT INTO factories (company_id, is_active) "
                 "VALUES (:company, :active)"),
            {"company": companies[0], "active": is_active})


def tables_with_company_id(module, connection):
    inspector = inspect(connection)

    return {
        table for table in module.TABLES
        if "company_id" in {
            column["name"] for column in inspector.get_columns(table)}
    }


def test_migration_round_trip_keeps_the_company_id(migration):
    module, connection = migration
    add_rows(connection, [7], active=3, inactive=2)

    module.upgrade()

    assert tables_with_company_id(module, connection) == set()
    assert connection.execute(
        text("SELECT id FROM companies")).scalars().all() == [7]
    assert connection.execute(
        text("SELECT count(*) FROM factories")).scalar() == 5

    with pytest.raises(IntegrityError):
        connection.execute(text("INSERT INTO companies VALUES (8, 'B')"))

    module.downgrade()

    assert tables_with_company_id(module, connection) == set(module.TABLES)
    assert connection.execute(text(
        "SELECT company_id FROM factories")).scalars().all() == [7] * 5
    connection.execute(text("INSERT INTO companies VALUES (8, 'B')"))


def test_migration_creates_the_company_of_a_new_database(migration):
    module, connection = migration

    module.upgrade()

    assert connection.execute(
        text("SELECT count(*) FROM companies")).scalar() == 1


@pytest.mark.parametrize(
    "companies, active, message", [
        ([1, 2], 1, "Found 2 companies"),
        ([1], 4, "Found 4 active factories"),
    ]
)
def test_migration_refuses_and_changes_nothing(
    migration, companies, active, message
):
    module, connection = migration
    add_rows(connection, companies, active=active)

    with pytest.raises(RuntimeError, match=message):
        module.upgrade()

    assert tables_with_company_id(module, connection) == set(module.TABLES)
    assert inspect(connection).get_indexes("companies") == []
    assert connection.execute(
        text("SELECT count(*) FROM companies")).scalar() == len(companies)
    assert connection.execute(text(
        "SELECT count(*) FROM factories WHERE is_active")).scalar() == active
