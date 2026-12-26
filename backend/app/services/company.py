"""The platform serves exactly one company.

Only its database id matters to the application: it is part of every
pseudonymized token, so the row must never be renumbered or replaced.
"""

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.company import Company


logger = logging.getLogger(__name__)


class CompanySetupError(RuntimeError):
    """The database does not hold exactly one company."""


def get_company(db: Session, lock: bool = False) -> Company:
    query = db.query(Company).order_by(Company.id)

    if lock:
        query = query.with_for_update()

    companies = query.limit(2).all()

    if len(companies) != 1:
        raise CompanySetupError(
            "The database must hold exactly one company"
        )

    return companies[0]


def refuse_multiple_companies(db: Session) -> None:
    """Stop startup while the database still holds several companies.

    Data is no longer filtered by company, so running on such a database
    would show every company's data to every user.
    """

    try:
        count = db.query(Company).count()
    except SQLAlchemyError as error:
        # Unreachable or empty database: /health reports it.
        logger.warning(
            "Could not check the company: %s", type(error).__name__
        )
        return

    if count > 1:
        raise CompanySetupError(
            f"The database holds {count} companies, but the platform serves "
            "one. Keep one company and run 'alembic upgrade head' first."
        )
