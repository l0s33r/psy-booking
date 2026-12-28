(() => {
  const root = document.documentElement;
  const url = new URL(location.href);
  const toc = document.querySelector('.contents');
  const home = document.querySelector('.brand');
  const print = document.querySelector('#print');
  function select(lang, manual) {
    root.lang = lang;
    const english = lang === 'en';
    const block = document.querySelector('.doc .wrap > div[data-l="'+lang+'"]');
    document.title = document.querySelector('h1 [data-l="'+lang+'"]').textContent + (english ? ' — Julia Turbasova' : ' — Юлия Турбасова');
    home.href = english ? '/en/' : '/?lang=ru';
    document.querySelectorAll('[data-lang]').forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.lang === lang)));
    document.querySelectorAll('a[href*=".html"]').forEach(a => {
      if (a.origin === location.origin && a.pathname.startsWith('/docs/')) a.search = '?lang='+lang;
    });
    toc.replaceChildren();
    block.querySelectorAll('h2').forEach((h,i) => {
      const a = document.createElement('a');
      h.id = lang + '-' + (i+1);
      a.href = '#' + h.id;
      a.textContent = h.textContent;
      toc.append(a);
    });
    toc.parentElement.hidden = !toc.children.length;
    if (manual) {
      try { localStorage.setItem('lang',lang); } catch {}
      url.searchParams.set('lang',lang);
      url.hash = '';
      history.replaceState(null,'',url);
    }
  }
  document.querySelectorAll('[data-lang]').forEach(btn => btn.onclick = () => {
    const update = () => select(btn.dataset.lang,true);
    if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(update);
    else update();
  });
  print.hidden = false;
  print.onclick = () => window.print();
  let pref;
  try { pref = localStorage.getItem('lang'); } catch {}
  select((url.searchParams.get('lang') || pref) === 'en' ? 'en' : 'ru',false);
})();
