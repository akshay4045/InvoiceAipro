from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_active_user,
    get_password_hash,
    verify_password,
)
from app.models.audit import AuditLog
from app.models.company import Company
from app.models.user import User, UserRole
from app.schemas.auth import RegisterRequest, Token, UserLogin, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new company and admin user",
    description="Registers an organization tenant and its initial administrative user.",
)
def register(
    request_data: RegisterRequest,
    req: Request,
    db: Session = Depends(get_db),
) -> Token:
    """Register a new company and administrator account."""
    # Check if user email already exists
    existing_user = db.query(User).filter(User.email == request_data.email.lower()).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists.",
        )

    # Create tenant company
    company = Company(
        id=uuid.uuid4(),
        name=request_data.company_name.strip(),
        tax_id=request_data.tax_id.strip() if request_data.tax_id else None,
        is_active=True,
    )
    db.add(company)
    db.flush()

    # Create admin user
    hashed_pwd = get_password_hash(request_data.password)
    user = User(
        id=uuid.uuid4(),
        company_id=company.id,
        email=request_data.email.lower().strip(),
        hashed_password=hashed_pwd,
        full_name=request_data.full_name.strip(),
        role=UserRole.ADMIN,
        is_active=True,
        last_login=datetime.now(timezone.utc),
    )
    db.add(user)

    # Audit logging
    client_ip = req.client.host if req.client else None
    audit = AuditLog(
        id=uuid.uuid4(),
        company_id=company.id,
        user_id=user.id,
        action="USER_AND_COMPANY_REGISTERED",
        entity_type="user",
        entity_id=str(user.id),
        details={
            "company_name": company.name,
            "email": user.email,
            "role": user.role.value,
        },
        ip_address=client_ip,
    )
    db.add(audit)
    db.commit()
    db.refresh(user)

    # Issue JWT token
    access_token = create_access_token(
        user_id=user.id,
        company_id=company.id,
        role=user.role.value,
    )

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/login",
    response_model=Token,
    summary="User authentication login",
    description="Authenticate user with email and password to receive JWT bearer access token.",
)
def login(
    login_data: UserLogin,
    req: Request,
    db: Session = Depends(get_db),
) -> Token:
    """Authenticate user credentials and issue access token."""
    user = (
        db.query(User)
        .filter(User.email == login_data.email.lower().strip())
        .first()
    )
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user account",
        )

    # Update last login timestamp
    user.last_login = datetime.now(timezone.utc)

    # Audit log login
    client_ip = req.client.host if req.client else None
    audit = AuditLog(
        id=uuid.uuid4(),
        company_id=user.company_id,
        user_id=user.id,
        action="USER_LOGIN",
        entity_type="user",
        entity_id=str(user.id),
        details={"email": user.email},
        ip_address=client_ip,
    )
    db.add(audit)
    db.commit()
    db.refresh(user)

    # Issue token
    access_token = create_access_token(
        user_id=user.id,
        company_id=user.company_id,
        role=user.role.value,
    )

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user details",
    description="Returns profile information for the currently authenticated user.",
)
def get_me(
    current_user: User = Depends(get_current_active_user),
) -> UserResponse:
    """Retrieve the current authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="User logout",
    description="Log out the current user and record session end.",
)
def logout(
    req: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Log out current user. Client must discard access token."""
    client_ip = req.client.host if req.client else None
    audit = AuditLog(
        id=uuid.uuid4(),
        company_id=current_user.company_id,
        user_id=current_user.id,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=str(current_user.id),
        details={"email": current_user.email},
        ip_address=client_ip,
    )
    db.add(audit)
    db.commit()

    return {
        "status": "success",
        "message": "Successfully logged out. Please discard your client authentication token.",
    }
