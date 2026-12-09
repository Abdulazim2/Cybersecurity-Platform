from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.models.role import Role
from app.core.config import LOGIN_LOCKOUT_SECONDS, LOGIN_MAX_FAILED_ATTEMPTS
from app.core.rate_limit import LoginAttemptLimiter
from app.core.security import (
    create_access_token,
    verify_dummy_password,
    verify_password
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

login_limiter = LoginAttemptLimiter(
    max_attempts=LOGIN_MAX_FAILED_ATTEMPTS,
    window_seconds=LOGIN_LOCKOUT_SECONDS
)


# Login endpoint
@router.post("/login")
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "unknown"
    login_name = form_data.username

    # Brute-force protection: refuse while this IP/name pair is locked.
    retry_after = login_limiter.retry_after(client_ip, login_name)

    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)}
        )

    # Search user by email or username
    user = db.query(User).filter(
        (User.email == form_data.username) |
        (User.username == form_data.username)
    ).first()

    # Check user existence and password. An unknown user still costs
    # one hash check, so response time does not reveal which accounts exist.
    if user is None:
        verify_dummy_password(form_data.password)
        password_ok = False
    else:
        password_ok = verify_password(
            form_data.password,
            user.hashed_password
        )

    if not password_ok:
        login_limiter.register_failure(client_ip, login_name)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Check account status
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    login_limiter.register_success(client_ip, login_name)

    # Generate JWT token
    access_token = create_access_token(
        data={"sub": str(user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# Get current logged-in user profile
@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Get user's role from database
    role = db.query(Role).filter(
        Role.id == current_user.role_id
    ).first()

    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "company_id": current_user.company_id,
        "role_id": current_user.role_id,
        "role_name": role.name if role else None,
        "role_description": role.description if role else None,
        "is_active": current_user.is_active
    }
