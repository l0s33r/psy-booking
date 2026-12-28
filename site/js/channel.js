(() => {
  'use strict';
  const posts = document.querySelector('#posts');
  const reader = document.querySelector('#reader');
  const date = reader.querySelector('time');

  function localize() {
    const english = document.documentElement.lang === 'en';
    const format = new Intl.DateTimeFormat(english ? 'en-GB' : 'ru-RU', {
      dateStyle: 'long', timeZone: 'Europe/Moscow'
    });
    for (const time of document.querySelectorAll('#channel time[datetime]')) {
      time.textContent = format.format(new Date(time.dateTime));
    }
    for (const label of posts.querySelectorAll('.arrow')) {
      label.textContent = english ? 'Read in Russian' : 'Читать целиком';
    }
  }

  function addPost(post) {
    if (!/^[1-9]\d{0,9}$/.test(post.id) || !Number.isFinite(Date.parse(post.date)) ||
        typeof post.text !== 'string' || !post.text.trim()) return;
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
    button.append(stamp, preview, label);
    button.addEventListener('click', () => {
      date.dateTime = stamp.dateTime;
      date.textContent = stamp.textContent;
      reader.querySelector('p').textContent = post.text;
      reader.querySelector('a').href = 'https://t.me/berezhny_dialog/' + post.id;
      reader.showModal();
      reader.querySelector('p').scrollTop = 0;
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
