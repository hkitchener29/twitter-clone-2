"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
from fastapi import FastAPI, Request, Form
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
    app.add_middleware(SessionMiddleware, secret_key="change-this-to-any-long-random-string")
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
        
    @app.get("/health")
    def health():
        return {"status": "ready"}
    
    @app.get("/")
    def home(request: Request):
        with connect(request) as db:
            messages = db.execute(
                """SELECT messages.id, messages.message, messages.created_at, users.username
                   FROM messages
                   JOIN users ON messages.sender_id = users.id
                   ORDER BY messages.created_at DESC"""
            ).fetchall()
            return templates.TemplateResponse(
                request, "home.html", {"messages": messages, "user": current_user(request)}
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
    
    return app


app = create_app()
