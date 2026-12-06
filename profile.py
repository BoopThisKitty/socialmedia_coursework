import os
from PIL import Image
from flask import (Blueprint, flash, redirect, render_template, url_for, request, current_app, g)
from werkzeug.utils import secure_filename
from .db import get_db
from .feed import _load_comments, _load_feed
from .auth import login_required

bp = Blueprint('profile', __name__, url_prefix='/profile')

@bp.route('/<int:user_id>')
def view(user_id):
    cur = get_db().cursor()
    
    if g.user and g.user['id'] != user_id:
        s = cur.execute(
            'SELECT privacy_profile FROM settings WHERE user_id = ?',
            (user_id,)
        ).fetchone()
        if s and s[0]:
            is_friend = cur.execute(
                'SELECT 1 FROM friends WHERE user_id = ? AND friend_id = ?',
                (user_id, g.user['id'])
            ).fetchone()
            if not is_friend:
                flash('Профиль скрыт настройками приватности.')
                return redirect(url_for('feed.index'))
        
        blocked = cur.execute(
            'SELECT 1 FROM blacklist WHERE user_id = ? AND blocked_user_id = ?',
            (user_id, g.user['id'])
        ).fetchone()
        if blocked:
            flash('Профиль недоступен.')
            return redirect(url_for('feed.index'))
    
    profile = cur.execute(
        'SELECT p.*, u.username FROM profiles p '
        'JOIN users u ON p.user_id = u.id WHERE p.user_id = ?',
        (user_id,)
    ).fetchonemap()
    
    if profile is None:
        flash('Пользователь не найден.')
        return redirect(url_for('feed.index'))
    
    entries = _load_feed(cur, user_id=user_id, personal_only=True)
    
    friends_count = cur.execute(
        'SELECT COUNT(*) FROM friends WHERE user_id = ?', (user_id,)
    ).fetchone()[0]
    
    subscribers_count = cur.execute(
        'SELECT COUNT(*) FROM subscriptions WHERE target_user_id = ?', (user_id,)
    ).fetchone()[0]
    
    friends_list = cur.execute(
        'SELECT u.id, COALESCE(p.first_name, u.username) AS name, p.avatar_url '
        'FROM friends f JOIN users u ON f.friend_id = u.id '
        'LEFT JOIN profiles p ON u.id = p.user_id '
        'WHERE f.user_id = ? ROWS 1 TO 6', (user_id,)
    ).fetchallmap()
    
    subscribers_list = cur.execute(
        'SELECT u.id, COALESCE(p.first_name, u.username) AS name, p.avatar_url '
        'FROM subscriptions s JOIN users u ON s.subscriber_id = u.id '
        'LEFT JOIN profiles p ON u.id = p.user_id '
        'WHERE s.target_user_id = ? ROWS 1 TO 6', (user_id,)
    ).fetchallmap()
    
    is_friend = has_incoming_req = has_outgoing_req = is_subscribed = False
    incoming_req_id = None
    
    if g.user and g.user['id'] != user_id:
        uid = g.user['id']
        is_friend = cur.execute(
            'SELECT 1 FROM friends WHERE user_id = ? AND friend_id = ?',
            (uid, user_id)
        ).fetchone() is not None
        
        req = cur.execute(
            'SELECT id FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 0',
            (user_id, uid)
        ).fetchone()
        if req:
            has_incoming_req = True
            incoming_req_id = req[0]
        
        has_outgoing_req = cur.execute(
            'SELECT 1 FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 0',
            (uid, user_id)
        ).fetchone() is not None
        
        is_subscribed = cur.execute(
            'SELECT 1 FROM subscriptions WHERE subscriber_id = ? AND target_user_id = ?',
            (uid, user_id)
        ).fetchone() is not None
    
    return render_template(
        'profile/view.html',
        profile=profile, 
        posts=entries,
        comments_by_post=_load_comments(cur, [e['id'] for e in entries]),
        is_friend=is_friend,
        has_incoming_req=has_incoming_req,
        has_outgoing_req=has_outgoing_req,
        is_subscribed=is_subscribed,
        incoming_req_id=incoming_req_id,
        friends_count=friends_count,
        subscribers_count=subscribers_count,
        friends_list=friends_list,
        subscribers_list=subscribers_list,
    )

@bp.route('/edit', methods=('GET', 'POST'))
@login_required
def edit():
    user_id = g.user['id']
    db = get_db()
    cur = db.cursor()
    profile = cur.execute('SELECT * FROM profiles WHERE user_id = ?', (user_id,)).fetchonemap()
    
    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        city = request.form.get('city', '').strip()
        status = request.form.get('status', '').strip()
        birth_date = request.form.get('birth_date') or None
        
        avatar_url = profile['avatar_url']
        cover_url = profile['cover_url']
        
        if request.form.get('delete_avatar') == '1':
            avatar_url = None
        else:
            avatar = request.files.get('avatar')
            if avatar and avatar.filename:
                filename = secure_filename(avatar.filename)
                unique_name = f"avatar_{user_id}_{filename}"
                save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_name)
                avatar.save(save_path)
                try:
                    img = Image.open(save_path).resize((200, 200), Image.Resampling.NEAREST).convert('RGB')
                    unique_name = unique_name.rsplit('.', 1)[0] + '.jpg'
                    save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_name)
                    img.save(save_path, "JPEG", quality=30)
                except Exception as e:
                    print(f"Ошибка пикселизации аватара: {e}")
                avatar_url = url_for('static', filename=f'uploads/{unique_name}')
        
        if request.form.get('delete_cover') == '1':
            cover_url = None
        else:
            cover = request.files.get('cover')
            if cover and cover.filename:
                filename = secure_filename(cover.filename)
                unique_name = f"cover_{user_id}_{filename}"
                save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_name)
                cover.save(save_path)
                try:
                    img = Image.open(save_path)
                    ratio = 900 / img.width
                    img = img.resize((900, int(img.height * ratio)), Image.Resampling.NEAREST).convert('RGB')
                    unique_name = unique_name.rsplit('.', 1)[0] + '.jpg'
                    save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_name)
                    img.save(save_path, "JPEG", quality=35)
                except Exception as e:
                    print(f"Ошибка пикселизации обложки: {e}")
                cover_url = url_for('static', filename=f'uploads/{unique_name}')
        
        cur.execute(
            'UPDATE profiles SET first_name = ?, last_name = ?, city = ?, status = ?, '
            'birth_date = ?, avatar_url = ?, cover_url = ? WHERE user_id = ?',
            (first_name, last_name, city, status, birth_date, avatar_url, cover_url, user_id)
        )
        db.commit()
        flash('Профиль успешно обновлён!')
        return redirect(url_for('profile.view', user_id=user_id))
    
    return render_template('profile/edit.html', profile=profile)