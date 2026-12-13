"""
Autentikasi — PostgreSQL (Supabase) lewat core.db. Token sesi disimpan sebagai hash SHA-256.
"""

import hashlib
import secrets
import string
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerifyMismatchError

from core.db import dict_from_row, get_connection

_password_hasher = PasswordHasher()


def get_db_connection():
    """Koneksi DB (SQLite atau Postgres sesuai .env)."""
    return get_connection()


def _verify_legacy_sha256_password(password: str, password_hash: str) -> bool:
    """Verifikasi hash lama (SHA256 + salt per user) untuk migrasi bertahap."""
    try:
        salt, pwd_hash = password_hash.split('$', 1)
        if salt.startswith('argon2') or len(salt) != 64:
            return False
        return hashlib.sha256((salt + password).encode()).hexdigest() == pwd_hash
    except Exception:
        return False


def hash_password(password: str) -> str:
    """Hash password dengan Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verifikasi password (Argon2id atau hash SHA256 legacy)."""
    if not password_hash:
        return False
    if password_hash.startswith('$argon2'):
        try:
            _password_hasher.verify(password_hash, password)
            return True
        except (VerifyMismatchError, InvalidHash):
            return False
    return _verify_legacy_sha256_password(password, password_hash)


def password_hash_needs_upgrade(password_hash: str) -> bool:
    """True jika hash perlu di-upgrade ke Argon2id (legacy atau parameter usang)."""
    if not password_hash or not password_hash.startswith('$argon2'):
        return True
    return _password_hasher.check_needs_rehash(password_hash)


def hash_token(token: str) -> str:
    """SHA-256 (hex) dari token sesi. Database hanya menyimpan hash ini, bukan token aslinya."""
    return hashlib.sha256((token or '').encode('utf-8')).hexdigest()


def generate_token(length: int = 64) -> str:
    """Generate secure session token"""
    characters = string.ascii_letters + string.digits
    return ''.join(secrets.choice(characters) for _ in range(length))


def signup(email: str, username: str, password: str, full_name: str = '') -> dict:
    """Register new user"""
    try:
        # Validate input
        if not email or not username or not password:
            return {'success': False, 'error': 'Missing required fields'}

        if len(password) < 8:
            return {'success': False, 'error': 'Password minimal 8 karakter'}

        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Check if email already exists
            cursor.execute('SELECT id FROM users WHERE email = %s', (email,))
            if cursor.fetchone():
                return {'success': False, 'error': 'Email already registered'}

            # Check if username already exists
            cursor.execute('SELECT id FROM users WHERE username = %s', (username,))
            if cursor.fetchone():
                return {'success': False, 'error': 'Username already taken'}

            # Create user (is_active/is_admin eksplisit: hindari NULL/default yang beda SQLite vs Postgres)
            password_hash = hash_password(password)
            cursor.execute(
                """
                INSERT INTO users (email, username, password_hash, is_admin, is_active)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
            """,
                (email, username, password_hash, False, True),
            )

            user_id = cursor.fetchone()[0]

            # Create user profile
            cursor.execute(
                """
                INSERT INTO user_profiles (user_id, full_name)
                VALUES (%s, %s)
            """,
                (user_id, full_name),
            )

            # Create session token
            token = generate_token()
            expires_at = datetime.utcnow() + timedelta(days=30)
            cursor.execute(
                """
                INSERT INTO sessions (user_id, token, expires_at)
                VALUES (%s, %s, %s)
            """,
                (user_id, hash_token(token), expires_at.strftime('%Y-%m-%d %H:%M:%S')),
            )

            # Get user info
            cursor.execute(
                """
                SELECT u.id, u.username, u.email, p.full_name
                FROM users u
                LEFT JOIN user_profiles p ON u.id = p.user_id
                WHERE u.id = %s
            """,
                (user_id,),
            )
            row_u = cursor.fetchone()
            user = dict_from_row(cursor, row_u)

        return {
            'success': True,
            'user': user,
            'token': token,
            'expires_in': 30 * 24 * 60 * 60,  # 30 days in seconds
        }

    except Exception as e:
        return {'success': False, 'error': str(e)}


def login(email: str, password: str) -> dict:
    """Login user"""
    try:
        if not email or not password:
            return {'success': False, 'error': 'Email and password required'}

        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Find user by email
            cursor.execute(
                """
                SELECT u.id, u.email, u.username, u.password_hash, u.is_admin, p.full_name
                FROM users u
                LEFT JOIN user_profiles p ON u.id = p.user_id
                WHERE u.email = %s AND CAST(u.is_active AS INTEGER) = 1
            """,
                (email,),
            )

            row = cursor.fetchone()
            if not row:
                return {'success': False, 'error': 'Username dan password salah'}

            user = dict_from_row(cursor, row)
            password_hash = user.pop('password_hash')

            # Verify password
            if not verify_password(password, password_hash):
                return {'success': False, 'error': 'Username dan password salah'}

            if password_hash_needs_upgrade(password_hash):
                cursor.execute(
                    'UPDATE users SET password_hash = %s WHERE id = %s',
                    (hash_password(password), user['id']),
                )

            # Create session token
            token = generate_token()
            expires_at = datetime.utcnow() + timedelta(days=30)
            cursor.execute(
                """
                INSERT INTO sessions (user_id, token, expires_at)
                VALUES (%s, %s, %s)
            """,
                (user['id'], hash_token(token), expires_at.strftime('%Y-%m-%d %H:%M:%S')),
            )

        return {
            'success': True,
            'user': user,
            'token': token,
            'expires_in': 30 * 24 * 60 * 60,  # 30 days in seconds
        }

    except Exception as e:
        return {'success': False, 'error': str(e)}


def verify_token(token: str) -> dict:
    """Verify session token and return user info"""
    try:
        if not token:
            return {'valid': False, 'user': None}

        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Find session by token
            cursor.execute(
                """
                SELECT u.id, u.username, u.email, u.is_admin, p.full_name, s.expires_at
                FROM sessions s
                JOIN users u ON s.user_id = u.id
                LEFT JOIN user_profiles p ON u.id = p.user_id
                WHERE s.token = %s AND s.expires_at > NOW()
                  AND CAST(u.is_active AS INTEGER) = 1
            """,
                (hash_token(token),),
            )

            row = cursor.fetchone()
            if not row:
                return {'valid': False, 'user': None}
            user = dict_from_row(cursor, row)
            user.pop('expires_at', None)
            return {'valid': True, 'user': user}

    except Exception as e:
        return {'valid': False, 'error': str(e)}


def logout(token: str) -> dict:
    """Delete session token"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM sessions WHERE token = %s', (hash_token(token),))

        return {'success': True}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_user_by_id(user_id: int) -> dict:
    """Get user info by ID"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT u.id, u.username, u.email, u.is_admin, p.full_name, p.avatar_url, p.bio, p.phone
                FROM users u
                LEFT JOIN user_profiles p ON u.id = p.user_id
                WHERE u.id = %s AND CAST(u.is_active AS INTEGER) = 1
            """,
                (user_id,),
            )

            row = cursor.fetchone()
            if not row:
                return None
            return dict_from_row(cursor, row)

    except Exception:
        return None


def update_user_profile(
    user_id: int, full_name: str = None, bio: str = None, avatar_url: str = None, phone: str = None
) -> dict:
    """Update user profile"""
    try:
        updates = []
        values = []

        if full_name is not None:
            updates.append('full_name = %s')
            values.append(full_name)
        if bio is not None:
            updates.append('bio = %s')
            values.append(bio)
        if avatar_url is not None:
            updates.append('avatar_url = %s')
            values.append(avatar_url)
        if phone is not None:
            updates.append('phone = %s')
            values.append(phone)

        if not updates:
            return {'success': True}

        updates.append('updated_at = CURRENT_TIMESTAMP')
        values.append(user_id)

        with get_db_connection() as conn:
            cursor = conn.cursor()
            query = f'UPDATE user_profiles SET {", ".join(updates)} WHERE user_id = %s'
            cursor.execute(query, values)

        return {'success': True}

    except Exception as e:
        return {'success': False, 'error': str(e)}


def update_password(user_id: int, old_password: str, new_password: str) -> dict:
    """Update user password"""
    try:
        if not old_password or not new_password:
            return {'success': False, 'error': 'Both passwords required'}

        if len(new_password) < 6:
            return {'success': False, 'error': 'New password must be at least 6 characters'}

        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Get current password hash
            cursor.execute('SELECT password_hash FROM users WHERE id = %s', (user_id,))
            row = cursor.fetchone()

            if not row:
                return {'success': False, 'error': 'User not found'}

            # Verify old password
            if not verify_password(old_password, row[0]):
                return {'success': False, 'error': 'Invalid current password'}

            # Update to new password
            new_hash = hash_password(new_password)
            cursor.execute('UPDATE users SET password_hash = %s WHERE id = %s', (new_hash, user_id))

        return {'success': True}

    except Exception as e:
        return {'success': False, 'error': str(e)}
