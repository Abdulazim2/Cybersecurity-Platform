
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_db,
    require_role
)

from app.models.user import User
from app.models.factory import Factory
from app.services.company import get_company

from app.schemas.factory import (
    FactoryCreate,
    FactoryUpdate,
    FactoryResponse
)


# The platform serves one company with at most three active factories.
MAX_ACTIVE_FACTORIES = 3


router = APIRouter(
    prefix="/factories",
    tags=["Factories"]
)


# ==========================================
# Helper: Get Factory
# ==========================================

def get_target_factory(
    factory_id: int,
    db: Session
):
    query = db.query(Factory).filter(
        Factory.id == factory_id,
        Factory.is_active.is_(True)
    )

    factory = query.first()

    if not factory:
        raise HTTPException(
            status_code=404,
            detail="Factory not found"
        )

    return factory


# ==========================================
# 1. Create Factory
# Admin / Super Admin: at most MAX_ACTIVE_FACTORIES active
# ==========================================

@router.post(
    "/",
    response_model=FactoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_factory(
    factory_data: FactoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin")
    )
):
    # Lock the company row until commit, so two simultaneous requests
    # cannot both pass the limit check below.
    get_company(db, lock=True)

    active_factories = db.query(Factory).filter(
        Factory.is_active.is_(True)
    ).count()

    if active_factories >= MAX_ACTIVE_FACTORIES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Factory limit reached: at most {MAX_ACTIVE_FACTORIES} "
                "active factories are allowed"
            )
        )

    new_factory = Factory(
        name=factory_data.name,
        location=factory_data.location,
        is_active=True
    )

    try:
        db.add(new_factory)
        db.commit()
        db.refresh(new_factory)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create factory"
        )

    return new_factory


# ==========================================
# 2. Get All Active Factories
# Admin / Analyst / Super Admin
# ==========================================

@router.get(
    "/",
    response_model=list[FactoryResponse]
)
def get_factories(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    query = db.query(Factory).filter(
        Factory.is_active.is_(True)
    )

    return query.order_by(Factory.id).all()


# ==========================================
# 3. Get Factory by ID
# ==========================================

@router.get(
    "/{factory_id}",
    response_model=FactoryResponse
)
def get_factory(
    factory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    return get_target_factory(
        factory_id,
        db
    )


# ==========================================
# 4. Update Factory
# Admin / Super Admin
# ==========================================

@router.put(
    "/{factory_id}",
    response_model=FactoryResponse
)
def update_factory(
    factory_id: int,
    factory_data: FactoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin")
    )
):
    factory = get_target_factory(
        factory_id,
        db
    )

    update_data = factory_data.model_dump(
        exclude_unset=True
    )

    # Reject empty update requests
    if not update_data:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided for update"
        )

    # Do not allow null values for required name
    if (
        "name" in update_data
        and update_data["name"] is None
    ):
        raise HTTPException(
            status_code=422,
            detail="Factory name cannot be null"
        )

    # Only update allowed fields
    allowed_fields = {
        "name",
        "location"
    }

    for key, value in update_data.items():
        if key in allowed_fields:
            setattr(factory, key, value)

    try:
        db.commit()
        db.refresh(factory)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update factory"
        )

    return factory


# ==========================================
# 5. Delete Factory (Soft Delete)
# Admin / Super Admin
# ==========================================

@router.delete("/{factory_id}")
def delete_factory(
    factory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin")
    )
):
    factory = get_target_factory(
        factory_id,
        db
    )

    # Soft delete: preserve historical records
    factory.is_active = False

    try:
        db.commit()
        db.refresh(factory)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not deactivate factory"
        )

    return {
        "message": "Factory deactivated successfully",
        "factory_id": factory.id,
        "is_active": factory.is_active
    }
