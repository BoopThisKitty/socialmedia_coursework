from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from .db import get_db
from .auth import login_required
from . import socketio

bp = Blueprint('friends', __name__, url_prefix='/friends')

@bp.route('/')
@bp.route('/<int:user_id>')
@login_required
def index(user_id=None):
    db = get_db()
    cur = db.cursor()
    target_uid = user_id if user_id else g.user['id']
    is_own = (target_uid == g.user['id'])
    tab = request.args.get('tab', 'friends')

    if not is_own and tab == 'requests':
        tab = 'friends'

    data = {
        'target_user': target_uid,
        'is_own': is_own,
        'tab': tab,
        'friends': [],
        'incoming': [],
        'outgoing': [],
        'subscribers': [],
        'subscriptions': []
    }

    if tab == 'friends':
        data['friends'] = cur.execute(
            'SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url '
            'FROM friends f JOIN users u ON f.friend_id = u.id '
            'LEFT JOIN profiles p ON u.id = p.user_id WHERE f.user_id = ?',
            (target_uid,)
        ).fetchallmap()
    elif tab == 'requests' and is_own:
        data['incoming'] = cur.execute(
            'SELECT r.id as req_id, u.id, u.username, p.first_name, p.last_name, p.avatar_url '
            'FROM friend_requests r JOIN users u ON r.from_user_id = u.id '
            'LEFT JOIN profiles p ON u.id = p.user_id '
            'WHERE r.to_user_id = ? AND r.status = 0',
            (target_uid,)
        ).fetchallmap()
        data['outgoing'] = cur.execute(
            'SELECT r.id as req_id, u.id, u.username, p.first_name, p.last_name, p.avatar_url '
            'FROM friend_requests r JOIN users u ON r.to_user_id = u.id '
            'LEFT JOIN profiles p ON u.id = p.user_id '
            'WHERE r.from_user_id = ? AND r.status = 0',
            (target_uid,)
        ).fetchallmap()
    elif tab == 'subscriptions':
        data['subscribers'] = cur.execute(
            'SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url '
            'FROM subscriptions s JOIN users u ON s.subscriber_id = u.id '
            'LEFT JOIN profiles p ON u.id = p.user_id '
            'WHERE s.target_user_id = ?',
            (target_uid,)
        ).fetchallmap()
        if is_own:
            data['subscriptions'] = cur.execute(
                'SELECT u.id, u.username, p.first_name, p.last_name, p.avatar_url '
                'FROM subscriptions s JOIN users u ON s.target_user_id = u.id '
                'LEFT JOIN profiles p ON u.id = p.user_id '
                'WHERE s.subscriber_id = ?',
                (target_uid,)
            ).fetchallmap()

    return render_template('friends/index.html', **data)


@bp.route('/request/<int:user_id>', methods=('POST',))
@login_required
def send_request(user_id):
    back = request.referrer or url_for('feed.index')

    if user_id == g.user['id']:
        flash('Нельзя добавить себя в друзья.')
        return redirect(back)

    db = get_db()
    cur = db.cursor()
    uid = g.user['id']

    if cur.execute(
        'SELECT 1 FROM blacklist WHERE user_id = ? AND blocked_user_id = ?',
        (uid, user_id)
    ).fetchone():
        flash('Вы заблокировали этого пользователя.')
        return redirect(back)

    if cur.execute(
        'SELECT 1 FROM blacklist WHERE user_id = ? AND blocked_user_id = ?',
        (user_id, uid)
    ).fetchone():
        flash('Пользователь не принимает заявки.')
        return redirect(back)

    if cur.execute(
        'SELECT 1 FROM friends WHERE user_id = ? AND friend_id = ?',
        (uid, user_id)
    ).fetchone():
        flash('Вы уже друзья.')
        return redirect(back)

    incoming = cur.execute(
        'SELECT id FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 0',
        (user_id, uid)
    ).fetchone()

    if incoming:
        cur.execute('UPDATE friend_requests SET status = 1 WHERE id = ?', (incoming[0],))
        cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (uid, user_id))
        cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (user_id, uid))
        cur.execute(
            'DELETE FROM subscriptions WHERE '
            '(subscriber_id = ? AND target_user_id = ?) OR '
            '(subscriber_id = ? AND target_user_id = ?)',
            (uid, user_id, user_id, uid)
        )
        db.commit()
        flash('Вы приняли встречную заявку и теперь друзья!')
        return redirect(back)

    outgoing = cur.execute(
        'SELECT id, status FROM friend_requests WHERE from_user_id = ? AND to_user_id = ?',
        (uid, user_id)
    ).fetchone()

    is_new = False
    if outgoing:
        if outgoing[1] == 2:
            cur.execute('UPDATE friend_requests SET status = 0 WHERE id = ?', (outgoing[0],))
            is_new = True
            flash('Заявка отправлена повторно.')
    else:
        cur.execute(
            'INSERT INTO friend_requests (from_user_id, to_user_id) VALUES (?, ?)',
            (uid, user_id)
        )
        is_new = True
        flash('Заявка в друзья отправлена.')

    db.commit()

    if is_new:
        socketio.emit('new_friend_request', {
            'to_id': user_id,
            'from_name': g.user['username']
        })

    return redirect(back)


@bp.route('/subscribe/<int:user_id>', methods=('POST',))
@login_required
def subscribe(user_id):
    back = request.referrer or url_for('feed.index')

    if user_id == g.user['id']:
        flash('Нельзя подписаться на себя.')
        return redirect(back)

    db = get_db()
    cur = db.cursor()

    if cur.execute(
        'SELECT 1 FROM friends WHERE '
        '(user_id = ? AND friend_id = ?) OR (user_id = ? AND friend_id = ?)',
        (g.user['id'], user_id, user_id, g.user['id'])
    ).fetchone():
        flash('Вы уже друзья — подписка не нужна.')
        return redirect(back)

    exists = cur.execute(
        'SELECT 1 FROM subscriptions WHERE subscriber_id = ? AND target_user_id = ?',
        (g.user['id'], user_id)
    ).fetchone()

    if exists:
        cur.execute(
            'DELETE FROM subscriptions WHERE subscriber_id = ? AND target_user_id = ?',
            (g.user['id'], user_id)
        )
        flash('Вы отписались.')
    else:
        cur.execute(
            'INSERT INTO subscriptions (subscriber_id, target_user_id) VALUES (?, ?)',
            (g.user['id'], user_id)
        )
        flash('Вы подписались.')

    db.commit()
    return redirect(back)


@bp.route('/accept/<int:req_id>', methods=('POST',))
@login_required
def accept_request(req_id):
    db = get_db()
    cur = db.cursor()

    req = cur.execute(
        'SELECT from_user_id FROM friend_requests WHERE id = ? AND to_user_id = ?',
        (req_id, g.user['id'])
    ).fetchone()

    if req:
        from_id = req[0]
        cur.execute('UPDATE friend_requests SET status = 1 WHERE id = ?', (req_id,))
        try:
            cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (from_id, g.user['id']))
            cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (g.user['id'], from_id))
            cur.execute(
                'DELETE FROM subscriptions WHERE '
                '(subscriber_id = ? AND target_user_id = ?) OR '
                '(subscriber_id = ? AND target_user_id = ?)',
                (from_id, g.user['id'], g.user['id'], from_id)
            )
        except:
            pass
        db.commit()
        flash('Заявка принята.')

    return redirect(url_for('friends.index', tab='requests'))


@bp.route('/cancel/<int:user_id>', methods=('POST',))
@login_required
def cancel_request(user_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        'DELETE FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 0',
        (g.user['id'], user_id)
    )
    db.commit()
    flash('Заявка отменена.')
    return redirect(request.referrer)


@bp.route('/reject/<int:req_id>', methods=('POST',))
@login_required
def reject_request(req_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        'UPDATE friend_requests SET status = 2 WHERE id = ? AND to_user_id = ?',
        (req_id, g.user['id'])
    )
    db.commit()
    flash('Заявка отклонена.')
    return redirect(url_for('friends.index', tab='requests'))


@bp.route('/request/<int:req_id>/delete', methods=('POST',))
@login_required
def delete_request(req_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        'DELETE FROM friend_requests WHERE id = ? AND to_user_id = ?',
        (req_id, g.user['id'])
    )
    db.commit()
    flash('Заявка удалена.')
    return redirect(request.referrer or url_for('friends.index', tab='requests'))


@bp.route('/delete/<int:user_id>', methods=('POST',))
@login_required
def delete_friend(user_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        'DELETE FROM friends WHERE (user_id = ? AND friend_id = ?) OR (user_id = ? AND friend_id = ?)',
        (g.user['id'], user_id, user_id, g.user['id'])
    )
    db.commit()
    flash('Пользователь удалён из друзей.')
    return redirect(request.referrer or url_for('friends.index'))