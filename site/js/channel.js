(() => {
  'use strict';
  const posts = document.querySelector('#posts');
  const reader = document.querySelector('#reader');
  const date = reader.querySelector('time');

  const body = reader.querySelector('.post-body');
  const attachments = document.querySelector('#attachments');
  const labels = {
    photo: ['Фото', 'Photo'], voice: ['Голосовое сообщение', 'Voice message'],
    round: ['Видеокружок', 'Video note'], video: ['Видео', 'Video'],
    open: ['Открыть пост', 'Open post'], read: ['Читать целиком', 'Read in Russian'],
    missing: ['Часть вложений доступна только в Telegram.', 'Some attachments are only available on Telegram.']
  };
  const translate = key => labels[key][document.documentElement.lang === 'en' ? 1 : 0];
  function setSource(node, item) {
    if (!item.remote) {
      node.src = '/api/channel.php?file=' + encodeURIComponent(item.file);
      return;
    }
    const match = /^(https:\/\/cdn[0-9]+)\.(?:telesco\.pe|cdn-telegram\.org)(\/file\/[a-zA-Z0-9_.~%+=/?&-]+)$/.exec(item.remote);
    if (!match) return;
    if (node.tagName === 'IMG') node.referrerPolicy = 'no-referrer';
    node.addEventListener('error', event => {
      if (!node.isConnected) return;
      event.stopImmediatePropagation();
      node.src = match[1] + '.telesco.pe' + match[2];
    }, { capture: true, once: true });
    node.src = match[1] + '.cdn-telegram.org' + match[2];
  }

  function unavailable() {
    if (attachments.querySelector('.hint')) return;
    const hint = document.createElement('span');
    hint.className = 'hint';
    hint.textContent = translate('missing');
    attachments.append(hint);
  }

  function showMedia(media, incomplete) {
    attachments.replaceChildren();
    for (const item of media) {
      const node = document.createElement(item.kind === 'photo' ? 'img' : item.kind === 'voice' ? 'audio' : 'video');
      node.className = item.kind;
      if (item.kind === 'photo') {
        node.alt = translate('photo') + ' · ' + date.textContent;
        node.loading = 'lazy';
      } else {
        node.controls = true;
        node.preload = 'none';
        node.playsInline = true;
        node.setAttribute('aria-label', translate(item.kind));
        node.addEventListener('play', () => {
          for (const other of attachments.querySelectorAll('audio,video')) {
            if (other !== node) other.pause();
          }
        });
      }
      node.addEventListener('error', () => {
        if (!node.isConnected) return;
        node.remove();
        unavailable();
      });
      setSource(node, item);
      attachments.append(node);
    }
    if (incomplete) unavailable();
  }

  reader.addEventListener('close', () => {
    for (const player of attachments.querySelectorAll('audio,video')) {
      player.pause();
      player.removeAttribute('src');
      player.load();
    }
    attachments.replaceChildren();
  });

  function localize() {
    const english = document.documentElement.lang === 'en';
    const format = new Intl.DateTimeFormat(english ? 'en-GB' : 'ru-RU', {
      dateStyle: 'long', timeZone: 'Europe/Moscow'
    });
    for (const time of document.querySelectorAll('#channel time[datetime]')) {
      time.textContent = format.format(new Date(time.dateTime));
    }
    for (const label of posts.querySelectorAll('.arrow')) {
      label.textContent = translate(label.dataset.action);
    }
    for (const badge of posts.querySelectorAll('[data-kind]')) {
      badge.textContent = '▶  ' + translate(badge.dataset.kind);
    }
  }

  function addPost(post) {
    if (!/^[1-9]\d{0,9}$/.test(post.id) || !Number.isFinite(Date.parse(post.date)) ||
        typeof post.text !== 'string') return;
    const media = (post.media || []).filter(item => ['photo', 'voice', 'round', 'video'].includes(item.kind));
    if (!post.text.trim() && !media.length && !post.incomplete) return;
    const button = document.createElement('button');
    button.setAttribute('aria-haspopup', 'dialog');
    const stamp = document.createElement('time');
    stamp.dateTime = post.date;
    const preview = document.createElement('span');
    preview.lang = 'ru';
    preview.dir = 'auto';
    preview.textContent = post.text;
    const label = document.createElement('span');
    label.className = 'arrow';
    label.dataset.action = media.length || post.incomplete ? 'open' : 'read';
    button.append(stamp);
    const photo = media.find(item => item.kind === 'photo');
    if (photo) {
      const img = document.createElement('img');
      img.alt = '';
      img.loading = 'lazy';
      img.addEventListener('error', () => img.remove());
      setSource(img, photo);
      button.append(img);
    }
    const playable = media.find(item => item.kind !== 'photo');
    if (playable) {
      const badge = document.createElement('span');
      badge.dataset.kind = playable.kind;
      button.append(badge);
    }
    if (post.text) button.append(preview);
    button.append(label);
    button.addEventListener('click', () => {
      date.dateTime = stamp.dateTime;
      date.textContent = stamp.textContent;
      reader.querySelector('p').textContent = post.text;
      reader.querySelector('a').href = 'https://t.me/berezhny_dialog/' + post.id;
      showMedia(media, post.incomplete);
      reader.showModal();
      body.scrollTop = 0;
    });
    posts.append(button);
  }

  async function load() {
    try {
      const response = await fetch('/api/channel.php', { credentials: 'omit' });
      if (!response.ok) return;
      const feed = await response.json();
      feed.posts.slice(0, 3).forEach(addPost);
      localize();
      posts.hidden = !posts.childElementCount;
    } catch {
      // The static channel link stays available without the feed.
    }
  }
  if (!reader.showModal) return;
  document.addEventListener('langchange', localize);
  const observer = new IntersectionObserver(entries => {
    if (!entries.some(entry => entry.isIntersecting)) return;
    observer.disconnect();
    load();
  }, { rootMargin: '700px' });
  observer.observe(document.querySelector('#channel'));
})();
