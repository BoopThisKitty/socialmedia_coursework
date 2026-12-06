import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from socialmedia import create_app, socketio

app = create_app()


if __name__ == '__main__':
    if '--demo' in sys.argv:
        sys.argv.remove('--demo')
        with app.app_context():
            from socialmedia.db import init_db
            init_db(with_demo=True)
        print('  Создана база с готовыми данными.')
        print('  aliona / ivan / olga / max / kate / alex / jay')
        print('  Пароль:  demo123')

    elif '--clean' in sys.argv:
        sys.argv.remove('--clean')
        with app.app_context():
            from socialmedia.db import init_db
            init_db(with_demo=False)
        print('  Cоздана чистая база данных.')

    socketio.run(app, host='127.0.0.1', port=5000, debug=True)