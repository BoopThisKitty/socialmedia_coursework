from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash


def seed_demo(cur):
    AV = lambda name: f'/static/demo/avatars/{name}' if name else None
    IM = lambda name: f'/static/demo/posts/{name}'

    # пользователи 
    users_data = [
        ('aliona',  'aliona@example.com',  'Алёна',     'Большакова', 'Касимов',      'создатель spamWEB!!!',             '2006-05-07', 'aliona.png'),
        ('ivan',    'ivan@example.com',    'Иван',      'Петров',     'Москва',       'btw i use arch',                   '1995-11-03', ''),
        ('olga',    'olga@example.com',    'Ольга',     'Смирнова',   'Казань',       'фотограф. ловлю свет.',            '2000-07-22', 'olga.png'),
        ('max',     'max@example.com',     'Максим',    'Соколов',    'Новосибирск',  'стримы по вечерам =)',             '1997-02-10', 'max.png'),
        ('kate',    'kate@example.com',    'Екатерина', 'Иванова',    'Екатеринбург', 'рисую то, что вижу.',              '1999-09-14', ''),
        ('alex',    'alex@example.com',    'Алекс',     'Крайли',     'Москва',       'читаю, смотрю, готовлю.',          '1989-03-17', ''),
        ('jay',     'jay@example.com',     'Джей',      'Меррик',     'Санкт-Петербург', 'кино, музыка, немного фотографии.', '1990-06-23', 'jay.png'),
    ]

    user_ids = {}
    for uname, email, first, last, city, status, bd, av_file in users_data:
        cur.execute(
            'INSERT INTO users (username, email, password, role_id) '
            'VALUES (?, ?, ?, 1) RETURNING id',
            (uname, email, generate_password_hash('demo123'))
        )
        uid = cur.fetchone()[0]
        user_ids[uname] = uid
        cur.execute(
            'INSERT INTO profiles (user_id, first_name, last_name, city, status, birth_date, avatar_url) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (uid, first, last, city, status, bd, AV(av_file))
        )
        cur.execute(
            'INSERT INTO settings (user_id, language) VALUES (?, ?)',
            (uid, 'ru')
        )

    # друзья
    friends_pairs = [
        ('aliona', 'ivan'),
        ('aliona', 'olga'),
        ('ivan',   'max'),
        ('olga',   'kate'),
        ('aliona', 'kate'),
        ('jay',    'alex'),
    ]
    for a, b in friends_pairs:
        cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (user_ids[a], user_ids[b]))
        cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (user_ids[b], user_ids[a]))

    # заявки
    cur.execute('INSERT INTO friend_requests (from_user_id, to_user_id, status) VALUES (?, ?, 0)',
                (user_ids['max'], user_ids['aliona']))
    cur.execute('INSERT INTO friend_requests (from_user_id, to_user_id, status) VALUES (?, ?, 0)',
                (user_ids['alex'], user_ids['aliona']))
    cur.execute('INSERT INTO friend_requests (from_user_id, to_user_id, status) VALUES (?, ?, 0)',
                (user_ids['alex'], user_ids['ivan']))
    cur.execute('INSERT INTO friend_requests (from_user_id, to_user_id, status) VALUES (?, ?, 0)',
                (user_ids['jay'], user_ids['aliona']))

    # подписки
    for a, b in [('aliona', 'max'), ('ivan', 'olga'), ('olga', 'aliona'), ('kate', 'aliona'), ('jay', 'alex')]:
        cur.execute('INSERT INTO subscriptions (subscriber_id, target_user_id) VALUES (?, ?)',
                    (user_ids[a], user_ids[b]))

    # сообщества
    communities_data = [
        ('SpamWEB Fan Club',    'Обсуждаем лучший сайт Рунета!!!',                                        'aliona'),
        ('Linux и Open Source', 'For those who love freedom.',                                           'ivan'),
        ('Фотография',          'Красота в кадре.',                                                     'olga'),
        ('Геймеры',             'Во что играем?',                                                      'max'),
        ('Кино и сериалы',      'Что посмотреть вечером? Обсуждаем без спойлеров.',                     'jay'),
        ('Кулинария',           'Рецепты, лайфхаки и фото того, что получилось (или не получилось).',   'alex'),
    ]
    community_ids = {}
    for name, desc, owner in communities_data:
        cur.execute('INSERT INTO communities (name, description) VALUES (?, ?) RETURNING id',
                    (name, desc))
        cid = cur.fetchone()[0]
        community_ids[name] = cid
        cur.execute('INSERT INTO community_members (community_id, user_id, role) VALUES (?, ?, 1)',
                    (cid, user_ids[owner]))

    extra_members = [
        ('SpamWEB Fan Club',    'ivan'),   ('SpamWEB Fan Club',    'max'),  ('SpamWEB Fan Club',    'kate'),
        ('Linux и Open Source', 'aliona'), ('Linux и Open Source', 'max'),
        ('Фотография',          'aliona'), ('Фотография',          'kate'),
        ('Геймеры',             'ivan'),
        ('Кино и сериалы',      'aliona'), ('Кино и сериалы',      'kate'), ('Кино и сериалы',      'olga'),
        ('Кулинария',           'aliona'), ('Кулинария',           'olga'), ('Кулинария',           'jay'),
    ]
    for cname, uname in extra_members:
        cur.execute('INSERT INTO community_members (community_id, user_id, role) VALUES (?, ?, 0)',
                    (community_ids[cname], user_ids[uname]))

    # картинки 
    img_sunset = IM('sunset.jpg')
    img_art    = IM('art.jpg')

    # посты
    now = datetime.now()
    posts_data = [
        # личные посты
        ('aliona',  None,                 'Всем привет! Это мой первый пост на SpamWEB!! Добро пожаловать на лучший сайт рунета =) Если что я тут админ.', 14, None),
        ('ivan',    None,                 'Сегодня переустановил систему в третий раз за месяц. Кто ещё на Arch, расскажите, как вы живёте?', 13, None),
        ('olga',    None,                 'Поймала закат над Волгой.', 12, img_sunset),
        ('max',     None,                 'Стрим сегодня в 20:00! Проходим новый релиз, спойлеров НЕ будет. Приходите, будет весело =)', 11, None),
        ('kate',    None,                 'нарисовала новый арт. моя кошка.', 10, img_art),
        ('ivan',    None,                 'кофе сварил, кто ещё не спит?', 9, None),
        ('max',     None,                 'отиграл 6 часов подряд. прогресс есть.', 8, None),
        ('olga',    None,                 'разбирала старые фотографии. столько воспоминаний в одной коробке, оказывается.', 7, None),
        ('aliona',  None,                 'сегодня защитила лабораторную с первого раза! до сих пор не верю =)', 6, None),
        ('jay',     None,                 'всем привет, я новенький. друг позвал. говорят, тут есть сообщество про кино. как раз ищу, что посмотреть.', 5, None),
        ('ivan',    None,                 'внезапно понял, что за последние полгода посмотрел ноль фильмов. наверстываю. что посоветуете?', 3, None),
        ('aliona',  None,                 'спасибо вам за 5 подписчиков! для кого-то это мало, а для меня это уже целая аудитория =)', 1, None),
        ('alex',    None,                 'приготовил пасту карбонара по классическому рецепту. без сливок, только яйца и пармезан. работает.', 2, None),
        ('kate',    None,                 'неделя была тяжёлая, но на выходных рисую. это лучшее лекарство.', 1, None),

        # посты в сообществах
        ('aliona',  'SpamWEB Fan Club',   'Добро пожаловать в наш клуб! Здесь обсуждаем лучший сайт рунета. Правила простые: спамить можно, но с душой.', 13, None),
        ('ivan',    'Linux и Open Source','Кто какие дистрибутивы использует? Я на Fedora пересел, но Arch всё ещё в сердце. Делитесь, не стесняйтесь.', 12, None),
        ('max',     'Геймеры',            'Кто играет в новый релиз? Делитесь впечатлениями, без спойлеров пожалуйста!', 10, None),
        ('aliona',  'SpamWEB Fan Club',   'Спасибо всем, кто присоединился! Уже 4 участника :)', 8, None),
        ('kate',    'Фотография',         'Мои любимые работы за последний месяц. Критика приветствуется, но не очень строгая.', 6, None),
        ('olga',    'Фотография',         'Правило третей, свет и композиция - база. Но иногда надо нарушать все правила.', 4, None),
        ('jay',     'Кино и сериалы',     'топ-5 фильмов, которые я пересматриваю каждый год. без спойлеров, только названия. делитесь своими!', 3, None),
        ('alex',    'Кулинария',          'лайфхак: если добавить в тесто немного сметаны, оно будет мягче. проверено на блинах.', 2, None),
        ('olga',    'Фотография',         'моя любимая плёночная работа. снято на Zenit, проявка в домашних условиях.', 1, None),
        ('max',     'Геймеры',            'играю в старую классику на выходных. кто со мной? кооп можно.', 1, None),
    ]

    post_ids = []
    for uname, cname, body, days, media in posts_data:
        created = now - timedelta(days=days, hours=(days * 7) % 24)
        cid = community_ids.get(cname) if cname else None
        cur.execute(
            'INSERT INTO posts (body, author_id, community_id, media_url, created) VALUES (?, ?, ?, ?, ?) RETURNING id',
            (body, user_ids[uname], cid, media, created)
        )
        post_ids.append(cur.fetchone()[0])

    # лайки
    likes_data = [
        (0, 'ivan'), (0, 'olga'), (0, 'max'), (0, 'kate'), (0, 'jay'),
        (1, 'aliona'), (1, 'max'), (1, 'olga'),
        (2, 'aliona'), (2, 'ivan'), (2, 'kate'),
        (3, 'aliona'), (3, 'kate'),
        (4, 'olga'), (4, 'aliona'), (4, 'jay'),
        (5, 'kate'),
        (6, 'aliona'),
        (7, 'kate'), (7, 'aliona'),
        (8, 'ivan'), (8, 'kate'), (8, 'olga'),
        (9, 'aliona'), (9, 'alex'),
        (10, 'aliona'), (10, 'jay'), (10, 'olga'),
        (11, 'ivan'), (11, 'kate'),
        (12, 'kate'), (12, 'olga'), (12, 'aliona'),
        (13, 'aliona'), (13, 'olga'),
        (14, 'ivan'), (14, 'kate'), (14, 'max'),
        (15, 'aliona'), (15, 'max'),
        (16, 'aliona'), (16, 'kate'),
        (17, 'ivan'),
        (18, 'olga'), (18, 'aliona'),
        (19, 'kate'),
        (20, 'aliona'), (20, 'olga'), (20, 'kate'),
        (21, 'aliona'), (21, 'olga'),
        (22, 'kate'), (22, 'aliona'),
        (23, 'ivan'),
    ]
    for post_idx, uname in likes_data:
        try:
            cur.execute('INSERT INTO likes (post_id, user_id) VALUES (?, ?)',
                        (post_ids[post_idx], user_ids[uname]))
        except Exception:
            pass

    # комментарии
    comments_data = [
        (0,  'ivan',    'Добро пожаловать! Дизайн на любителя, но это же и есть стиль :)'),
        (0,  'olga',    'Ура! Новый сайт!'),
        (0,  'kate',    'как хорошо, что не только я с ностальгией по такому =)'),

        (1,  'aliona',  'Красиво смотрится. А у меня Debian, не суди строго :D'),
        (1,  'max',     'Arch - это же боль, нет?'),
        (1,  'ivan',    'не боль, а смысл жизни =)'),

        (2,  'kate',    'Красиво как всегда!'),
        (2,  'aliona',  'Обалдеть, какой свет!'),
        (2,  'olga',    'спасибо! вечер был действительно невероятный'),

        (3,  'aliona',  'зайду обязательно'),
        (3,  'kate',    'попробую успеть!'),

        (4,  'olga',    'красиво.'),
        (4,  'aliona',  'как всегда топ!'),

        (5,  'kate',    'я на чае. но не сплю, если что'),
        (5,  'ivan',    'чай тоже тема'),

        (7,  'kate',    'обожаю такие находки! у меня тоже где-то коробка лежит'),
        (7,  'aliona',  'покажешь что-нибудь?'),

        (8,  'ivan',    'поздравляю! с первого раза это редкость'),
        (8,  'kate',    'ура!! молодец =)'),

        (9,  'aliona',  'добро пожаловать!'),
        (9,  'alex',    'привет. если что, я по кулинарии больше, но и тут потусить могу'),

        (10, 'jay',     'смотря что любишь. если фантастику, начни с классики 90-х'),
        (10, 'aliona',  'могу посоветовать пару комедий, если хочешь отвлечься'),
        (10, 'ivan',    'давай и то, и другое =)'),

        (11, 'ivan',    'поздравляю! это только начало'),
        (11, 'kate',    'ура!!'),

        (12, 'kate',    'а рецепт? делись =)'),
        (12, 'olga',    'обожаю карбонару. без сливок кайф'),

        (13, 'aliona',  'держись! рисование действительно помогает'),
        (13, 'olga',    'покажешь, что получится?'),

        (14, 'kate',    'Я в деле!'),
        (14, 'max',     'Присоединяюсь!'),
        (14, 'ivan',    'наконец-то нормальное место'),

        (15, 'max',     'Manjaro. Arch, но для людей.'),
        (15, 'ivan',    'Manjaro не считается :D'),

        (16, 'aliona',  'не играю, но послушаю'),
        (16, 'kate',    'мне понравилось. атмосфера супер'),

        (18, 'olga',    'катя, третья работа просто огонь'),
        (18, 'aliona',  'тоже понравилось! особенно вторая'),

        (19, 'kate',    'спасибо, полезно!'),

        (20, 'aliona',  'мой топ: «Коралина в стране коошмаров», «Крик», «История игрушек»... сложно выбрать!!'),
        (20, 'olga',    'у меня другие, но идею поддерживаю. тоже выложу'),
        (20, 'kate',    'не могу выбрать 5, у меня все любимые =)'),

        (21, 'olga',    'сохранила. попробую на выходных'),
        (21, 'aliona',  'а если без сметаны? есть замена?'),

        (22, 'kate',    'плёнка - это магия. подтверждаю'),
    ]
    for post_idx, uname, text in comments_data:
        cur.execute('INSERT INTO comments (post_id, user_id, text) VALUES (?, ?, ?)',
                    (post_ids[post_idx], user_ids[uname], text))

    # репосты
    reposts_data = [
        ('max',  14),   
        ('kate', 0), 
        ('kate', 4),  
        ('olga', 12), 
        ('jay',  20),
    ]
    for uname, post_idx in reposts_data:
        cur.execute('INSERT INTO reposts (user_id, post_id) VALUES (?, ?)',
                    (user_ids[uname], post_ids[post_idx]))

    # чаты
    cur.execute('INSERT INTO chats (is_group) VALUES (0) RETURNING id')
    chat_id = cur.fetchone()[0]
    cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id, user_ids['aliona']))
    cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id, user_ids['ivan']))

    messages_data = [
        ('aliona', 'Привет! Как дела?',                                                     now - timedelta(hours=3)),
        ('ivan',   'Привет! Всё отлично, кодим помаленьку :)',                              now - timedelta(hours=2, minutes=50)),
        ('aliona', 'О, круто! Что делаешь?',                                                now - timedelta(hours=2)),
        ('ivan',   'Да вот, пишу соцсеть',                                                  now - timedelta(hours=1, minutes=30)),
        ('aliona', 'Звучит интересно!',                                                     now - timedelta(minutes=45)),
        ('ivan',   'кстати, ты видела нового пользователя? джей. знакомый алекса',          now - timedelta(minutes=30)),
        ('aliona', 'видела. заявка в друзья пришла, надо принять',                          now - timedelta(minutes=25)),
        ('ivan',   'нормальный вроде. кино любит, музыку. в «Кино и сериалы» уже вступил',  now - timedelta(minutes=20)),
        ('aliona', 'отлично, значит не бот =)'),                                             
    ]
    for uname, text, created in messages_data[:-1]:
        cur.execute('INSERT INTO messages (chat_id, sender_id, text, created_at) VALUES (?, ?, ?, ?)',
                    (chat_id, user_ids[uname], text, created))
    cur.execute('INSERT INTO messages (chat_id, sender_id, text, created_at) VALUES (?, ?, ?, ?)',
                (chat_id, user_ids['aliona'], 'отлично, значит не бот =)', now - timedelta(minutes=10)))


    cur.execute('INSERT INTO chats (is_group) VALUES (0) RETURNING id')
    chat_id_2 = cur.fetchone()[0]
    cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id_2, user_ids['jay']))
    cur.execute('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', (chat_id_2, user_ids['alex']))

    messages_data_2 = [
        ('jay',  'привет! спасибо, что позвал на сайт',                    now - timedelta(hours=6)),
        ('alex', 'не за что. тут спокойно, никто не спамит',                now - timedelta(hours=5, minutes=50)),
        ('jay',  'вижу. кстати, ты в «Кино и сериалы»?',                    now - timedelta(hours=5)),
        ('alex', 'нет, я больше по кулинарии. но кино тоже смотрю',         now - timedelta(hours=4, minutes=50)),
        ('jay',  'давай как-нибудь обсудим. я как раз ищу, что посмотреть', now - timedelta(hours=4)),
        ('alex', 'давай. скинь свой топ-5, я гляну',                        now - timedelta(hours=3)),
        ('jay',  'уже выложил в сообществе. зацени =)',                     now - timedelta(hours=1)),
    ]
    for uname, text, created in messages_data_2:
        cur.execute('INSERT INTO messages (chat_id, sender_id, text, created_at) VALUES (?, ?, ?, ?)',
                    (chat_id_2, user_ids[uname], text, created))

    # уведовления
    try:
        cur.execute('INSERT INTO notifications (user_id, type, message) VALUES (?, ?, ?)',
                    (user_ids['aliona'], 'info', 'Добро пожаловать на SpamWEB!'))
        cur.execute('INSERT INTO notifications (user_id, type, message) VALUES (?, ?, ?)',
                    (user_ids['aliona'], 'info', 'алекс хочет добавить вас в друзья.'))
        cur.execute('INSERT INTO notifications (user_id, type, message) VALUES (?, ?, ?)',
                    (user_ids['jay'], 'info', 'новая запись в сообществе «Кино и сериалы»'))
        cur.execute('INSERT INTO notifications (user_id, type, message) VALUES (?, ?, ?)',
                    (user_ids['ivan'], 'info', 'алекс хочет добавить вас в друзья.'))
    except Exception:
        pass

    return user_ids
