import os
from datetime import datetime
from flask import (Blueprint, flash, g, redirect, render_template,
                   request, url_for, current_app)
from werkzeug.utils import secure_filename
from PIL import Image
from .db import get_db
from .auth import login_required
from .feed import _load_comments

bp = Blueprint('communities', __name__, url_prefix='/communities')


def _save_avatar(file, uid):
    if not file or not file.filename:
        return None
    filename = secure_filename(file.filename)
    unique = f"community_{uid}_{int(datetime.now().timestamp())}_{filename}"
    save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
    file.save(save_path)
    try:
        img = Image.open(save_path).resize((200, 200), Image.Resampling.NEAREST).convert('RGB')
        unique = unique.rsplit('.', 1)[0] + '.jpg'
        save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
        img.save(save_path, 'JPEG', quality=60)
    except Exception:
        pass
    return url_for('static', filename=f'uploads/{unique}')


def _save_cover(file, uid):
    if not file or not file.filename:
        return None
    filename = secure_filename(file.filename)
    unique = f"community_cover_{uid}_{int(datetime.now().timestamp())}_{filename}"
    save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
    file.save(save_path)
    try:
        img = Image.open(save_path)
        ratio = 900 / img.width
        img = img.resize((900, int(img.height * ratio)), Image.Resampling.NEAREST).convert('RGB')
        unique = unique.rsplit('.', 1)[0] + '.jpg'
        save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
        img.save(save_path, 'JPEG', quality=35)
    except Exception:
        pass
    return url_for('static', filename=f'uploads/{unique}')


@bp.route('/')
def index():
    cur = get_db().cursor()
    q = request.args.get('q', '').strip()
    base = '''
        SELECT c.*,
               (SELECT COUNT(*) FROM community_members WHERE community_id = c.id) AS members_count,
               (SELECT COUNT(*) FROM posts WHERE community_id = c.id) AS posts_count
          FROM communities c
    '''
    if q:
        communities = cur.execute(
            base + ' WHERE c.name LIKE ? ORDER BY c.created_at DESC ROWS 1 TO 50',
            (f'%{q}%',)
        ).fetchallmap()
    else:
        communities = cur.execute(base + ' ORDER BY c.created_at DESC').fetchallmap()

    return render_template('communities/index.html',
                           communities=communities, query=q)


@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('Название обязательно.')
            return render_template('communities/create.html')

        avatar_url = _save_avatar(request.files.get('avatar'), g.user['id'])
        cover_url = _save_cover(request.files.get('cover'), g.user['id'])

        db = get_db(); cur = db.cursor()
        cur.execute(
            'INSERT INTO communities (name, description, avatar_url, cover_url) '
            'VALUES (?, ?, ?, ?) RETURNING id',
            (name, description, avatar_url, cover_url)
        )
        cid = cur.fetchone()[0]
        cur.execute(
            'INSERT INTO community_members (community_id, user_id, role) VALUES (?, ?, 1)',
            (cid, g.user['id'])
        )
        db.commit()
        flash('Сообщество создано!')
        return redirect(url_for('communities.view', community_id=cid))
    return render_template('communities/create.html')


@bp.route('/<int:community_id>', methods=('GET', 'POST'))
def view(community_id):
    db = get_db(); cur = db.cursor()
    community = cur.execute('SELECT * FROM communities WHERE id = ?', (community_id,)).fetchonemap()
    if not community:
        flash('Сообщество не найдено.')
        return redirect(url_for('communities.index'))

    is_member = is_admin = False
    if g.user:
        m = cur.execute(
            'SELECT role FROM community_members WHERE community_id = ? AND user_id = ?',
            (community_id, g.user['id'])
        ).fetchone()
        if m:
            is_member = True
            is_admin = (m[0] == 1)

    if request.method == 'POST':
        if not g.user:
            return redirect(url_for('auth.login'))
        if not is_member:
            flash('Только участники могут публиковать.')
            return redirect(url_for('communities.view', community_id=community_id))

        body = request.form.get('body', '').strip()
        if not body:
            flash('Текст обязателен.')
            return redirect(url_for('communities.view', community_id=community_id))

        media_url = request.form.get('media_url', '').strip() or None
        media_file = request.files.get('media_file')
        if media_file and media_file.filename:
            filename = secure_filename(media_file.filename)
            unique = f"cpost_{g.user['id']}_{int(datetime.now().timestamp())}_{filename}"
            save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
            media_file.save(save_path)
            media_url = url_for('static', filename=f'uploads/{unique}')

        cur.execute(
            'INSERT INTO posts (body, author_id, media_url, community_id) VALUES (?, ?, ?, ?)',
            (body, g.user['id'], media_url, community_id)
        )
        db.commit()
        flash('Запись опубликована!')
        return redirect(url_for('communities.view', community_id=community_id))

    rows = cur.execute('''
        SELECT p.*, COALESCE(pr.first_name, u.username) AS author_first_name,
               pr.last_name AS author_last_name, pr.avatar_url AS author_avatar,
               (SELECT COUNT(*) FROM likes    WHERE post_id = p.id) AS likes_count,
               (SELECT COUNT(*) FROM comments WHERE post_id = p.id) AS comments_count,
               (SELECT COUNT(*) FROM reposts  WHERE post_id = p.id) AS reposts_count,
               (SELECT COUNT(*) FROM reposts  WHERE post_id = p.id AND user_id = ?) AS user_reposted
          FROM posts p
          JOIN users u ON p.author_id = u.id
     LEFT JOIN profiles pr ON u.id = pr.user_id
         WHERE p.community_id = ?
      ORDER BY p.created DESC
    ''', (g.user['id'] if g.user else -1, community_id)).fetchallmap()

    posts = []
    for r in rows:
        p = {k.lower(): v for k, v in r.items()}
        p['entry_id'] = p['id']
        p['is_repost'] = 0
        posts.append(p)

    all_members = cur.execute('''
        SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url,
               cm.role, cm.joined_at
          FROM community_members cm
          JOIN users u ON cm.user_id = u.id
     LEFT JOIN profiles p ON u.id = p.user_id
         WHERE cm.community_id = ?
      ORDER BY cm.role DESC, cm.joined_at ASC
    ''', (community_id,)).fetchallmap()

    admins, members = [], []
    for m in all_members:
        mm = {k.lower(): v for k, v in m.items()}
        if mm.get('role') == 1:
            admins.append(mm)
        else:
            members.append(mm)

    members_count = len(admins) + len(members)

    return render_template(
        'communities/view.html',
        community=community, posts=posts,
        admins=admins, members=members,
        members_count=members_count,
        is_member=is_member, is_admin=is_admin,
        comments_by_post=_load_comments(cur, [int(p['id']) for p in posts])
    )


@bp.route('/<int:community_id>/members')
def members(community_id):
    cur = get_db().cursor()
    community = cur.execute('SELECT * FROM communities WHERE id = ?', (community_id,)).fetchonemap()
    if not community:
        flash('Сообщество не найдено.')
        return redirect(url_for('communities.index'))

    is_admin = False
    if g.user:
        is_admin = cur.execute(
            'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
            (community_id, g.user['id'])
        ).fetchone() is not None

    rows = cur.execute('''
        SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url, cm.role
          FROM community_members cm
          JOIN users u ON cm.user_id = u.id
     LEFT JOIN profiles p ON u.id = p.user_id
         WHERE cm.community_id = ?
      ORDER BY cm.role DESC, cm.joined_at ASC
    ''', (community_id,)).fetchallmap()

    members_list = [{k.lower(): v for k, v in r.items()} for r in rows]

    return render_template(
        'communities/members.html',
        community=community, members=members_list, is_admin=is_admin
    )


@bp.route('/<int:community_id>/join', methods=('POST',))
@login_required
def join(community_id):
    db = get_db(); cur = db.cursor()
    existing = cur.execute(
        'SELECT role FROM community_members WHERE community_id = ? AND user_id = ?',
        (community_id, g.user['id'])
    ).fetchone()
    if existing:
        if existing[0] == 1:
            admins = cur.execute(
                'SELECT COUNT(*) FROM community_members WHERE community_id = ? AND role = 1',
                (community_id,)
            ).fetchone()[0]
            if admins <= 1:
                flash('Нельзя покинуть сообщество как единственный администратор.')
                return redirect(url_for('communities.view', community_id=community_id))
        cur.execute(
            'DELETE FROM community_members WHERE community_id = ? AND user_id = ?',
            (community_id, g.user['id'])
        )
        flash('Вы покинули сообщество.')
    else:
        cur.execute(
            'INSERT INTO community_members (community_id, user_id, role) VALUES (?, ?, 0)',
            (community_id, g.user['id'])
        )
        flash('Вы вступили в сообщество!')
    db.commit()
    return redirect(url_for('communities.view', community_id=community_id))


@bp.route('/<int:community_id>/delete', methods=('POST',))
@login_required
def delete(community_id):
    db = get_db(); cur = db.cursor()
    admin = cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (community_id, g.user['id'])
    ).fetchone()
    if not admin:
        flash('Только администратор может удалить сообщество.')
        return redirect(url_for('communities.view', community_id=community_id))
    cur.execute('DELETE FROM posts WHERE community_id = ?', (community_id,))
    cur.execute('DELETE FROM community_members WHERE community_id = ?', (community_id,))
    cur.execute('DELETE FROM communities WHERE id = ?', (community_id,))
    db.commit()
    flash('Сообщество удалено.')
    return redirect(url_for('communities.index'))


@bp.route('/<int:community_id>/edit', methods=('GET', 'POST'))
@login_required
def edit(community_id):
    db = get_db(); cur = db.cursor()
    community = cur.execute('SELECT * FROM communities WHERE id = ?', (community_id,)).fetchonemap()
    if not community:
        flash('Сообщество не найдено.')
        return redirect(url_for('communities.index'))
    is_admin = cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (community_id, g.user['id'])
    ).fetchone()
    if not is_admin:
        flash('Только администратор может редактировать.')
        return redirect(url_for('communities.view', community_id=community_id))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('Название обязательно.')
            return render_template('communities/edit.html', community=community, is_admin=True)

        avatar_url = community['avatar_url']
        if request.form.get('delete_avatar') == '1':
            avatar_url = None
        else:
            new = _save_avatar(request.files.get('avatar'), g.user['id'])
            if new:
                avatar_url = new

        cover_url = community['cover_url']
        if request.form.get('delete_cover') == '1':
            cover_url = None
        else:
            new = _save_cover(request.files.get('cover'), g.user['id'])
            if new:
                cover_url = new

        cur.execute(
            'UPDATE communities SET name = ?, description = ?, avatar_url = ?, cover_url = ? WHERE id = ?',
            (name, description, avatar_url, cover_url, community_id)
        )
        db.commit()
        flash('Сообщество обновлено.')
        return redirect(url_for('communities.view', community_id=community_id))

    return render_template('communities/edit.html', community=community, is_admin=True)


@bp.route('/<int:community_id>/kick/<int:user_id>', methods=('POST',))
@login_required
def kick_member(community_id, user_id):
    db = get_db(); cur = db.cursor()
    is_admin = cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (community_id, g.user['id'])
    ).fetchone()
    if not is_admin:
        flash('Только администратор может исключать.')
        return redirect(url_for('communities.members', community_id=community_id))
    if user_id == g.user['id']:
        flash('Нельзя исключить себя.')
        return redirect(url_for('communities.members', community_id=community_id))

    owner = cur.execute(
        'SELECT user_id FROM community_members WHERE community_id = ? AND role = 1 '
        'ORDER BY joined_at ASC ROWS 1', (community_id,)
    ).fetchone()
    if owner and owner[0] == user_id:
        flash('Нельзя исключить владельца сообщества.')
        return redirect(url_for('communities.members', community_id=community_id))

    cur.execute(
        'DELETE FROM community_members WHERE community_id = ? AND user_id = ?',
        (community_id, user_id)
    )
    db.commit()
    flash('Участник исключён.')
    return redirect(url_for('communities.members', community_id=community_id))


@bp.route('/<int:community_id>/promote/<int:user_id>', methods=('POST',))
@login_required
def promote_member(community_id, user_id):
    db = get_db(); cur = db.cursor()
    is_admin = cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (community_id, g.user['id'])
    ).fetchone()
    if not is_admin:
        flash('Только администратор может назначать.')
        return redirect(url_for('communities.members', community_id=community_id))
    cur.execute(
        'UPDATE community_members SET role = 1 WHERE community_id = ? AND user_id = ?',
        (community_id, user_id)
    )
    db.commit()
    flash('Участник назначен админом.')
    return redirect(url_for('communities.members', community_id=community_id))


@bp.route('/<int:community_id>/demote/<int:user_id>', methods=('POST',))
@login_required
def demote_member(community_id, user_id):
    db = get_db(); cur = db.cursor()
    is_admin = cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (community_id, g.user['id'])
    ).fetchone()
    if not is_admin:
        flash('Только администратор может снимать.')
        return redirect(url_for('communities.members', community_id=community_id))

    owner = cur.execute(
        'SELECT user_id FROM community_members WHERE community_id = ? AND role = 1 '
        'ORDER BY joined_at ASC ROWS 1', (community_id,)
    ).fetchone()
    if owner and owner[0] == user_id:
        flash('Нельзя снять владельца сообщества.')
        return redirect(url_for('communities.members', community_id=community_id))

    cur.execute(
        'UPDATE community_members SET role = 0 WHERE community_id = ? AND user_id = ?',
        (community_id, user_id)
    )
    db.commit()
    flash('Участник снят с должности.')
    return redirect(url_for('communities.members', community_id=community_id))