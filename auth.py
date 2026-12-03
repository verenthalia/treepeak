"""Login dan Hak Akses
"""
from __future__ import annotations
import os, json, tempfile, hmac, threading
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError,VerificationError
from config import BASE_DIR, CLOUD_MODE, ALLOW_SIGNUP, ADMIN_SIGNUP_CODE

PRIVATE=BASE_DIR/'.private'
USERS=PRIVATE/'users.json'
hasher=PasswordHasher()
_registration_lock = threading.Lock()

def _read(path):
    if not path.exists():return []
    with path.open('r',encoding='utf-8') as f:return json.load(f)

def _write(path,rows):
    PRIVATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=PRIVATE,prefix='.auth_tmp_')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(rows,f,indent=2);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def account_count():
    if CLOUD_MODE:
        from cloud_storage import engine
        from sqlalchemy import text
        with engine().connect() as con:
            return con.execute(text('SELECT COUNT(*) FROM app_users')).scalar_one()
    return len(_read(USERS))

def register(username,email,password,role='viewer'):
    username=username.strip();email=email.strip().lower()
    if not 3<=len(username)<=64:raise ValueError('Username harus 3–64 karakter.')
    if '@' not in email or '.' not in email.split('@')[-1]:raise ValueError('Email tidak valid.')
    if len(password)<10:raise ValueError('Password minimal 10 karakter.')
    if role not in ('admin','viewer'):raise ValueError('Role tidak dikenal.')
    if CLOUD_MODE:
        if len(email)>254 or len(password)>1024:
            raise ValueError('Email/password terlalu panjang.')
        from cloud_storage import engine
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        try:
            with engine().begin() as con:
                con.execute(text('''INSERT INTO app_users(username,email,password_hash,role)
                    VALUES(:u,:e,:h,:r)'''), {'u':username,'e':email,'h':hasher.hash(password),'r':role})
        except IntegrityError as exc:
            raise ValueError('Username/email sudah terdaftar.') from exc
        return
    with _registration_lock:
        users = _read(USERS)
        if any(u['username'].lower() == username.lower() or u['email'] == email for u in users):
            raise ValueError('Username/email sudah terdaftar.')
        users.append({'username': username, 'email': email, 'hash': hasher.hash(password),
                      'role': role, 'active': True})
        _write(USERS, users)


def _admin_signup_code():
    if CLOUD_MODE:
        import streamlit as st
        try:
            value = st.secrets['ADMIN_SIGNUP_CODE']
        except (FileNotFoundError, KeyError):
            return ''
        return value.strip() if isinstance(value, str) else ''
    return ADMIN_SIGNUP_CODE.strip()


def admin_signup_enabled():
    return len(_admin_signup_code()) >= (32 if CLOUD_MODE else 9)


def register_web(username, email, password, role='viewer', invitation_code=''):
    """Untrusted web registration: authorize the requested role on the server."""
    if not ALLOW_SIGNUP:
        raise ValueError('Pendaftaran akun sedang dinonaktifkan.')
    if role not in ('viewer', 'admin'):
        raise ValueError('Role tidak dikenal.')
    if role == 'admin':
        expected_code = _admin_signup_code()
        if len(expected_code) < (32 if CLOUD_MODE else 9):
            raise ValueError('Pendaftaran Admin belum diaktifkan oleh pengelola.')
        if not hmac.compare_digest(invitation_code.strip().encode('utf-8'), expected_code.encode('utf-8')):
            raise ValueError('Kode pendaftaran Admin tidak valid.')
    register(username, email, password, role)


def login(username,password):
    if CLOUD_MODE:
        if len(username)>64 or len(password)>1024:
            return None
        from cloud_storage import engine
        from sqlalchemy import text
        with engine().connect() as con:
            row = con.execute(text('SELECT username, role, active, password_hash AS hash FROM app_users WHERE username=:u'), {'u':username.strip()}).mappings().first()
        users = [row] if row else []
    else:
        users = _read(USERS)
    for u in users:
        if u['username'].lower()!=username.strip().lower() or not u.get('active'):continue
        try:
            if hasher.verify(u['hash'],password):
                return {'username':u['username'],'role':u['role']}
        except (VerifyMismatchError,VerificationError):pass
    return None
