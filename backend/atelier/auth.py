import secrets
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, EmailStr, Field

from . import db

router = APIRouter(prefix="/api/auth")
COOKIE = "strate_session"
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)


class Signup(Credentials):
    name: str = Field(min_length=1, max_length=80)
    activation: str = Field(default="", max_length=128)


def identity(request: Request):
    bearer = request.headers.get("authorization", "")
    session = request.cookies.get(COOKIE)
    with db.connect() as conn:
        if request.url.path.startswith("/mcp") and bearer.startswith("Bearer "):
            return conn.execute(
                "SELECT id,name,email FROM accounts WHERE mcp_hash=%s", (db.digest(bearer[7:]),)
            ).fetchone()
        if session:
            return conn.execute(
                """SELECT id,name,email FROM accounts JOIN sessions ON account_id=id
                                WHERE digest=%s AND expires_at>now()""",
                (db.digest(session),),
            ).fetchone()


def sign_in(conn, account, request, response):
    token = secrets.token_urlsafe(40)
    conn.execute(
        "DELETE FROM sessions WHERE expires_at<=now() OR digest=%s",
        (db.digest(request.cookies.get(COOKIE, "")),),
    )
    conn.execute(
        "INSERT INTO sessions(digest,account_id) VALUES(%s,%s)", (db.digest(token), account["id"])
    )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=604800,
    )
    return {k: account[k] for k in ("id", "name", "email")}


@router.post("/register", status_code=201)
def register(body: Signup, request: Request, response: Response):
    if not body.name.strip() or not body.password.strip():
        raise HTTPException(422, "Vérifiez le nom et le mot de passe.")
    password = hasher.hash(body.password)
    try:
        with db.connect() as conn:
            identifier = uuid4().hex
            if body.activation.strip():
                claim = conn.execute(
                    """UPDATE migrations SET claim_hash=NULL
                    WHERE name='legacy' AND claim_hash=%s RETURNING name""",
                    (db.digest(body.activation.strip()),),
                ).fetchone()
                if not claim:
                    raise HTTPException(400, "Code de récupération invalide ou déjà utilisé.")
                identifier = "legacy"
                account = conn.execute(
                    """UPDATE accounts SET name=%s,email=%s,password_hash=%s
                    WHERE id='legacy' RETURNING id,name,email""",
                    (body.name.strip(), body.email.lower(), password),
                ).fetchone()
            else:
                account = conn.execute(
                    """INSERT INTO accounts(id,email,name,password_hash)
                    VALUES(%s,%s,%s,%s) RETURNING id,name,email""",
                    (identifier, body.email.lower(), body.name.strip(), password),
                ).fetchone()
            return sign_in(conn, account, request, response)
    except UniqueViolation:
        raise HTTPException(409, "Cette adresse est déjà utilisée.") from None


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    with db.connect() as conn:
        account = conn.execute(
            "SELECT * FROM accounts WHERE email=%s AND password_hash<>''", (body.email.lower(),)
        ).fetchone()
        try:
            hasher.verify(account["password_hash"] if account else dummy, body.password)
        except VerificationError:
            raise HTTPException(401, "Adresse ou mot de passe incorrect.") from None
        if not account:
            raise HTTPException(401, "Adresse ou mot de passe incorrect.")
        return sign_in(conn, account, request, response)


@router.post("/logout")
def logout(request: Request, response: Response):
    with db.connect() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE digest=%s", (db.digest(request.cookies.get(COOKIE, "")),)
        )
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    return request.state.account


@router.post("/token")
def issue_token():
    token = secrets.token_urlsafe(40)
    with db.connect() as conn:
        conn.execute(
            "UPDATE accounts SET mcp_hash=%s WHERE id=%s", (db.digest(token), db.owner.get())
        )
    return {"token": token}


@router.post("/revoke")
def revoke():
    with db.connect() as conn:
        conn.execute("UPDATE accounts SET mcp_hash=NULL WHERE id=%s", (db.owner.get(),))
    return {"ok": True}
