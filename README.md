# FastAPI Todo API

A learning project built with FastAPI. It provides a task-management API with
user registration, JWT authentication, and role-based access for users and
administrators.

## Project structure

- `main.py` creates the FastAPI application, configures CORS, and registers the
  API routers.
- `routers/` contains the todo, authentication, and admin endpoints.
- `models/` defines the SQLAlchemy models for todos, users, and roles.
- `database.py` configures SQLAlchemy to use the local `todosapp.db` SQLite
  database.
- `alembic/` contains database migration configuration and revisions.
- `seeders/` contains scripts that add the default roles and admin account.
- `enums/roles.py` maps Admin and User roles to their numeric IDs.

## Run locally

Install sqlite3 in the device and set environment variable PATH

if linux install python3-sqlite driver along with it

```powershell
pip install pysqlite3
```

From this directory, install the dependencies and start the development server:

```powershell
py -3.10 -m venv fastapienv (set python version to 3.10 while creating verrtual environment)
fastapienv\Scripts\activate.bat (for windows)
source fastapienv\Scripts\activate (for linux)
pip install -r requirements.txt (install packages)
pip install alembic (install alembic package)
python -m alembic upgrade head (db migration ececution)
python -m seeders.database_seeder (seeding master table data and adding default admin user)
uvicorn main:app --reload (run the app, by default in localhost port 8000)
```

The interactive API documentation is available at
[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs); ReDoc is available at
[http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc).

## Authentication

Most endpoints require a JWT bearer token. Create an account with
`POST /auth/signin`, then use `POST /auth/login` with form fields `username`
and `password` to obtain an access token and a refresh token. Send the access
token on protected requests as:

```http
Authorization: Bearer <access_token>
```

Access tokens expire after 20 minutes. Refresh tokens expire after 7 days.
When the access token expires, call `POST /auth/refresh` with the refresh
token to receive a new pair. Each refresh revokes the previous refresh token,
so the client must store the new one. `POST /auth/logout` revokes the current
refresh token.

The sign-in request accepts a `role` field, but
new accounts are currently always assigned the User role. Admins can view all
todos and manage user roles; regular users can access only their own todos.

## API endpoints

### Authentication

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/auth/signin` | Create a user account. Accepts JSON fields `username`, `email`, `first_name`, `last_name`, `password`, and `role`. |
| `POST` | `/auth/login` | Verify form-encoded `username` and `password`, then return `access_token`, `refresh_token`, and `token_type`. |
| `POST` | `/auth/refresh` | Exchange a JSON `refresh_token` for a new access token and a rotated refresh token. |
| `POST` | `/auth/logout` | Revoke the JSON `refresh_token`. Returns `204 No Content`. |
| `GET` | `/auth/get_current_user` | Validate the access token and return the current user's details. |

### Todos

All todo endpoints require authentication. Todo request bodies contain
`title`, `description`, `priority`, and `complete`. Titles must be at least 3
characters; descriptions must be 3–100 characters; priority must be between 1
and 5.

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | List the caller's todos; admins see all todos. |
| `GET` | `/todo/{todo_id}` | Get a todo the caller owns; admins can get any todo. |
| `POST` | `/todo` | Create a todo owned by the caller. Returns `201 Created`. |
| `PUT` | `/todo/{todo_id}` | Replace a todo's fields and return the updated todo. Returns `200 OK`. |
| `DELETE` | `/todo/{todo_id}` | Delete a todo the caller owns; admins can delete any todo. Returns `204 No Content`. |

### Admin

These endpoints require an admin bearer token.

| Method | Path | Description |
| --- | --- | --- |
| `PATCH` | `/admin/update_role/{user_id}` | Change a user's role with a JSON body such as `{"role": "Admin"}` or `{"role": "User"}`. |
| `PATCH` | `/admin/user_list` | List all users. |

## Configuration notes

- The JWT signing key and default admin account are currently hard-coded for
  development. Will be integrating with environment variables later

## Changelog

Do check the app version changes -> [Changelog](https://github.com/deepak0023/fastapi/blob/main/CHANGELOG.md) 
