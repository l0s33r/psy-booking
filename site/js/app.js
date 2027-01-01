(function () {
  'use strict';
  const $ = s => document.querySelector(s);
  const all = s => Array.from(document.querySelectorAll(s));
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const fine = matchMedia('(hover:hover) and (pointer:fine)');
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch {} }
  };
  const params = new URLSearchParams(location.search);
  const language = () => document.documentElement.lang;
  function setLang(lang, manual) {
    if (lang !== language()) {
      // Exchange text nodes only, leaving buttons, selections and keyboard focus intact.
      all('[data-swap]').forEach(node => {
        const text = node.textContent;
        node.textContent = node.dataset.swap;
        node.dataset.swap = text;
      });
      for (const attr of ['alt','aria-label']) {
        const key = 'data-swap-' + attr;
        all('[' + key + ']').forEach(node => {
          const value = node.getAttribute(attr);
          node.setAttribute(attr, node.getAttribute(key));
          node.setAttribute(key, value);
        });
      }
      document.documentElement.lang = lang;
      document.title = $('.display .sr').textContent;
      const base = lang === 'en' ? '/en/' : '/';
      all('[data-guide]').forEach(a => a.href = base + a.dataset.guide);
      if (manual) {
        params.delete('lang');
        history.replaceState(null, '', base + (params.size ? '?' + params : '') + location.hash);
      }
    }
    all('a[href^="/docs/"]').forEach(a => { a.search = '?lang=' + lang; });
    window.SITE_LANG = lang;
    if (manual) store.set('lang', lang);
    all('[data-lang]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
    document.dispatchEvent(new Event('langchange'));
  }
  const preferred = params.get('lang') || (language() === 'en' ? 'en' : store.get('lang'));
  setLang(preferred ? (preferred === 'en' ? 'en' : 'ru') : (/^en/i.test(navigator.language) ? 'en' : 'ru'));
  all('[data-lang]').forEach(b => b.addEventListener('click', () => {
    if (language() === b.dataset.lang) return;
    const target = b.dataset.lang;
    const change = () => {
      const anchor = document.elementFromPoint(innerWidth / 2, innerHeight / 2)?.closest('section');
      const before = anchor?.getBoundingClientRect().top;
      setLang(target, true);
      if (anchor && before < 0 && scrollY > 0) {
        scrollBy({top:anchor.getBoundingClientRect().top - before,behavior:'instant'});
      }
    };
    if (!motion.matches && document.startViewTransition) document.startViewTransition(change);
    else {
      change();
      if (!motion.matches) $('main').animate?.([{opacity:.6},{opacity:1}], {duration:300});
    }
  }));
  // ---- mobile nav ------------------------------------------------------------
  var tg = $('.nav-toggle'), menu = $('#menu');
  const navBook = $('.nav .btn');
  const collapsed = matchMedia('(max-width:600px)');
  function placeBooking() {
    (collapsed.matches ? menu : $('.nav')).append(navBook);
  }
  placeBooking();
  collapsed.addEventListener('change', placeBooking);
  var menuOpen = false;
  function setMenu(open) {
    menuOpen = open;
    menu.classList.toggle('open', open);
    tg.setAttribute('aria-expanded', String(open));
  }
  document.addEventListener('focusin', function (e) {
    if (menuOpen && !e.target.closest('.nav')) setMenu(false);
  });
  tg.addEventListener('click', function () { setMenu(!menuOpen); });
  menu.addEventListener('click', function (e) { if (e.target.closest('a')) setMenu(false); });
  // close on Escape / on a tap outside the panel / when the layout returns to desktop
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && menuOpen) { setMenu(false); tg.focus(); } });
  document.addEventListener('click', function (e) {
    if (!menuOpen || e.target.closest('.nav')) return;
    setMenu(false);
  });
  window.addEventListener('resize', function () { if (window.innerWidth > 940 && menuOpen) setMenu(false); });

  // ---- cookies / analytics: nothing loads before an explicit choice ----------------
  var bar = $('#cookieBar'), YM_ID = 110825114;
  function loadMetrica() {
    if (window.__ym) return; window.__ym = true;
    (function (m, e, t, r, i, k, a) { m[i] = m[i] || function () { (m[i].a = m[i].a || []).push(arguments); }; m[i].l = 1 * new Date();
      k = e.createElement(t); a = e.getElementsByTagName(t)[0]; k.async = 1; k.src = r; a.parentNode.insertBefore(k, a); })
      (window, document, 'script', 'https://mc.yandex.ru/metrika/tag.js', 'ym');
    // Session recording (webvisor) and click maps are intentionally OFF: the page contains a booking form.
    window.ym(YM_ID, 'init', { webvisor: false, clickmap: false, trackLinks: false, accurateTrackBounce: false });
  }
  // Only these reviewed, constant event names may leave the browser.
  // Never attach a URL, form field, appointment time or consultation subject.
  const allowedGoals = new Set(['book_click', 'slot_selected', 'format_selected', 'bot_click', 'card_open', 'card_booking_click']);
  window.trackGoal = function (name) {
    try {
      if (store.get('analytics') === 'yes' && window.__ym && allowedGoals.has(name) && typeof window.ym === 'function') {
        window.ym(YM_ID, 'reachGoal', name);
      }
    } catch (e) {}
  };
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href="#booking"]') : null;
    if (a) window.trackGoal('book_click');
  });
  function applyChoice() { if (store.get('analytics') === 'yes') loadMetrica(); bar.hidden = store.get('analytics') !== null; }
  $('#cookieAccept').addEventListener('click', function () { store.set('analytics', 'yes'); bar.hidden = true; loadMetrica(); });
  $('#cookieDecline').addEventListener('click', function () { store.set('analytics', 'no');
    bar.hidden = true;
    if (window.__ym) {
      window.ym(YM_ID, 'destruct');
      window.__ym = false;
      for (const item of document.cookie.split(';')) {
        const key = item.split('=')[0].trim();
        if (!/^_ym[a-z0-9_]*$/i.test(key)) continue;
        document.cookie = key + '=; Max-Age=0; Path=/';
        document.cookie = key + '=; Max-Age=0; Path=/; Domain=' + location.hostname;
      }
      if (store.get('analytics') === 'no') location.reload();
    }
   });
  $('#cookieSettings').addEventListener('click', function () { bar.hidden = false; });
  applyChoice();

  var revealObserver;
  function show(el) {
    if (revealObserver) revealObserver.unobserve(el);
    el.classList.add('inview');

    function finish() {
      el.classList.remove('reveal', 'inview');
      el.style.removeProperty('--reveal-delay');
    }
    if (motion.matches || el.matches(':focus-within')) finish();
    else setTimeout(finish, 1050);
  }
  if (!motion.matches && 'IntersectionObserver' in window) {
    revealObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting || entry.boundingClientRect.bottom < 0) show(entry.target);
      });
    }, { rootMargin: '0px 0px 7% 0px' });
    var counters = new Map();
    all('[data-reveal]').forEach(function (el) {
      var index = counters.get(el.parentElement) || 0;
      counters.set(el.parentElement, index + 1);
      var delay = Math.min(index, 4) * (window.innerWidth > 940 ? 65 : 30);
      el.style.setProperty('--reveal-delay', delay + 'ms');
      el.classList.add('reveal');
      revealObserver.observe(el);
    });
    document.addEventListener('focusin', function (e) {
      var section = e.target.closest('.reveal');
      if (section) show(section);
    });
  }

  all('details').forEach(function (details) {
    var summary = $('summary', details);
    var animation;
    var expanding;
    function finish() {
      details.open = expanding;
      details.style.overflow = '';
      animation = null;

    }
    summary.addEventListener('click', function (event) {
      if (motion.matches || !details.animate) return;
      event.preventDefault();
      var start = details.getBoundingClientRect().height;
      expanding = animation ? !expanding : !details.open;
      if (animation) animation.cancel();
      details.open = expanding;
      var end = details.getBoundingClientRect().height;
      details.open = true;
      details.style.overflow = 'hidden';
      animation = details.animate([{height:start+'px'}, {height:end+'px'}],
        {duration: expanding ? 340 : 240, easing:'cubic-bezier(.2,.7,.2,1)'});
      animation.onfinish = finish;
    });
  });

  var portrait = $('.blob-c');
  portrait.addEventListener('pointermove', function (event) {
    if (motion.matches || !fine.matches) return;
    var rect = portrait.getBoundingClientRect();
    var x = (event.clientX - rect.left) / rect.width - .5;
    var y = (event.clientY - rect.top) / rect.height - .5;
    portrait.style.transform = 'perspective(900px) rotateY(' + x * 5 + 'deg) rotateX(' + -y * 5 + 'deg)';
  });
  portrait.addEventListener('pointerleave', function () { portrait.style.transform = ''; });

  const garden = $('.garden');
  const nav = $('.nav');
  const links = all('.menu a');
  // Scroll work is coalesced into a single frame and never changes layout.
  let pending = false;
  function frame() {
    pending = false;
    const y = scrollY;
    const at = links.filter(a => $(a.hash).getBoundingClientRect().top < innerHeight * .42).pop();
    nav.classList.toggle('scrolled', y > 30);
    for (const a of links) {
      if (a === at) a.setAttribute('aria-current','location');
      else a.removeAttribute('aria-current');
    }
    if (y < innerHeight * 1.6 || motion.matches) {
      garden.style.setProperty('--tilt', motion.matches ? '0deg' : Math.min(y / 280, 2.6) + 'deg');
      $('.heart').style.rotate = (motion.matches ? 0 : Math.min(28, y / 18)) + 'deg';
    }
  }
  function queue() {
    if (!pending) { pending = true; requestAnimationFrame(frame); }
  }
  window.addEventListener('scroll', queue, {passive:true});
  window.addEventListener('resize', queue);
  motion.addEventListener('change', () => {
    if (motion.matches) all('.reveal').forEach(show);
    queue();
  });
  frame();

  const cards = JSON.parse($('.gifts').dataset.cards);
  const cardPath = () => '/cards/' + (language() === 'en' ? 'en-' : '') + gift;
  const buttons = all('[data-gift]');
  const received = Object.prototype.hasOwnProperty.call(cards,params.get('gift'));
  let gift = received ? params.get('gift') : 'here';
  const status = $('#copyStatus');
  const fallback = $('#copyLink');
  function renderCard() {
    const card = $('.postcard');
    const [title, message] = cards[gift][language()];
    if (!navigator.share) {
      $('#send').textContent = language() === 'ru' ? 'Получить в Telegram' : 'Get in Telegram';
    }
    $('#greeting').textContent = title;
    $('#practice').textContent = message;
    $('#openCard').href = cardPath() + '.html';
    $('#cardImage').src = $('#saveCard').href = cardPath() + '.jpg';
    status.textContent = '';
    fallback.hidden = true;
    buttons.forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.gift === gift));
    });
    if (!motion.matches) card.animate?.([{transform:'rotate(-4deg) scale(.95)',opacity:.5}, {transform:'rotate(2deg)', opacity:1}], {duration:480,easing:'cubic-bezier(.15,.85,.2,1)'});
  }
  function url() {
    return 'https://juliaturbasova.ru' + cardPath() + '.html';
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(url());
      status.textContent = language() === 'ru' ? 'Ссылка скопирована' : 'Link copied';
    } catch {
      fallback.value = url();
      fallback.hidden = false;
      fallback.select();
      status.textContent = language() === 'ru' ? 'Скопируйте ссылку ниже' : 'Copy the link below';
    }
  }
  buttons.forEach(b => b.onclick = () => { gift = b.dataset.gift; renderCard(); });
  $('#copy').onclick = copy;
  $('#send').onclick = async () => {
    const link = url();
    const text = cards[gift][language()].join('\n\n');
    const imagePath = cardPath() + '.jpg';
    if (!navigator.share) {
      const id = (language() === 'en' ? 'en_' : '') + gift;
      window.open('https://t.me/juliaturbasovabot?start=card_' + id, '_blank', 'noopener,noreferrer');
      return;
    }
    let payload = {text, url:link};
    if (navigator.canShare && window.File) {
      try {
        const response = await fetch(imagePath);
        const blob = await response.blob();
        if (response.ok && blob.type === 'image/jpeg') {
          const files = [new File([blob], imagePath.split('/').pop(), {type:blob.type})];
          if (navigator.canShare({files})) payload = {files};
        }
      } catch { /* The text and link still work without the image. */ }
    }
    try { await navigator.share(payload); }
    catch (error) {
      if (error.name !== 'AbortError') status.textContent = language() === 'ru'
        ? 'Не удалось отправить. Скачайте открытку или скопируйте ссылку.'
        : 'Sharing failed. Download the card or copy its link.';
    }
  };
  document.addEventListener('langchange', renderCard);
  renderCard();
  if (received) {
    document.body.classList.add('invited');
    window.trackGoal('card_open');
    $('#cookieAccept').addEventListener('click', () => window.trackGoal('card_open'), {once:true});
  }
})();
