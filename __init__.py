import os
from datetime import datetime
from flask import Flask, render_template, g
from flask_socketio import SocketIO

socketio = SocketIO()

def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    
    app.config.from_mapping(
        SECRET_KEY='dev_secret_key_change_in_prod',
        DATABASE='/home/aliona/socialmedia/db/SocialMedia.fdb',
        USER='sysdba',
        PASSWORD='masterkey',
        LIBRARY='/opt/RedDatabase/lib/libfbclient.so',
        UPLOAD_FOLDER=os.path.join(app.root_path, 'static', 'uploads')
    )
    
    if test_config:
        app.config.update(test_config)
    
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    socketio.init_app(app, cors_allowed_origins="*", async_mode='threading')
    
    from . import db, auth, feed, profile, friends, messages, settings, communities
    from .i18n import t
    from .db import get_db
    
    db.init_app(app)
    
    app.register_blueprint(auth.bp)
    app.register_blueprint(feed.bp)
    app.register_blueprint(profile.bp)
    app.register_blueprint(friends.bp)
    app.register_blueprint(messages.bp)
    app.register_blueprint(settings.bp)
    app.register_blueprint(communities.bp)
    
    app.config['GIF_BANNERS'] = [
        {'img': '/static/banners/banner1.gif', 'url': '-', 'alt': 'Фанат Half-Life? Присоединяйся!'},
        {'img': '/static/banners/banner2.gif', 'url': '-', 'alt': 'Новый альбом Chroma Key в продаже СЕЙЧАС!'},
        {'img': '/static/banners/banner3.gif', 'url': '-', 'alt': 'Исследуйте просторы интернета!!!'},
    ]
    
    @app.context_processor
    def inject_globals():
        sidebar_communities = []
        if getattr(g, 'user', None):
            try:
                cur = get_db().cursor()
                sidebar_communities = cur.execute('''
                    SELECT c.id, c.name, c.avatar_url,
                           (SELECT COUNT(*) FROM community_members WHERE community_id = c.id) AS members_count
                      FROM communities c
                  ORDER BY members_count DESC
                    ROWS 1 TO 8
                ''').fetchallmap()
            except Exception:
                sidebar_communities = []
        
        return {
            'current_year': datetime.now().year,
            't': t,
            'sidebar_communities': sidebar_communities,
        }
    
    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html', now=datetime.now()), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        try:
            from .db import get_db
            db = get_db()
            if db is not None:
                db.rollback()
        except Exception:
            pass
        return render_template('errors/500.html', now=datetime.now()), 500
    
    return app