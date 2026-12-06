import re
from flask import Blueprint, flash, g, redirect, render_template, request, url_for, session
from werkzeug.security import check_password_hash, generate_password_hash
from .db import get_db
from .auth import login_required

bp = Blueprint('settings', __name__, url_prefix='/settings')

def _ensure_settings(cur, user_id):
    row = cur.execute('SELECT * FROM settings WHERE user_id = ?', (user_id,)).fetchonemap()
    if row is None:
        cur.execute('INSERT INTO settings (user_id) VALUES (?)', (user_id,))
        row = cur.execute('SELECT * FROM settings WHERE user_id = ?', (user_id,)).fetchonemap()
    return row

@bp.route('/', methods=('GET', 'POST'))
@login_required
def index():
    db = get_db()
    cur = db.cursor()
    uid = g.user['id']
    settings = _ensure_settings(cur, uid)

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'language':
            language = request.form.get('language', 'ru')
            if language not in ('ru', 'en'):
                language = 'ru'
            session['lang'] = language
            g.lang = language
            cur.execute('UPDATE settings SET language = ? WHERE user_id = ?', (language, uid))
            db.commit()
            flash('Язык интерфейса сохранён.')
            return redirect(url_for('settings.index'))

        if action == 'username':
            new_username = request.form.get('username', '').strip().lower().lstrip('@')
            password = request.form.get('password', '')
            user = cur.execute('SELECT password FROM users WHERE id = ?', (uid,)).fetchone()

            if not user or not check_password_hash(user[0], password):
                flash('Неверный пароль.')
            elif not new_username:
                flash('Введите новый никнейм.')
            elif not re.match(r'^[a-z0-9_]+$', new_username):
                flash('Никнейм может содержать только английские буквы, цифры и _.')
            elif new_username == g.user['username']:
                flash('Это и так ваш текущий никнейм.')
            elif cur.execute('SELECT 1 FROM users WHERE username = ? AND id <> ?', (new_username, uid)).fetchone():
                flash('Этот @никнейм уже занят.')
            else:
                cur.execute('UPDATE users SET username = ? WHERE id = ?', (new_username, uid))
                db.commit()
                flash('Никнейм изменён.')
                return redirect(url_for('settings.index'))

            return redirect(url_for('settings.index'))

        if action == 'password':
            old_password = request.form.get('old_password', '')
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')
            user = cur.execute('SELECT password FROM users WHERE id = ?', (uid,)).fetchone()

            if not user or not check_password_hash(user[0], old_password):
                flash('Старый пароль указан неверно.')
            elif len(new_password) < 4:
                flash('Новый пароль слишком короткий.')
            elif new_password != confirm_password:
                flash('Новые пароли не совпадают.')
            else:
                cur.execute('UPDATE users SET password = ? WHERE id = ?', (generate_password_hash(new_password), uid))
                db.commit()
                flash('Пароль изменён.')
                return redirect(url_for('settings.index'))

        if action == 'privacy':
            privacy_profile = 1 if request.form.get('privacy_profile') else 0
            privacy_comments = 1 if request.form.get('privacy_comments') else 0
            cur.execute(
                'UPDATE settings SET privacy_profile = ?, privacy_comments = ? WHERE user_id = ?',
                (privacy_profile, privacy_comments, uid)
            )
            db.commit()
            flash('Настройки приватности сохранены.')
            return redirect(url_for('settings.index'))

        if action == 'blacklist_add':
            username = request.form.get('username', '').strip().lstrip('@')
            if not username:
                flash('Введите никнейм пользователя.')
            else:
                target = cur.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
                if not target:
                    flash('Пользователь не найден.')
                elif target[0] == uid:
                    flash('Нельзя заблокировать себя.')
                else:
                    target_id = target[0]
                    try:
                        cur.execute('INSERT INTO blacklist (user_id, blocked_user_id) VALUES (?, ?)', (uid, target_id))
                    except Exception:
                        flash('Этот пользователь уже в чёрном списке.')
                        return redirect(url_for('settings.index'))
                    cur.execute(
                        'DELETE FROM friends WHERE (user_id = ? AND friend_id = ?) OR (user_id = ? AND friend_id = ?)',
                        (uid, target_id, target_id, uid)
                    )
                    cur.execute(
                        'DELETE FROM friend_requests WHERE (from_user_id = ? AND to_user_id = ?) OR (from_user_id = ? AND to_user_id = ?)',
                        (uid, target_id, target_id, uid)
                    )
                    cur.execute(
                        'DELETE FROM subscriptions WHERE (subscriber_id = ? AND target_user_id = ?) OR (subscriber_id = ? AND target_user_id = ?)',
                        (uid, target_id, target_id, uid)
                    )
                    db.commit()
                    flash('Пользователь добавлен в чёрный список, дружба и заявки удалены.')

            return redirect(url_for('settings.index'))

        if action == 'blacklist_remove':
            block_id = request.form.get('id', type=int)
            if block_id:
                cur.execute('DELETE FROM blacklist WHERE id = ? AND user_id = ?', (block_id, uid))
                db.commit()
                flash('Пользователь удалён из чёрного списка.')
            return redirect(url_for('settings.index'))

        if action == 'delete_account':
            password = request.form.get('password', '')
            user = cur.execute('SELECT password FROM users WHERE id = ?', (uid,)).fetchone()
            if not user or not check_password_hash(user[0], password):
                flash('Неверный пароль. Аккаунт не удалён.')
            else:
                cur.execute('DELETE FROM users WHERE id = ?', (uid,))
                db.commit()
                session.clear()
                flash('Ваш аккаунт был успешно и безвозвратно удалён.')
                return redirect(url_for('feed.index'))
            return redirect(url_for('settings.index'))

    blacklist = cur.execute('''
        SELECT b.id, u.id AS user_id, u.username, p.first_name, p.last_name, p.avatar_url
          FROM blacklist b
          JOIN users u ON b.blocked_user_id = u.id
     LEFT JOIN profiles p ON u.id = p.user_id
         WHERE b.user_id = ?
      ORDER BY b.created_at DESC
    ''', (uid,)).fetchallmap()

    return render_template('settings/index.html', settings=settings, blacklist=blacklist)