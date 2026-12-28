// Render both locales up front. Each translated node also carries its counterpart
// so an in-page language change can keep the calendar and quiz state intact.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('..', import.meta.url)));
const read = file => fs.readFileSync('scripts/' + file, 'utf8');
const home = read('home.html');
const en = JSON.parse(read('en.json'));
const guides = JSON.parse(read('guides.json'));
const root = 'https://juliaturbasova.ru';
const urls = ['consent','privacy','terms','cookies'].map(doc => '/docs/' + doc + '.html');
const attr = str => str.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
function emit(file, text) {
  if (process.argv.includes('--check')) {
    if (fs.readFileSync(file, 'utf8') !== text) throw Error('Run node scripts/pages.mjs to refresh ' + file);
    return;
  }
  fs.mkdirSync(path.dirname(file), {recursive:true});
  fs.writeFileSync(file, text);
}

const cards = JSON.parse(read('cards.json'));
for (const [i, [id, translations]] of Object.entries(cards).entries()) {
  for (const [lang, [title, message, practice, exercise]] of Object.entries(translations)) {
    const ru = lang === 'ru';
    const name = (ru ? '' : 'en-') + id;
    const url = root+'/cards/'+name;
    emit('site/cards/'+name+'.html', `<!doctype html>
<html lang="${lang}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${attr(title)}</title>
<meta name="robots" content="noindex,follow">
<meta property="og:type" content="website"><meta property="og:url" content="${url}.html">
<meta property="og:title" content="${attr(title)}"><meta property="og:description" content="${attr(message)}">
<meta property="og:image" content="${url}.jpg"><meta property="og:image:alt" content="${attr(title+' — '+message)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="900">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/images/favicon.svg"><link rel="stylesheet" href="/css/style.css?v=cards1">
<link rel="stylesheet" href="/css/card.css">
</head><body><main>
<nav><a href="${ru?'/':'/en/'}#share">${ru?'Выбрать открытку':'Choose a card'}</a>
<a href="${ru?'en-':''}${id}.html" hreflang="${ru?'en':'ru'}">${ru?'English':'Русский'}</a></nav>
<article class="letter ${id}">
<i class="sketch s${i}" aria-hidden="true"></i>
<h1>${attr(title)}</h1><p>${attr(message)}</p>
</article>
<a class="btn btn-primary" download href="${name}.jpg">${ru?'Сохранить открытку':'Save card'}</a>
<section><h2>${attr(practice)}</h2><p>${attr(exercise)}</p></section>
<a href="${ru?'/?lang=ru':'/en/'}#about">${ru?'Психолог Юлия Турбасова':'Julia Turbasova · Psychologist'}</a>
</main></body></html>\n`);
  }
}

for (const lang of ['ru','en']) {
  const russian = lang === 'ru';
  const pick = (a,b) => russian ? a : b;
  const base = pick('/', '/en/');
  const other = pick('en','ru');
  const name = pick('Юлия Турбасова','Julia Turbasova');
  const person = {'@type':'Person','@id':root+'/#person',name,alternateName:['Турбасова Юлия Игоревна','Julia Turbasova'],
    url:root+'/',jobTitle:pick('Психолог','Psychologist'),image:root+'/images/julia-1.jpg',
    sameAs:['https://t.me/psycho_julia','https://vk.ru/club240296520','https://t.me/berezhny_dialog','https://www.avito.ru/user/74664c97c73a208ea9275a5a7291e1ad/profile?src=sharing']};
  const author = {'@id':person['@id']};
  function page(slug, title, description, graph, body) {
    const url = root+base+slug;
    const cover = root+'/images/'+pick('','en-')+'og-cover.jpg';
    urls.push(base+slug);
    const heading = attr(title), desc = attr(description);
    const html = `<!doctype html>
<html lang="${lang}"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>${heading}</title>
<meta name="description" content="${desc}">
<meta name="author" content="${name}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="${url}">
<link rel="alternate" hreflang="ru" href="${root}/${slug}">
<link rel="alternate" hreflang="en" href="${root}/en/${slug}">
<link rel="alternate" hreflang="x-default" href="${root}/${slug}">
<meta property="og:type" content="${slug?'article':'website'}">
<meta property="og:site_name" content="${name}">
<meta property="og:locale" content="${pick('ru_RU','en_US')}">
<meta property="og:title" content="${heading}">
<meta property="og:description" content="${desc}">
<meta property="og:url" content="${url}">
<meta property="og:image" content="${cover}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${name}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="${cover}">
<meta property="og:locale:alternate" content="${pick('en_US','ru_RU')}">
<meta name="theme-color" content="#fbfaf7">
<link rel="icon" href="/images/daisy.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/images/apple-touch-icon.png">
<link rel="preload" as="font" href="/fonts/manrope-${pick('cyrillic','latin')}.woff2" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/css/style.css?v=feed1">
${slug?'':'<link rel="preload" as="image" href="/images/name-'+lang+'.svg">'}
<script type="application/ld+json">${JSON.stringify({'@context':'https://schema.org','@graph':[person,...graph]}).replaceAll('<','\\u003c')}</script>
${slug?'':['i18n','app','booking','quiz','channel'].map(file=>`<script defer src="/js/${file}.js?v=feed1"></script>`).join('\n')}
</head><body>
${body}
</body></html>\n`;
    emit('site'+base+(slug||'index.html'),html);
  }
  const guideLinks = Object.entries(guides).map(([id, data],i)=>{
    const [topic, sub, title,...blocks] = data[lang];
    const slug = id+'.html';
    const article = `<header class="doc-top"><div class="wrap">
<a class="brand" href="${base}"><img src="/images/daisy.svg" width="42" height="42" alt="">${name}</a>
<a href="${pick('/en/','/')+slug}" hreflang="${other}">${other.toUpperCase()}</a></div></header>
<main class="doc guide"><article class="wrap">
<i class="sketch s${i}" aria-hidden="true"></i>
<h1>${title}</h1>
<p class="meta">${name} · ${pick('Психолог онлайн для взрослых','Online psychologist for adults')}</p>
${blocks.map(([h,p])=>`<h2>${h}</h2><p>${p}</p>`).join('\n')}
<a class="btn btn-primary arrow" href="${base}#booking">${pick('Выбрать время','Choose a time')}</a>
<nav class="related">${Object.entries(guides).filter(([k])=>k!==id).map(([k,g])=>`<a href="${base+k}.html">${g[lang][2]}</a>`).join('')}
<a href="${base}#about">${pick('О психологе','About Julia')}</a><a href="${base}#pricing">${pick('Форматы и стоимость','Sessions and fees')}</a></nav>
</article></main>`;
    page(slug,title+' — '+name,sub+' '+blocks[2][1].split('. ')[0]+'.',
      [{'@type':'Article',headline:title,inLanguage:lang,author,mainEntityOfPage:root+base+slug,image:root+'/images/'+pick('','en-')+'og-cover.jpg'}],article);
    en[id]=data.en[0]; en[id+'_sub']=data.en[1]; en.read='Read more';
    return `<a class="topic" data-reveal href="${base+slug}" data-guide="${slug}"><i class="sketch s${i}" aria-hidden="true"></i><h3 data-i18n="${id}">${data.ru[0]}</h3><p data-i18n="${id}_sub">${data.ru[1]}</p><span class="arrow" data-i18n="read">Подробнее</span></a>`;
  });
  function translation(key,ru) {
    if (!en[key]) throw Error('Missing translation: '+key);
    return [pick(ru,en[key]),attr(pick(en[key],ru))];
  }
  const body = home.replace('{{cards}}',attr(JSON.stringify(cards,(k,v)=>Array.isArray(v)?v.slice(0,2):v))).replace('{{guides}}',guideLinks.join('\n'))
    .replace('{{alternate}}', pick('/en/', '/?lang=ru'))
    .replace('{{lang}}', other.toUpperCase())
    .replace(/href="(\/docs\/[^"]+\.html)"/g,'href="$1?lang='+lang+'"')
    .replace(/data-i18n(?:-html)?="(\w+)">([\s\S]*?)<\//g,(match,k,ru)=>{
      const [label,alt] = translation(k,ru);
      return `data-swap="${alt}">${label}</`;
    })
    .replace(/(aria-label|alt)="([^"]*)" data-i18n-(?:aria|alt)="(\w+)"/g,(_,type,ru,k)=>{
      const [label,alt] = translation(k,ru);
      return `${type}="${label}" data-swap-${type}="${alt}"`;
    });
  const faq = [...body.matchAll(/<summary[^>]*>([^<]+)<\/summary><p[^>]*>([^<]+)<\/p>/g)].map(([,name,text])=>({
    '@type':'Question',name,acceptedAnswer:{'@type':'Answer',text}
  }));
  if(faq.length!==6) throw Error('FAQ content out of sync');
  const durations = [...body.matchAll(/<span class="pill"[^>]*>([^<]+)<\/span>/g)].filter((_,i)=>i%2===0);
  const offers = [...body.matchAll(/<h3[^>]*>([^<]+)<\/h3>\s*<p[^>]*>[^<]+<\/p>\s*<p class="price"[^>]*>(\d+)/g)]
    .map(([,name,price],i)=>({'@type':'Offer',name,description:name+' · '+durations[i][1],price:Number(price),priceCurrency:'RUB',url:root+base+'#pricing'}));
  if(offers.length!==3) throw Error('Pricing content out of sync');
  page('',pick('Юлия Турбасова — психолог онлайн для взрослых','Julia Turbasova — online psychologist for adults'),
    pick('Индивидуальные консультации психолога Юлии Турбасовой онлайн. Тревога, выгорание и отношения. От 1000 ₽ за 60 минут. Выбор времени и запись через Telegram.',
    'Individual online sessions with psychologist Julia Turbasova for anxiety, burnout and relationships. From 1,000 RUB for 60 minutes. Book via Telegram.'),
    [{'@type':'WebSite',url:root+'/',name,publisher:author,inLanguage:['ru','en']},
     {'@type':'Service',name:pick('Онлайн-консультация психолога','Online counselling'),provider:author,offers},
     {'@type':'FAQPage',url:root+base+'#faq',inLanguage:lang,mainEntity:faq}],body);
}
emit('site/sitemap.xml','<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+urls.map(url=>`  <url><loc>${root+url}</loc></url>`).join('\n')+'\n</urlset>\n');
