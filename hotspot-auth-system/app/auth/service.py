from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db


class AuthError(Exception):
    pass


def create_user(username, password, is_admin=False):
    if not username or not password:
        raise AuthError("Username and password are required")
    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        raise AuthError(f"User '{username}' already exists")
    password_hash = generate_password_hash(password)
    cur = db.execute(
        "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
        (username, password_hash, int(is_admin)),
    )
    db.commit()
    return cur.lastrowid


def verify_user(username, password):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        return None
    if row["disabled"]:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return dict(row)


def get_user(user_id):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_users():
    db = get_db()
    rows = db.execute("SELECT id, username, is_admin, disabled, created_at FROM users ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def set_disabled(user_id, disabled):
    db = get_db()
    db.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(disabled), user_id))
    db.commit()


def delete_user(user_id):
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()


def reset_password(user_id, new_password):
    db = get_db()
    db.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user_id),
    )
    db.commit()


def any_admin_exists():
    db = get_db()
    row = db.execute("SELECT id FROM users WHERE is_admin = 1 LIMIT 1").fetchone()
    return row is not None
