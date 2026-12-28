(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var all = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };

  // ---- language -------------------------------------------------------------
  var ru = new Map();   // original (RU) content captured from the DOM
  all('[data-i18n],[data-i18n-html],[data-i18n-alt],[data-i18n-aria]').forEach(function (el) {
    ru.set(el, { t: el.textContent, h: el.innerHTML, a: el.getAttribute('alt'), aria: el.getAttribute('aria-label') });
  });
  function setLang(lang) {
    lang = lang === 'en' ? 'en' : 'ru';
    document.documentElement.lang = lang;
    window.SITE_LANG = lang;
    all('[data-i18n],[data-i18n-html]').forEach(function (el) {
      var key = el.getAttribute('data-i18n') || el.getAttribute('data-i18n-html'), o = ru.get(el);
      if (lang === 'ru') { if (el.hasAttribute('data-i18n-html')) el.innerHTML = o.h; else el.textContent = o.t; }
      else if (window.I18N_EN[key] != null) { if (el.hasAttribute('data-i18n-html')) el.innerHTML = window.I18N_EN[key]; else el.textContent = window.I18N_EN[key]; }
    });
    all('[data-i18n-alt]').forEach(function (el) { el.setAttribute('alt', lang === 'ru' ? ru.get(el).a : window.I18N_EN[el.getAttribute('data-i18n-alt')]); });
    all('[data-i18n-aria]').forEach(function (el) {
      var key = el.getAttribute('data-i18n-aria'), o = ru.get(el);
      var v = lang === 'ru' ? o.aria : window.I18N_EN[key];
      if (v != null) el.setAttribute('aria-label', v);
    });
    all('[data-lang]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.lang === lang)); });
    document.title = lang === 'ru' ? 'Юлия Турбасова — психолог, онлайн-консультации для взрослых' : window.I18N_EN.page_title;
    var desc = document.querySelector('meta[name="description"]');
    if (desc) desc.setAttribute('content', lang === 'ru'
      ? 'Юлия Турбасова (Турбасова Юлия Игоревна) — психолог. Индивидуальные онлайн-консультации для взрослых по всему миру: тревога, отношения, поиск опор. Запись онлайн.'
      : window.I18N_EN.page_description);
    var ogTitle = document.querySelector('meta[property="og:title"]');
    var ogDesc = document.querySelector('meta[property="og:description"]');
    if (ogTitle) ogTitle.setAttribute('content', lang === 'ru' ? 'Юлия Турбасова — психолог, онлайн-консультации для взрослых' : window.I18N_EN.page_title);
    if (ogDesc) ogDesc.setAttribute('content', lang === 'ru' ? 'Индивидуальные онлайн-консультации для взрослых по всему миру. Юлия Турбасова — психолог. Запись онлайн.' : window.I18N_EN.page_description);
    store.set('lang', lang);
    document.dispatchEvent(new CustomEvent('langchange', { detail: lang }));
  }
  all('[data-lang]').forEach(function (b) { b.addEventListener('click', function () { setLang(b.dataset.lang); }); });
  var queryLang = null;
  try {
    var q = new URLSearchParams(window.location.search).get('lang');
    if (q === 'en' || q === 'ru') queryLang = q;
  } catch (e) {}
  var saved = store.get('lang');
  setLang(queryLang || (saved === 'en' || (!saved && /^en/i.test(navigator.language || '')) ? 'en' : 'ru'));

  // ---- mobile nav ------------------------------------------------------------
  var tg = $('.nav-toggle'), menu = $('#menu');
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
  window.addEventListener('resize', function () { if (window.innerWidth > 900 && menuOpen) setMenu(false); });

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
  window.trackGoal = function (name) {
    try { if (typeof window.ym === 'function') window.ym(YM_ID, 'reachGoal', name); } catch (e) {}
  };
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href="#booking"]') : null;
    if (a) window.trackGoal('book_click');
  });
  function applyChoice() { if (store.get('analytics') === 'yes') loadMetrica(); bar.hidden = store.get('analytics') !== null; }
  $('#cookieAccept').addEventListener('click', function () { store.set('analytics', 'yes'); applyChoice(); });
  $('#cookieDecline').addEventListener('click', function () { store.set('analytics', 'no'); applyChoice(); });
  $('#cookieSettings').addEventListener('click', function () { bar.hidden = false; });
  applyChoice();

  // Show each section once. Keyboard focus must never land on hidden content.
  var motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  var fine = window.matchMedia('(hover:hover) and (pointer:fine)');
  var nav = $('.nav');
  var panel = $('.blob-panel');
  var revealObserver;
  function show(el) {
    if (revealObserver) revealObserver.unobserve(el);
    el.classList.add('inview');
    if (el === panel) el.classList.add('words-in');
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
      var delay = Math.min(index, 4) * (window.innerWidth > 900 ? 65 : 30);
      el.style.setProperty('--reveal-delay', delay + 'ms');
      el.classList.add('reveal');
      revealObserver.observe(el);
    });
    document.addEventListener('focusin', function (e) {
      var section = e.target.closest('.reveal');
      if (section) show(section);
    });
  } else panel.classList.add('words-in');

  var layers = all('[data-parallax]').map(function (el) {
    return { el: el, img: el.querySelector('img'), speed: Number(el.dataset.parallax) };
  });
  var links = all('.menu a[href^="#"]:not(.btn)').map(function (a) {
    return { link: a, section: document.getElementById(a.hash.slice(1)) };
  }).filter(function (item) { return item.section; });
  var active;
  var pending = false;
  function frame() {
    pending = false;
    var height = window.innerHeight;
    var current = null;
    var top = -Infinity;
    links.forEach(function (item) {
      var y = item.section.getBoundingClientRect().top;
      if (y <= height * .4 && y > top) { top = y; current = item.link; }
    });
    var offsets = layers.map(function (layer) {
      if (!fine.matches || motion.matches) return '';
      var r = layer.el.getBoundingClientRect();
      if (r.bottom < 0 || r.top > height) return null;
      // Stay within the image's 4% overscan even on tall screens.
      var limit = r.height * .039;
      var dy = (height / 2 - r.top - r.height / 2) * layer.speed;
      return 'translate3d(0,' + Math.max(-limit, Math.min(limit, dy)).toFixed(2) + 'px,0) scale(1.08)';
    });
    nav.classList.toggle('scrolled', window.scrollY > 24);
    if (active !== current) {
      if (active) { active.classList.remove('active'); active.removeAttribute('aria-current'); }
      if (current) { current.classList.add('active'); current.setAttribute('aria-current', 'location'); }
      active = current;
    }
    layers.forEach(function (layer, i) {
      if (offsets[i] !== null && offsets[i] !== layer.last) {
        layer.img.style.transform = layer.last = offsets[i];
      }
    });
  }
  function queueFrame() {
    if (!pending) { pending = true; requestAnimationFrame(frame); }
  }
  window.addEventListener('scroll', queueFrame, { passive: true });
  window.addEventListener('resize', queueFrame);
  document.addEventListener('langchange', queueFrame);
  frame();

  var statementEl = $('.blob-panel p');
    var STATEMENT_PHRASES = {
      ru: [
        'Помогаю находить опоры внутри себя и постепенно выстраивать жизнь, в которой вам будет легче дышать.',
        'Создаю пространство, чтобы вы смогли услышать себя и двигаться в своём собственном темпе.',
        'Вместе разберём, что мешает дышать, и найдём опоры, которые уже есть в вас.',
        'Не спешу с готовыми ответами: сначала понять вас, и только потом идти вперёд вместе.',
        'Помогу вернуть ощущение опор и уверенности в собственных шагах.',
        'Буду рядом, чтобы разложить сложное по частям и выдохнуть.'
      ],
      en: [
        'Together we can find what helps you feel steady and build a life with room to breathe.',
        'Here you can listen to yourself and move at your own pace.',
        'We can talk through what weighs on you and find the strengths you already have.',
        'I take time to understand you before we decide together where to start.',
        'I’ll help you regain your footing and feel more confident in your decisions.',
        'When everything feels tangled, we can take it one piece at a time.'
      ]
    };

  function language() { return document.documentElement.lang === 'en' ? 'en' : 'ru'; }
  function dailyPhrase() {
    var today = new Date();
    var day = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()) / 86400000;
    var pool = STATEMENT_PHRASES[language()];
    var phrase = pool[day % pool.length];
    if (statementEl.textContent === phrase) return;
    statementEl.textContent = phrase;
    if (motion.matches || panel.classList.contains('words-in')) return;
    statementEl.textContent = '';
    phrase.split(' ').forEach(function (word, i) {
      var span = document.createElement('span');
      span.textContent = word;
      span.className = 'w';
      span.style.transitionDelay = Math.min(i * 32, 440) + 'ms';
      if (i) statementEl.append(' ');
      statementEl.append(span);
    });
  }
  dailyPhrase();

  // Let the browser handle disclosure semantics. Reverse a running animation
  // from its current height so rapid clicks never leave a clipped answer.
  all('details').forEach(function (details) {
    var summary = $('summary', details);
    var animation;
    var expanding;
    function finish() {
      details.open = expanding;
      details.style.overflow = '';
      animation = null;
      queueFrame();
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

  var strip = $('.strip');
  var phrase = $('span', strip);
  var phrases = {
    ru: ['Без оценок.', 'Без спешки.', 'В вашем темпе.'],
    en: ['No judgement.', 'No rush.', 'At your pace.']
  };
  var index = 0;
  var visible = false;
  var timer;
  function syncStrip() {
    clearTimeout(timer);
    strip.classList.remove('hide');
    var list = phrases[language()];
    phrase.textContent = motion.matches ? list.join(' ') : list[index];
    if (motion.matches || document.hidden || !visible) return;
    timer = setTimeout(function () {
      strip.classList.add('hide');
      timer = setTimeout(function () {
        index = (index + 1) % list.length;
        syncStrip();
      }, 310);
    }, 3200);
  }
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (entries) {
      visible = entries[0].isIntersecting;
      syncStrip();
    }).observe(strip);
  }
  syncStrip();
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) dailyPhrase();
    syncStrip();
  });
  document.addEventListener('langchange', function () {
    index = 0;
    syncStrip();
    dailyPhrase();
    if (!motion.matches) {
      all('h1,h2,.hero-copy .lead').forEach(function (el) {
        if (el.animate) el.animate([{opacity:.55}, {opacity:1}], {duration:240});
      });
    }
  });
  motion.addEventListener('change', function () {
    if (motion.matches) all('.reveal').forEach(show);
    syncStrip();
    queueFrame();
  });
})();
