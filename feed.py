import os
from datetime import datetime
from flask import (Blueprint, flash, g, redirect, render_template, request, session, url_for, current_app)
from werkzeug.utils import secure_filename
from .auth import login_required
from .db import get_db
from . import socketio

bp = Blueprint('feed', __name__)

FEED_SQL = '''
SELECT * FROM (
    SELECT 'post' AS entry_type, pr.avatar_url AS author_avatar,
           CAST(NULL AS VARCHAR(255)) AS reposter_avatar,
           p.id AS entry_id, p.id, p.body, p.created, p.media_url, p.author_id,
           COALESCE(pr.first_name, u.username) AS author_first_name,
           pr.last_name AS author_last_name,
           CAST(NULL AS INTEGER) AS reposter_id,
           CAST(NULL AS VARCHAR(100)) AS reposter_first_name,
           CAST(NULL AS VARCHAR(100)) AS reposter_last_name,
           p.community_id, c.name AS community_name, c.avatar_url AS community_avatar,
           p.created AS sort_date,
           (SELECT COUNT(*) FROM likes WHERE post_id = p.id) AS likes_count,
           (SELECT COUNT(*) FROM comments WHERE post_id = p.id) AS comments_count,
           (SELECT COUNT(*) FROM reposts WHERE post_id = p.id) AS reposts_count,
           CAST(0 AS SMALLINT) AS is_repost,
           (SELECT COUNT(*) FROM reposts WHERE post_id = p.id AND user_id = ?) AS user_reposted
      FROM posts p
      JOIN users u ON p.author_id = u.id
 LEFT JOIN profiles pr ON u.id = pr.user_id
 LEFT JOIN communities c ON p.community_id = c.id
     WHERE p.author_id NOT IN (SELECT blocked_user_id FROM blacklist WHERE user_id = ?)

    UNION ALL

    SELECT 'repost' AS entry_type, pr.avatar_url AS author_avatar,
           rpr.avatar_url AS reposter_avatar,
           r.id AS entry_id, p.id, p.body, p.created, p.media_url, p.author_id,
           COALESCE(pr.first_name, u.username) AS author_first_name,
           pr.last_name AS author_last_name,
           r.user_id AS reposter_id,
           COALESCE(rpr.first_name, ru.username) AS reposter_first_name,
           rpr.last_name AS reposter_last_name,
           p.community_id, c.name AS community_name, c.avatar_url AS community_avatar,
           r.created_at AS sort_date,
           (SELECT COUNT(*) FROM likes WHERE post_id = p.id) AS likes_count,
           (SELECT COUNT(*) FROM comments WHERE post_id = p.id) AS comments_count,
           (SELECT COUNT(*) FROM reposts WHERE post_id = p.id) AS reposts_count,
           CAST(1 AS SMALLINT) AS is_repost,
           (SELECT COUNT(*) FROM reposts WHERE post_id = p.id AND user_id = ?) AS user_reposted
      FROM reposts r
      JOIN posts p ON r.post_id = p.id
      JOIN users u ON p.author_id = u.id
 LEFT JOIN profiles pr ON u.id = pr.user_id
      JOIN users ru ON r.user_id = ru.id
 LEFT JOIN profiles rpr ON ru.id = rpr.user_id
 LEFT JOIN communities c ON p.community_id = c.id
     WHERE p.author_id NOT IN (SELECT blocked_user_id FROM blacklist WHERE user_id = ?)
       AND r.user_id NOT IN (SELECT blocked_user_id FROM blacklist WHERE user_id = ?)
) t
'''

def _current_uid():
    return g.user['id'] if g.user else -1

def _load_feed(cursor, user_id=None, limit=None, offset=0, personal_only=False):
    uid = _current_uid()
    params = [uid, uid, uid, uid, uid]
    sql = FEED_SQL
    where = []

    if personal_only:
        where.append('(community_id IS NULL OR is_repost = 1)')

    if user_id is not None:
        where.append('((is_repost = 0 AND author_id = ?) OR (is_repost = 1 AND reposter_id = ?))')
        params.extend([user_id, user_id])

    if where:
        sql += ' WHERE ' + ' AND '.join(where)

    sql += ' ORDER BY sort_date DESC'

    if limit is not None:
        sql += f' ROWS {offset + 1} TO {offset + limit}'

    rows = cursor.execute(sql, params).fetchallmap()
    return [{k.lower(): v for k, v in r.items()} for r in rows]

def _load_comments(cursor, post_ids):
    if not post_ids:
        return {}

    ids = tuple(set(post_ids))
    marks = ','.join('?' * len(ids))

    rows = cursor.execute(f'''
        SELECT c.id, c.post_id, c.text, c.created, c.user_id,
               COALESCE(pr.first_name, u.username) AS author_first_name,
               pr.last_name AS author_last_name,
               pr.avatar_url AS author_avatar
          FROM comments c
          JOIN users u ON c.user_id = u.id
     LEFT JOIN profiles pr ON u.id = pr.user_id
         WHERE c.post_id IN ({marks})
      ORDER BY c.created
    ''', ids).fetchallmap()

    out = {}
    for r in rows:
        r = {k.lower(): v for k, v in r.items()}
        out.setdefault(r['post_id'], []).append(r)

    return out

@bp.route('/')
def index():
    page = request.args.get('page', 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page

    cur = get_db().cursor()
    entries = _load_feed(cur, limit=per_page, offset=offset)
    total_count = cur.execute('SELECT COUNT(*) FROM posts').fetchone()[0]
    total_pages = (total_count + per_page - 1) // per_page

    if g.user:
        session['news_last_seen'] = datetime.now()

    return render_template(
        'feed/index.html',
        posts=entries,
        comments_by_post=_load_comments(cur, [e['id'] for e in entries]),
        page=page,
        total_pages=total_pages
    )

@bp.route('/create', methods=('POST',))
@login_required
def create():
    body = request.form.get('body', '').strip()
    if not body:
        flash('Текст записи обязателен.')
        return redirect(request.referrer or url_for('feed.index'))

    media_url = request.form.get('media_url', '').strip() or None
    media_file = request.files.get('media_file')

    if media_file and media_file.filename:
        filename = secure_filename(media_file.filename)
        unique_name = f"post_{g.user['id']}_{int(datetime.now().timestamp())}_{filename}"
        save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_name)
        media_file.save(save_path)
        media_url = url_for('static', filename=f'uploads/{unique_name}')

    db = get_db()
    db.cursor().execute(
        'INSERT INTO posts (body, author_id, media_url) VALUES (?, ?, ?)',
        (body, g.user['id'], media_url)
    )
    db.commit()

    socketio.emit('new_post', {'author': g.user['username']})
    flash('Запись опубликована!')
    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/<int:id>/edit', methods=('GET', 'POST'))
@login_required
def edit_post(id):
    db = get_db()
    cur = db.cursor()
    post = cur.execute('SELECT * FROM posts WHERE id = ?', (id,)).fetchonemap()

    if not post:
        flash('Запись не найдена.')
        return redirect(url_for('feed.index'))

    if post['author_id'] != g.user['id']:
        flash('Вы можете редактировать только свои записи.')
        return redirect(url_for('feed.index'))

    if request.method == 'POST':
        body = request.form.get('body', '').strip()
        media_url = request.form.get('media_url', '').strip() or None

        if not body:
            flash('Текст записи обязателен.')
        else:
            cur.execute('UPDATE posts SET body = ?, media_url = ? WHERE id = ?', (body, media_url, id))
            db.commit()
            flash('Запись обновлена!')
            return redirect(url_for('feed.index'))

    return render_template('feed/edit.html', post=post)

@bp.route('/<int:id>/like', methods=('POST',))
@login_required
def like(id):
    db = get_db()
    cur = db.cursor()
    already = cur.execute('SELECT 1 FROM likes WHERE post_id = ? AND user_id = ?', (id, g.user['id'])).fetchone()

    if already:
        cur.execute('DELETE FROM likes WHERE post_id = ? AND user_id = ?', (id, g.user['id']))
    else:
        cur.execute('INSERT INTO likes (post_id, user_id) VALUES (?, ?)', (id, g.user['id']))

    db.commit()
    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/<int:id>/repost', methods=('POST',))
@login_required
def repost(id):
    db = get_db()
    cur = db.cursor()

    if not cur.execute('SELECT 1 FROM posts WHERE id = ?', (id,)).fetchone():
        flash('Пост не найден.')
        return redirect(request.referrer or url_for('feed.index'))

    existing = cur.execute('SELECT id FROM reposts WHERE post_id = ? AND user_id = ?', (id, g.user['id'])).fetchone()

    if existing:
        cur.execute('DELETE FROM reposts WHERE id = ?', (existing[0],))
        flash('Репост отменён.')
    else:
        cur.execute('INSERT INTO reposts (user_id, post_id) VALUES (?, ?)', (g.user['id'], id))
        flash('Вы поделились записью.')

    db.commit()
    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/<int:id>/comment', methods=('POST',))
@login_required
def comment(id):
    text = request.form.get('text', '').strip()
    back = request.referrer or url_for('feed.index')

    if not text:
        flash('Комментарий пустой.')
        return redirect(back)

    if len(text) > 1000:
        flash('Комментарий слишком длинный.')
        return redirect(back)

    db = get_db()
    cur = db.cursor()
    row = cur.execute('SELECT author_id FROM posts WHERE id = ?', (id,)).fetchone()

    if not row:
        flash('Пост не найден.')
        return redirect(url_for('feed.index'))

    author_id = row[0]

    if author_id != g.user['id']:
        s = cur.execute('SELECT privacy_comments FROM settings WHERE user_id = ?', (author_id,)).fetchone()
        if s and s[0]:
            is_friend = cur.execute(
                'SELECT 1 FROM friends WHERE user_id = ? AND friend_id = ?',
                (author_id, g.user['id'])
            ).fetchone()
            if not is_friend:
                flash('Комментарии разрешены только друзьям.')
                return redirect(back)

        if cur.execute(
            'SELECT 1 FROM blacklist WHERE user_id = ? AND blocked_user_id = ?',
            (author_id, g.user['id'])
        ).fetchone():
            flash('Вы не можете комментировать этого пользователя.')
            return redirect(back)

    cur.execute('INSERT INTO comments (post_id, user_id, text) VALUES (?, ?, ?)',
               (id, g.user['id'], text))
    db.commit()
    return redirect(back)

def _remove_own(table, rid, owner_field):
    cur = get_db().cursor()
    row = cur.execute(f'SELECT {owner_field} FROM {table} WHERE id = ?', (rid,)).fetchone()

    if not row:
        return 'Не найдено.'

    if row[0] != g.user['id']:
        return 'Можно удалять только своё.'

    cur.execute(f'DELETE FROM {table} WHERE id = ?', (rid,))
    get_db().commit()
    return None

@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete_post(id):
    db = get_db()
    cur = db.cursor()
    row = cur.execute('SELECT author_id, community_id FROM posts WHERE id = ?', (id,)).fetchone()

    if not row:
        flash('Не найдено.')
    elif row[0] == g.user['id']:
        cur.execute('DELETE FROM posts WHERE id = ?', (id,))
        db.commit()
        flash('Запись удалена.')
    elif row[1] and cur.execute(
        'SELECT 1 FROM community_members WHERE community_id = ? AND user_id = ? AND role = 1',
        (row[1], g.user['id'])
    ).fetchone():
        cur.execute('DELETE FROM posts WHERE id = ?', (id,))
        db.commit()
        flash('Запись удалена (как админ сообщества).')
    else:
        flash('Нет прав на удаление.')

    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/repost/<int:id>/delete', methods=('POST',))
@login_required
def delete_repost(id):
    flash(_remove_own('reposts', id, 'user_id') or 'Репост удалён.')
    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/comment/<int:id>/delete', methods=('POST',))
@login_required
def delete_comment(id):
    flash(_remove_own('comments', id, 'user_id') or 'Комментарий удалён.')
    return redirect(request.referrer or url_for('feed.index'))

@bp.route('/500')
def test_500():
    return 1 / 0

@bp.route('/search')
def search():
    query = request.args.get('q', '').strip()
    users = []

    if query:
        cur = get_db().cursor()
        search_pattern = f"%{query}%"
        users = cur.execute('''
            SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url
              FROM users u
         LEFT JOIN profiles p ON u.id = p.user_id
             WHERE u.username LIKE ? OR p.first_name LIKE ? OR p.last_name LIKE ?
            ROWS 1 TO 30
        ''', (search_pattern, search_pattern, search_pattern)).fetchallmap()

    return render_template('search.html', query=query, users=users)