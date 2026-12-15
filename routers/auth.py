from fastapi import APIRouter, Depends, HTTPException
from models.users import Users
from models.refresh_tokens import RefreshTokens
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import SessionLocal
from typing import Annotated, Literal
from passlib.context import CryptContext
from starlette import status
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from jose import jwt, JWTError
from datetime import timedelta, datetime, timezone
from enums.roles import UserRole
import hashlib
import secrets

# Get fastapi instance
router = APIRouter(
    prefix='/auth',
    tags=['auth']
)

SECRET_KEY = '6442318aefd6abfad912c4c373769ea6bfbdabeaaa98063c3e4bd118edb50200'
ALGORITHM = 'HS256'
ACCESS_TOKEN_EXPIRE_MINUTES = 20
REFRESH_TOKEN_EXPIRE_DAYS = 7

bcrypt_context = CryptContext(schemes=['bcrypt'], deprecated='auto')
oauth2_bearer = OAuth2PasswordBearer(tokenUrl='/auth/login')

# Pydantic validation for user request
class CreateUserRequest(BaseModel):
    username: str
    email: str
    first_name: str
    last_name: str
    password: str
    role: Literal ["User", "Admin"] = Field (
        description="Role name must be either 'Admin' or 'User'.",
    )

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str

# Get db connection for CRUD operation
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

db_dependency = Annotated[Session, Depends(get_db)]

# user signin / add user
@router.post('/signin', status_code=status.HTTP_201_CREATED)
async def create_user(db: db_dependency,
                      create_user_request: CreateUserRequest):
    create_user_model = Users(
        email= create_user_request.email,
        username= create_user_request.username,
        first_name= create_user_request.first_name,
        last_name= create_user_request.last_name,
        role_id= UserRole.USER.value,
        hashed_password= bcrypt_context.hash(create_user_request.password),
        is_active=True
    )

    db.add(create_user_model)
    db.commit()

def authenticate_user(username: str, password: str, db):
    user = db.query(Users).filter(Users.username == username).first()
    if not user:
        return False
    if not bcrypt_context.verify(password, user.hashed_password):
        return False
    return user

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()

def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value

def create_access_token(username: str, user_id: int, expires_delta: timedelta, role_id: int):
    encode = {'sub': username, 'id': user_id, 'role_id': role_id, 'type': 'access'}
    expires = datetime.now(timezone.utc) + expires_delta
    encode.update({'exp': expires})
    return jwt.encode(encode, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(username: str, user_id: int, role_id: int, expires_delta: timedelta):
    expires = datetime.now(timezone.utc) + expires_delta
    encode = {
        'sub': username,
        'id': user_id,
        'role_id': role_id,
        'type': 'refresh',
        'jti': secrets.token_urlsafe(16),
        'exp': expires,
    }
    return jwt.encode(encode, SECRET_KEY, algorithm=ALGORITHM), expires

def issue_tokens(user: Users, db: Session):
    access_token = create_access_token(
        user.username,
        user.id,
        timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        user.role_id,
    )
    refresh_token, refresh_expires = create_refresh_token(
        user.username,
        user.id,
        user.role_id,
        timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(RefreshTokens(
        user_id=user.id,
        token_hash=_hash_token(refresh_token),
        expires_at=refresh_expires,
        revoked=False,
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return {
        'access_token': access_token,
        'refresh_token': refresh_token,
        'token_type': 'bearer',
    }

def decode_refresh_token(token: str):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail='Could not validate refresh token',
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise credentials_exception
    if payload.get('type') != 'refresh' or payload.get('sub') is None or payload.get('id') is None:
        raise credentials_exception
    return payload

# authenticate user with username and password and generate and return jwt token
@router.post("/login", response_model=Token)
async def login(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: db_dependency):
    auth = authenticate_user(form_data.username, form_data.password, db)
    if not auth:
        raise HTTPException(status_code= status.HTTP_401_UNAUTHORIZED, detail='Could not validate credentials')
    return issue_tokens(auth, db)

# Exchange a valid refresh token for a new access token and a rotated refresh token.
@router.post('/refresh', response_model=Token)
async def refresh_access_token(body: RefreshTokenRequest, db: db_dependency):
    payload = decode_refresh_token(body.refresh_token)
    stored = db.query(RefreshTokens).filter(
        RefreshTokens.token_hash == _hash_token(body.refresh_token)
    ).first()
    if stored is None or stored.revoked or _as_utc(stored.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Could not validate refresh token')

    user = db.query(Users).filter(Users.id == payload.get('id')).first()
    if user is None or not user.is_active:
        stored.revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Could not validate refresh token')

    stored.revoked = True
    return issue_tokens(user, db)

# Revoke the presented refresh token. The client should drop both tokens afterward.
@router.post('/logout', status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshTokenRequest, db: db_dependency):
    try:
        payload = jwt.decode(body.refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return
    if payload.get('type') != 'refresh':
        return
    stored = db.query(RefreshTokens).filter(
        RefreshTokens.token_hash == _hash_token(body.refresh_token)
    ).first()
    if stored is not None and not stored.revoked:
        stored.revoked = True
        db.commit()

# use the jwt token generated to access user details from specific claims
@router.get("/get_current_user")
async def get_current_user(token: Annotated[str, Depends(oauth2_bearer)]):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        token_type: str = payload.get('type', 'access')
        username: str = payload.get('sub')
        user_id: int = payload.get('id')
        role_id: int = payload.get('role_id')
        if token_type != 'access' or username is None or user_id is None:
            raise HTTPException(status_code= status.HTTP_401_UNAUTHORIZED, detail='Could not validate credentials')
        role: UserRole = UserRole(role_id)
        return {'username': username, 'user_id': user_id, 'user_role': role.name}
    except JWTError:
        raise HTTPException(status_code= status.HTTP_401_UNAUTHORIZED, detail='Could not validate credentials')
