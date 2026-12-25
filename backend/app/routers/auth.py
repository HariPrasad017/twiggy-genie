from fastapi import APIRouter, Depends, Request
from app.database import DBConnection, get_db
from app.models import User
from app.schemas import (
    EvalTokenRequest,
    EvalTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    ProfileResponse,
    ProfileUpdateRequest,
    ResetPasswordRequest,
    SignupRequest,
    TokenResponse,
    ValidateResetTokenRequest,
    ValidateResetTokenResponse,
)
from app.services.auth_service import (
    create_eval_user_and_token,
    get_current_user,
    login_user,
    request_password_reset,
    reset_password_with_token,
    signup_user,
    update_user_profile,
    validate_reset_token,
)

router = APIRouter(prefix="/api", tags=["Auth & Profile"])


def _to_profile_response(user: User) -> ProfileResponse:
    return ProfileResponse(
        user_id=user.id,
        email=user.email,
        name=user.name,
        diet=user.profile.diet,  # type: ignore[arg-type]
        ordering_mode=getattr(user.profile, "ordering_mode", "individual"),  # type: ignore[arg-type]
        allergens=user.profile.allergens,
        city=user.profile.city,
        delivery_address=user.profile.delivery_address,
        lat=user.profile.lat,
        lng=user.profile.lng,
        default_budget=user.profile.default_budget,
        max_spice_level=user.profile.max_spice_level,
        preferred_cuisines=user.profile.preferred_cuisines,
    )


@router.post("/auth/signup", response_model=TokenResponse)
def signup(req: SignupRequest, conn: DBConnection = Depends(get_db)):
    user, token = signup_user(conn, req)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email, name=user.name)


@router.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest, conn: DBConnection = Depends(get_db)):
    user, token = login_user(conn, req)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email, name=user.name)


@router.post("/auth/forgot-password", response_model=MessageResponse)
def forgot_password(
    req: ForgotPasswordRequest,
    request: Request,
    conn: DBConnection = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    msg = request_password_reset(conn, req.email, client_ip=client_ip)
    return MessageResponse(message=msg)


@router.post("/auth/reset-password/validate", response_model=ValidateResetTokenResponse)
def validate_reset_token_endpoint(
    req: ValidateResetTokenRequest,
    conn: DBConnection = Depends(get_db),
):
    validate_reset_token(conn, req.token)
    return ValidateResetTokenResponse(valid=True, message="Reset link is valid.")


@router.post("/auth/reset-password", response_model=MessageResponse)
def reset_password_endpoint(
    req: ResetPasswordRequest,
    conn: DBConnection = Depends(get_db),
):
    msg = reset_password_with_token(
        conn,
        raw_token=req.token,
        new_password=req.new_password,
        confirm_password=req.confirm_password,
    )
    return MessageResponse(message=msg)


@router.post("/eval/token", response_model=EvalTokenResponse)
def eval_token(req: EvalTokenRequest, conn: DBConnection = Depends(get_db)):
    _, token = create_eval_user_and_token(conn, req)
    return EvalTokenResponse(token=token)


@router.get("/profile", response_model=ProfileResponse)
def get_profile(user: User = Depends(get_current_user)):
    return _to_profile_response(user)


@router.put("/profile", response_model=ProfileResponse)
def update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    updated = update_user_profile(conn, user, req)
    return _to_profile_response(updated)
