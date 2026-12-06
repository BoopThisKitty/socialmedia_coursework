import functools
import re
from datetime import datetime
from flask import (Blueprint, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from .db import get_db

bp = Blueprint('auth', __name__, url_prefix='/auth')

@bp.route('/register', methods=('GET', 'POST'))
def register():
    if request.method == 'POST':
        username = request.form['username'].strip().lower()
        email = request.form['email'].strip().lower()
        password = request.form['password']
        
        db = get_db()
        cur = db.cursor()
        error = None
        
        if not username:
            error = 'Требуется имя пользователя (никнейм).'
        elif not re.match(r'^[a-z0-9_]+$', username):
            error = 'Никнейм может содержать только английские буквы, цифры и _.'
        elif not email or '@' not in email or '.' not in email:
            error = 'Некорректный email.'
        elif not password:
            error = 'Требуется пароль.'
        
        if error is None:
            try:
                cur.execute('INSERT INTO users (username, email, password) VALUES (?, ?, ?) RETURNING id', 
                           (username, email, generate_password_hash(password)))
                user_id = cur.fetchone()[0]
                cur.execute('INSERT INTO profiles (user_id, first_name) VALUES (?, ?)', (user_id, username))
                db.commit()
                return redirect(url_for('auth.login'))
            except Exception as e:
                msg = str(e).lower()
                if 'email' in msg:
                    error = 'Этот email уже зарегистрирован.'
                elif 'username' in msg:
                    error = 'Этот @никнейм уже занят.'
                else:
                    error = f'Ошибка: {e}'
        
        flash(error)
    
    return render_template('auth/register.html')

@bp.route('/login', methods=('GET', 'POST'))
def login():
    if request.method == 'POST':
        login_value = request.form['username'].strip()
        if login_value.startswith('@'):
            login_value = login_value[1:]
        password = request.form['password']
        
        error = None
        user = get_db().cursor().execute(
            'SELECT * FROM users WHERE username = ? OR email = ?', 
            (login_value, login_value)
        ).fetchonemap()
        
        if user is None:
            error = 'Некорректное имя пользователя или email.'
        elif not check_password_hash(user['password'], password):
            error = 'Некорректный пароль.'
        
        if error is None:
            session.clear()
            session['user_id'] = user['id']
            session['news_last_seen'] = datetime.now()
            return redirect(url_for('feed.index'))
        
        flash(error)
    
    return render_template('auth/login.html')

@bp.before_app_request
def load_logged_in_user():
    g.user = None
    g.has_unread_news = False
    g.unread_messages = 0
    g.incoming_requests = 0
    g.lang = session.get('lang', 'ru')
    
    uid = session.get('user_id')
    if uid is None:
        return
    
    cur = get_db().cursor()
    g.user = cur.execute(
        'SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url '
        'FROM users u LEFT JOIN profiles p ON u.id = p.user_id WHERE u.id = ?',
        (uid,)
    ).fetchonemap()
    
    if g.user is None:
        session.clear()
        return
    
    row = cur.execute(
        'SELECT language FROM settings WHERE user_id = ?',
        (uid,)
    ).fetchone()
    if row and row[0] in ('ru', 'en'):
        g.lang = row[0]
    
    last_seen = session.get('news_last_seen')
    if isinstance(last_seen, datetime):
        g.has_unread_news = cur.execute(
            'SELECT FIRST 1 id FROM posts WHERE created > ? AND author_id != ?',
            (last_seen, g.user['id'])
        ).fetchone() is not None
    
    g.unread_messages = cur.execute('''
        SELECT COUNT(*) FROM messages m
        JOIN chat_members cm ON m.chat_id = cm.chat_id
        WHERE cm.user_id = ? AND m.sender_id != ? AND m.is_read = 0
    ''', (uid, uid)).fetchone()[0]
    
    g.incoming_requests = cur.execute(
        'SELECT COUNT(*) FROM friend_requests WHERE to_user_id = ? AND status = 0',
        (uid,)
    ).fetchone()[0]

@bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('feed.index'))

def login_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for('auth.login'))
        return view(**kwargs)
    return wrapped_view