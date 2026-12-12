"""Password compatibility for existing bcrypt and Werkzeug hashes."""

import bcrypt
from werkzeug.security import check_password_hash, generate_password_hash


def verify(stored, password):
    try:
        if stored.startswith("$2"):
            return bcrypt.checkpw(password.encode(), stored.encode())
        return check_password_hash(stored, password)
    except ValueError:
        return False


def hash_password(password):
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ValueError("Use 10 to 128 characters")
    return generate_password_hash(password)
