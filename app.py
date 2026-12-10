"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
import os
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from db_create import initialize_database
from starlette.middleware.sessions import SessionMiddleware

HERE = Path(__file__).resolve().parent


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.environ.get("SESSION_SECRET", "local-dev-secret"),
    )
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    def current_user(request):
        user_id = request.session.get("user_id")
        if user_id is None:
            return None
        with connect(request) as db:
            return db.execute(
                "SELECT id, username FROM users WHERE id = ?", (user_id,)
            ).fetchone()

    def owned_message(request, message_id):
        user = current_user(request)
        if user is None:
            raise HTTPException(status_code=401, detail="Log in first.")
        with connect(request) as db:
            m = db.execute(
                "SELECT id, message, sender_id FROM messages WHERE id = ?",
                (message_id,),
            ).fetchone()
        if m is None:
            raise HTTPException(status_code=404, detail="Post not found.")
        if m["sender_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="That isn't your post.")
        return user, m
        
    @app.get("/health")
    def health():
        return {"status": "ready"}
    
    @app.get("/")
    def home(request: Request, q: str = ""):
        sql = """SELECT messages.id, messages.message, messages.created_at,
                        messages.sender_id, messages.edited, users.username
                 FROM messages
                 JOIN users ON messages.sender_id = users.id"""
        params = ()
        if q:
            sql += " WHERE messages.message LIKE ?"
            params = (f"%{q}%",)
        sql += " ORDER BY messages.created_at DESC"
        with connect(request) as db:
            messages = db.execute(sql, params).fetchall()
        return templates.TemplateResponse(
            request,
            "home.html",
            {"messages": messages, "user": current_user(request), "q": q},
        )
    
    @app.get("/create_user")
    def create_user_page(request: Request):
        return templates.TemplateResponse(request, "create_user.html", {"error": None})

    @app.post("/create_user")
    def create_user(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
        confirm: str = Form(...),
    ):
        error = None
        if password != confirm:
            error = "Passwords do not match."
        else:
            with connect(request) as db:
                existing = db.execute(
                    "SELECT id FROM users WHERE username = ?", (username,)
                ).fetchone()
                if existing:
                    error = "That username is taken."
                else:
                    db.execute(
                        "INSERT INTO users (username, password) VALUES (?, ?)",
                        (username, password),
                    )
        if error:
            return templates.TemplateResponse(
                request, "create_user.html", {"error": error}, status_code=400
            )
        return RedirectResponse("/login", status_code=303)
    
    @app.get("/login")
    def login_page(request: Request):
        return templates.TemplateResponse(
            request, "login.html", {"error": None, "user": current_user(request)}
        )

    @app.post("/login")
    def login(request: Request, username: str = Form(...), password: str = Form(...)):
        with connect(request) as db:
            user = db.execute(
                "SELECT id FROM users WHERE username = ? AND password = ?",
                (username, password),
            ).fetchone()
        if user is None:
            return templates.TemplateResponse(
                request,
                "login.html",
                {"error": "Login failed. Check your username and password.", "user": None},
                status_code=401,
            )
        request.session["user_id"] = user["id"]
        return RedirectResponse("/", status_code=303)

    @app.get("/logout")
    def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/", status_code=303)

    @app.get("/create_message")
    def create_message_page(request: Request):
        user = current_user(request)
        if user is None:
            return RedirectResponse("/login", status_code=303)
        return templates.TemplateResponse(
            request, "create_message.html", {"user": user}
        )

    @app.post("/create_message")
    def create_message(request: Request, message: str = Form(...)):
        user = current_user(request)
        if user is None:
            return RedirectResponse("/login", status_code=303)
        with connect(request) as db:
            db.execute(
                "INSERT INTO messages (sender_id, message, created_at) "
                "VALUES (?, ?, datetime('now', 'localtime'))",
                (user["id"], message),
            )
        return RedirectResponse("/", status_code=303)

    @app.get("/edit/{message_id}")
    def edit_page(request: Request, message_id: int):
        user, m = owned_message(request, message_id)
        return templates.TemplateResponse(
            request, "edit_message.html", {"user": user, "m": m}
        )

    @app.post("/edit/{message_id}")
    def edit_message(request: Request, message_id: int, message: str = Form(...)):
        owned_message(request, message_id)
        with connect(request) as db:
            db.execute(
                "UPDATE messages SET message = ?, edited = 1 WHERE id = ?",
                (message, message_id),
            )
        return RedirectResponse("/", status_code=303)

    @app.post("/delete/{message_id}")
    def delete_message(request: Request, message_id: int):
        owned_message(request, message_id)
        with connect(request) as db:
            db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        return RedirectResponse("/", status_code=303)

    @app.get("/profile/{username}")
    def profile(request: Request, username: str):
        with connect(request) as db:
            author = db.execute(
                "SELECT id, username, bio FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if author is None:
                raise HTTPException(status_code=404, detail="No such member.")
            messages = db.execute(
                """SELECT id, message, created_at, sender_id, edited
                   FROM messages
                   WHERE sender_id = ?
                   ORDER BY created_at DESC
                   LIMIT 20""",
                (author["id"],),
            ).fetchall()
        user = current_user(request)
        return templates.TemplateResponse(
            request,
            "profile.html",
            {
                "user": user,
                "author": author,
                "messages": messages,
                "is_owner": user is not None and user["id"] == author["id"],
            },
        )

    @app.post("/profile/{username}")
    def update_bio(request: Request, username: str, bio: str = Form("")):
        user = current_user(request)
        if user is None:
            raise HTTPException(status_code=401, detail="Log in first.")
        if user["username"] != username:
            raise HTTPException(status_code=403, detail="That isn't your profile.")
        with connect(request) as db:
            db.execute("UPDATE users SET bio = ? WHERE id = ?", (bio, user["id"]))
        return RedirectResponse(f"/profile/{username}", status_code=303)
   
    return app


app = create_app()
