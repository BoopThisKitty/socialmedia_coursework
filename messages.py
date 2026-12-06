from datetime import datetime
from flask import Blueprint, flash, g, redirect, render_template, request, url_for, jsonify
from .db import get_db
from .auth import login_required
from . import socketio

bp = Blueprint('messages', __name__, url_prefix='/messages')

@bp.route('/')
@login_required
def index():
    db = get_db()
    cur = db.cursor()
    query = request.args.get('chat_q', '').strip()

    sql = '''
        SELECT c.id as chat_id, u.id as peer_id, u.username, p.first_name, p.last_name, p.avatar_url,
               (SELECT m2.text FROM messages m2 WHERE m2.chat_id = c.id ORDER BY m2.created_at DESC ROWS 1) as last_msg,
               (SELECT COUNT(*) FROM messages m3 WHERE m3.chat_id = c.id AND m3.sender_id != ? AND m3.is_read = 0) as unread_count
          FROM chats c
          JOIN chat_members cm1 ON c.id = cm1.chat_id AND cm1.user_id = ?
          JOIN chat_members cm2 ON c.id = cm2.chat_id AND cm2.user_id != ?
          JOIN users u ON cm2.user_id = u.id
     LEFT JOIN profiles p ON u.id = p.user_id
         WHERE c.is_group = 0
    '''
    params = [g.user['id'], g.user['id'], g.user['id']]

    if query:
        sql += ' AND (u.username LIKE ? OR p.first_name LIKE ? OR p.last_name LIKE ?)'
        search_pat = f"%{query}%"
        params.extend([search_pat, search_pat, search_pat])

    sql += ' ORDER BY (SELECT MAX(created_at) FROM messages WHERE chat_id = c.id) DESC'

    chats = cur.execute(sql, params).fetchallmap()
    return render_template('messages/index.html', chats=chats, query=query)

@bp.route('/<int:user_id>', methods=('GET', 'POST'))
@login_required
def chat(user_id):
    db = get_db()
    cur = db.cursor()

    if user_id != g.user['id']:
        if cur.execute(
            'SELECT 1 FROM blacklist WHERE user_id = ? AND blocked_user_id = ?',
            (user_id, g.user['id'])
        ).fetchone():
            flash('Вы не можете писать этому пользователю.')
            return redirect(url_for('messages.index'))

    chat_row = cur.execute('''
        SELECT c.id FROM chats c
        JOIN chat_members cm1 ON c.id = cm1.chat_id
        JOIN chat_members cm2 ON c.id = cm2.chat_id
        WHERE c.is_group = 0 AND cm1.user_id = ? AND cm2.user_id = ?
    ''', (g.user['id'], user_id)).fetchone()

    if chat_row:
        chat_id = chat_row[0]
    else:
        cur.execute('INSERT INTO chats (is_group) VALUES (0) RETURNING id')
        chat_id = cur.fetchone()[0]
        cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id, g.user['id']))
        cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id, user_id))
        db.commit()

    cur.execute('UPDATE messages SET is_read = 1 WHERE chat_id = ? AND sender_id != ?', (chat_id, g.user['id']))
    db.commit()

    peer = cur.execute(
        'SELECT u.username, p.first_name, p.avatar_url FROM users u '
        'LEFT JOIN profiles p ON u.id = p.user_id WHERE u.id = ?',
        (user_id,)
    ).fetchonemap()

    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        if text:
            cur.execute(
                'INSERT INTO messages (chat_id, sender_id, text) VALUES (?, ?, ?) RETURNING id',
                (chat_id, g.user['id'], text)
            )
            msg_id = cur.fetchone()[0]
            db.commit()

            now = datetime.now()
            msg_data = {
                'id': msg_id,
                'chat_id': chat_id,
                'sender_id': g.user['id'],
                'text': text,
                'created_at': now.strftime('%d.%m.%Y %H:%M'),
                'avatar_url': g.user['avatar_url'] or url_for('static', filename='default_avatar.png')
            }
            socketio.emit('new_message', msg_data)

            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'status': 'ok', 'message': msg_data})
            return redirect(url_for('messages.chat', user_id=user_id))

    messages = cur.execute('''
        SELECT m.id, m.text, m.created_at, m.sender_id,
               COALESCE(p.first_name, u.username) as sender_name, p.avatar_url
          FROM messages m
          JOIN users u ON m.sender_id = u.id
     LEFT JOIN profiles p ON u.id = p.user_id
         WHERE m.chat_id = ?
      ORDER BY m.created_at ASC
    ''', (chat_id,)).fetchallmap()

    return render_template('messages/chat.html', peer=peer, messages=messages, peer_id=user_id, chat_id=chat_id)

@bp.route('/<int:chat_id>/mark_read', methods=('POST',))
@login_required
def mark_read(chat_id):
    db = get_db()
    cur = db.cursor()
    member = cur.execute('SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?', (chat_id, g.user['id'])).fetchone()
    if member:
        cur.execute('UPDATE messages SET is_read = 1 WHERE chat_id = ? AND sender_id != ?', (chat_id, g.user['id']))
        db.commit()
    return jsonify({'status': 'ok'})

@bp.route('/<int:chat_id>/delete_history', methods=('POST',))
@login_required
def delete_history(chat_id):
    db = get_db()
    cur = db.cursor()
    member = cur.execute('SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?', (chat_id, g.user['id'])).fetchone()
    if member:
        cur.execute('DELETE FROM messages WHERE chat_id = ?', (chat_id,))
        db.commit()
        socketio.emit('history_cleared', {'chat_id': chat_id})
        flash('История переписки очищена.')
    return redirect(request.referrer or url_for('messages.index'))

@bp.route('/message/<int:msg_id>/delete', methods=('POST',))
@login_required
def delete_message(msg_id):
    db = get_db()
    cur = db.cursor()
    msg = cur.execute('SELECT sender_id, chat_id FROM messages WHERE id = ?', (msg_id,)).fetchone()
    if msg and msg[0] == g.user['id']:
        chat_id = msg[1]
        cur.execute('DELETE FROM messages WHERE id = ?', (msg_id,))
        db.commit()
        socketio.emit('message_deleted', {'chat_id': chat_id, 'msg_id': msg_id})
        flash('Сообщение удалено.')
    return redirect(request.referrer or url_for('messages.index'))