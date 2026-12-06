document.addEventListener('DOMContentLoaded', function () {
// комментарий
    document.querySelectorAll('.comment-focus-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var el = document.getElementById(btn.dataset.target);
            if (el) {
                el.focus();
                el.scrollIntoView({ block: 'center', behavior: 'smooth' });
            }
        });
    });

// читать далее/скрыть
    document.querySelectorAll('.post-more-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var body = btn.closest('.post-body');
            if (!body) {
                var prev = btn.previousElementSibling;
                if (prev && prev.classList.contains('post-body')) body = prev;
            }
            if (!body) return;

            var short = body.querySelector('.post-short');
            var full  = body.querySelector('.post-full');
            if (!short || !full) return;

            var isOpen = full.style.display !== 'none' && full.style.display !== '';
            if (isOpen) {
                full.style.display = 'none';
                short.style.display = 'block';
                // Меняем текст только если кнопка ОДНА (вне .post-body — как в _post.html)
                if (!body.contains(btn)) btn.textContent = 'Читать далее';
            } else {
                full.style.display = 'block';
                short.style.display = 'none';
                if (!body.contains(btn)) btn.textContent = 'Скрыть';
            }
        });
    });

// пикселизация фотографий
    var images = document.querySelectorAll(
        '.post-image, .profile-cover-img, .avatar img, .post-avatar img, ' +
        '.comment-avatar img, .mini-avatar img, .community-post-source-avatar img, ' +
        '.community-member-avatar img'
    );
    images.forEach(function (img) {
        if (img.complete) degradeImage(img);
        else {
            img.addEventListener('load', function () { degradeImage(img); });
            img.addEventListener('error', function () { img.src = '/static/default_avatar.png'; });
        }
    });

    function degradeImage(img) {
        if (img.dataset.degraded || img.naturalWidth < 50) return;
        if (!img.dataset.originalSrc) img.dataset.originalSrc = img.src;
        img.dataset.degraded = 'true';
        try {
            var canvas = document.createElement('canvas');
            var ctx = canvas.getContext('2d');
            var isAvatar = img.closest('.avatar') || img.closest('.post-avatar') ||
                           img.closest('.comment-avatar') || img.closest('.mini-avatar') ||
                           img.closest('.community-member-avatar') ||
                           img.closest('.community-post-source-avatar');
            var targetWidth = isAvatar ? 96 : 300;
            var scale = targetWidth / img.naturalWidth;
            canvas.width = targetWidth;
            canvas.height = img.naturalHeight * scale;
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

            var finalCanvas = document.createElement('canvas');
            finalCanvas.width = img.naturalWidth;
            finalCanvas.height = img.naturalHeight;
            var fCtx = finalCanvas.getContext('2d');
            fCtx.imageSmoothingEnabled = false;
            fCtx.drawImage(canvas, 0, 0, img.naturalWidth, img.naturalHeight);
            img.src = finalCanvas.toDataURL('image/jpeg', 0.4);
        } catch (e) {}
    }

// просмотр изображения как есть
    var imageModal = document.getElementById('image-modal');
    if (imageModal) {
        document.querySelectorAll('.post-image').forEach(function (img) {
            img.addEventListener('click', function (e) {
                e.preventDefault();
                document.getElementById('modal-img').src = img.dataset.originalSrc || img.src;
                imageModal.classList.add('active');
            });
        });
        imageModal.addEventListener('click', function () {
            imageModal.classList.remove('active');
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') imageModal.classList.remove('active');
        });
    }

// виджет с midi
    var retroSprite = document.getElementById('retro-sprite');
    var retroAudio  = document.getElementById('retro-bg-audio');
    var retroTracks = [
        '/static/audio/spamton_midi.mp3',
        '/static/audio/big_shot_midi.mp3',
        '/static/audio/nows_your_chance.mp3'
    ];
    var isMusicPlaying = false;
    if (retroSprite && retroAudio) {
        retroSprite.addEventListener('click', function () {
            isMusicPlaying = !isMusicPlaying;
            if (isMusicPlaying) {
                retroSprite.src = '/static/sprites/spamdance.gif';
                retroAudio.src = retroTracks[Math.floor(Math.random() * retroTracks.length)];
                retroAudio.play().catch(function () { isMusicPlaying = false; });
            } else {
                retroSprite.src = '/static/sprites/spamton_idle.png';
                retroAudio.pause();
                retroAudio.currentTime = 0;
            }
        });
    }

// чат
    var chatContainer = document.getElementById('chat-messages');
    var chatForm      = document.getElementById('chat-form');

    function appendChatMessage(data) {
        if (!chatContainer) return;
        var placeholder = chatContainer.querySelector('.chat-empty-msg');
        if (placeholder) placeholder.remove();

        var isSelf = CURRENT_USER_ID == data.sender_id;
        var safeText = data.text
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');

        var deleteForm = isSelf
            ? '<form method="post" action="/messages/message/' + data.id + '/delete" class="msg-delete-form">' +
              '<button type="submit" class="msg-delete" title="Удалить сообщение">✕</button></form>'
            : '';

        var html =
            '<div class="chat-msg-row ' + (isSelf ? 'self' : '') + '" data-msg-id="' + data.id + '">' +
                '<img src="' + data.avatar_url + '" class="chat-avatar">' +
                '<div class="chat-bubble ' + (isSelf ? 'self' : '') + '">' +
                    '<div class="chat-time">' + data.created_at + '</div>' +
                    '<div class="chat-text">' + safeText + '</div>' +
                    deleteForm +
                '</div>' +
            '</div>';
        chatContainer.insertAdjacentHTML('beforeend', html);
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }

    if (chatContainer) {
        chatContainer.scrollTop = chatContainer.scrollHeight;
        var msgBadge = document.getElementById('msg-badge');
        if (msgBadge) msgBadge.remove();

        if (chatForm) {
            chatForm.addEventListener('submit', function (e) {
                e.preventDefault();
                var input = chatForm.querySelector('input[name="text"]');
                var text = input.value.trim();
                if (!text) return;
                input.value = '';

                fetch(window.location.href, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/x-www-form-urlencoded',
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: 'text=' + encodeURIComponent(text)
                })
                .then(function (r) { return r.json(); })
                .then(function (res) {
                    if (res.status === 'ok') appendChatMessage(res.message);
                })
                .catch(function (err) { console.error('Ошибка отправки:', err); });
            });
        }
    }

// сокет
    if (typeof io !== 'undefined') {
        var socket = io({ transports: ['polling'] });

        socket.on('new_post', function (data) {
            var newsLink = document.querySelector('a[href="/"]');
            if (newsLink && !newsLink.querySelector('.badge-new')) {
                newsLink.insertAdjacentHTML('beforeend', '<span class="badge-new">NEW!</span>');
            }
            if (window.location.pathname === '/' && !document.querySelector('.flash-dynamic')) {
                var main = document.querySelector('.main-content');
                if (main) {
                    var flash = document.createElement('div');
                    flash.className = 'flash flash-dynamic';
                    flash.textContent = data.author + ' только что опубликовал новую запись!';
                    main.insertBefore(flash, main.firstChild);
                }
            }
        });

        socket.on('new_friend_request', function (data) {
            if (CURRENT_USER_ID && data.to_id === CURRENT_USER_ID) {
                var reqBadge = document.getElementById('req-badge');
                if (!reqBadge) {
                    var friendLink = document.getElementById('friends-sidebar-link');
                    if (friendLink) friendLink.insertAdjacentHTML(
                        'beforeend', '<span class="badge-new" id="req-badge">1</span>'
                    );
                } else {
                    reqBadge.textContent = parseInt(reqBadge.textContent) + 1;
                }
            }
        });

        socket.on('new_message', function (data) {
            if (chatContainer && chatContainer.dataset.chatId == data.chat_id) {
                fetch('/messages/' + data.chat_id + '/mark_read', {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                if (CURRENT_USER_ID != data.sender_id) {
                    appendChatMessage(data);
                }
            } else {
                var msgBadgeEl = document.getElementById('msg-badge');
                if (!msgBadgeEl) {
                    var msgLink = document.getElementById('messages-sidebar-link');
                    if (msgLink) msgLink.insertAdjacentHTML(
                        'beforeend', '<span class="badge-new" id="msg-badge">1</span>'
                    );
                } else {
                    msgBadgeEl.textContent = parseInt(msgBadgeEl.textContent) + 1;
                }
            }
        });

        socket.on('message_deleted', function (data) {
            if (chatContainer && chatContainer.dataset.chatId == data.chat_id) {
                var el = chatContainer.querySelector('.chat-msg-row[data-msg-id="' + data.msg_id + '"]');
                if (el) el.remove();
                if (!chatContainer.querySelector('.chat-msg-row')) {
                    chatContainer.insertAdjacentHTML(
                        'beforeend',
                        '<p class="text-muted chat-empty-msg" style="text-align:center; margin-top:20px;">' +
                        'История сообщений пуста. Напишите первым!</p>'
                    );
                }
            }
        });

        socket.on('history_cleared', function (data) {
            if (chatContainer && chatContainer.dataset.chatId == data.chat_id) {
                chatContainer.innerHTML =
                    '<p class="text-muted chat-empty-msg" style="text-align:center; margin-top:20px;">' +
                    'История сообщений пуста. Напишите первым!</p>';
            }
        });
    }
});