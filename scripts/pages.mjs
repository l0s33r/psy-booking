// Render both locales up front. Each translated node also carries its counterpart
// so an in-page language change can keep the calendar state intact.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('..', import.meta.url)));
const read = file => fs.readFileSync('scripts/' + file, 'utf8');
const home = read('home.html');
const en = JSON.parse(read('en.json'));
const guides = JSON.parse(read('guides.json'));
const readings = JSON.parse(read('reading.json'));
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
  function breadcrumb(slug, title, parent) {
    const list = [{name:pick('Главная','Home'),url:root+base}];
    if (parent) list.push({name:pick('Материалы','Reading materials'),url:root+base+'guides.html'});
    list.push({name:title,url:root+base+slug});
    const schema = {'@type':'BreadcrumbList',itemListElement:list.map((item,i)=>({'@type':'ListItem',position:i+1,name:item.name,item:item.url}))};
    const html = '<nav class="crumbs" aria-label="'+pick('Путь к странице','Breadcrumb')+'">'+list.map((item,i)=>i===list.length-1?'<span aria-current="page">'+attr(item.name)+'</span>':'<a href="'+item.url.replace(root,'')+'">'+attr(item.name)+'</a>').join('<span aria-hidden="true">/</span>')+'</nav>';
    return {schema,html};
  }
  function subHeader(slug) {
    return `<header class="doc-top"><div class="wrap">
<a class="brand" href="${base}"><img src="/images/daisy.svg" width="42" height="42" alt="">${name}</a>
<a href="${pick('/en/','/')+slug}" hreflang="${other}" lang="${other}">${other.toUpperCase()}</a></div></header>`;
  }
  function trustPanel() {
    return `<aside class="guide-author" aria-label="${pick('О психологе','About the psychologist')}">
<img src="/images/julia-2-480.webp" width="480" height="717" alt="${name}" loading="lazy">
<div><p class="eyebrow">${pick('Психолог','Psychologist')}</p><h2>${name}</h2>
<p>${pick('Индивидуальные онлайн-консультации для взрослых.','Individual online counselling for adults.')}</p>
<a class="more" href="${base}#education">${pick('Образование и дополнительная подготовка','Education and training')}</a>
<a class="more" href="${base}#methods">${pick('Подход к работе','Approach to counselling')}</a></div></aside>`;
  }
  function page(slug, title, description, graph, body, kind = 'website') {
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
${(!slug||kind==='article')?'<meta name="author" content="'+name+'">':''}
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="${url}">
<link rel="alternate" hreflang="ru" href="${root}/${slug}">
<link rel="alternate" hreflang="en" href="${root}/en/${slug}">
<link rel="alternate" hreflang="x-default" href="${root}/${slug}">
<meta property="og:type" content="${kind}">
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
<link rel="stylesheet" href="/css/style.css?v=${kind==='article'?'media1':'growth1'}">
${slug?'':'<link rel="preload" as="image" href="/images/name-'+lang+'.svg">'}
<script type="application/ld+json">${JSON.stringify({'@context':'https://schema.org','@graph':[person,...graph]}).replaceAll('<','\\u003c')}</script>
${slug?'':['i18n','app','booking','channel'].map(file=>`<script defer src="/js/${file}.js?v=growth1"></script>`).join('\n')}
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
      [{'@type':'Article',headline:title,inLanguage:lang,author,mainEntityOfPage:root+base+slug,image:root+'/images/'+pick('','en-')+'og-cover.jpg'}],article,'article');
    en[id]=data.en[0]; en[id+'_sub']=data.en[1]; en.read='Read more';
    return `<a class="topic" data-reveal href="${base+slug}" data-guide="${slug}"><i class="sketch s${i}" aria-hidden="true"></i><h3 data-i18n="${id}">${data.ru[0]}</h3><p data-i18n="${id}_sub">${data.ru[1]}</p><span class="arrow" data-i18n="read">Подробнее</span></a>`;
  });
  // Editorial information, not clinical advice or claimed personal writing.
  for (const [id, entry] of Object.entries(readings)) {
    const {title,summary,intro,blocks}=entry[lang], slug=id+'.html';
    const crumb=breadcrumb(slug,title,true);
    const dateLabel=new Intl.DateTimeFormat(russian?'ru-RU':'en-GB',{dateStyle:'long',timeZone:'UTC'}).format(new Date(entry.date+'T12:00:00Z'));
    const refs=entry.sources.map(source=>`<li><a href="${attr(source.url)}" rel="noopener noreferrer">${attr(source.label)}</a></li>`);
    const body=`${subHeader(slug)}<main class="doc guide discovery"><article class="wrap">${crumb.html}
<p class="eyebrow">${pick('Практические материалы','Practical information')}</p><h1>${attr(title)}</h1>
<p class="meta">${pick('Материал сайта, подготовленный с помощью ИИ','Site editorial material, prepared with AI assistance')} · <time datetime="${entry.date}">${dateLabel}</time></p>
<p class="reading-intro">${attr(intro)}</p>
${blocks.map(([h,p])=>`<section><h2>${attr(h)}</h2><p>${attr(p)}</p></section>`).join('\n')}
<section class="reading-sources"><h2>${pick('Источники и условия','Sources and conditions')}</h2>
<p>${pick('Это информационный материал сайта, не авторская статья Юлии и не индивидуальная психологическая рекомендация.','This is informational material from the site, not an article personally authored by Julia or individual psychological advice.')}</p><ul>
<li><a href="${base}#about">${pick('Информация о практике','Practice information')}</a></li><li><a href="${base}#pricing">${pick('Форматы и условия записи','Sessions and booking terms')}</a></li><li><a href="/docs/privacy.html?lang=${lang}">${pick('Политика обработки данных','Data processing policy')}</a></li><li><a href="/docs/terms.html?lang=${lang}">${pick('Условия использования','Terms of use')}</a></li>
${refs.join('\n')}</ul></section>
${trustPanel()}<a class="btn btn-primary arrow" href="${base}#booking">${pick('Выбрать время','Choose a time')}</a>
<nav class="related" aria-label="${pick('Читайте также','Read also')}"><a href="${base}guides.html">${pick('Все материалы','All reading materials')}</a><a href="${base}first-visit.html">${pick('Первая встреча','First session')}</a>${Object.entries(readings).filter(([key])=>key!==id).map(([k,v])=>`<a href="${base+k}.html">${attr(v[lang].title)}</a>`).join('')}</nav></article></main>`;
    page(slug,title+' — '+name,summary,[{'@type':'WebPage',name:title,url:root+base+slug,inLanguage:lang,datePublished:entry.date},crumb.schema],body);
  }
  // These pages explain established practice and booking information. They
  // are not new clinical articles or newly attributed expert advice.
  {
    const slug='guides.html';
    const title=pick('Материалы по психологии','Psychology reading materials');
    const desc=pick('Материалы о тревоге, личных границах, эмоциональном выгорании и практических вопросах записи к психологу.','Reading materials about anxiety, personal boundaries, burnout and practical questions about booking a psychologist.');
    const crumb=breadcrumb(slug,title,false);
    const articles=Object.entries(guides).map(([id,data],i)=>{
      const [topic,subtitle,heading]=data[lang];
      return `<a class="reading-card" href="${base+id}.html"><i class="sketch s${i}" aria-hidden="true"></i><div><p class="eyebrow">${attr(topic)}</p><h2>${attr(heading)}</h2><p>${attr(subtitle)}</p><span class="more arrow">${pick('Читать','Read')}</span></div></a>`;
    }).join('\n');
    const practical=Object.entries(readings).map(([id,entry])=>`<a class="reading-card reading-card-info" href="${base+id}.html"><div><p class="eyebrow">${pick('Практические материалы','Practical information')} · <time datetime="${entry.date}">${new Intl.DateTimeFormat(russian?'ru-RU':'en-GB',{dateStyle:'medium',timeZone:'UTC'}).format(new Date(entry.date+'T12:00:00Z'))}</time></p><h2>${attr(entry[lang].title)}</h2><p>${attr(entry[lang].summary)}</p><span class="more arrow">${pick('Читать','Read')}</span></div></a>`).join('\n');
    const body=`${subHeader(slug)}<main class="doc guide discovery"><div class="wrap">
${crumb.html}<h1>${title}</h1><p class="reading-intro">${desc}</p>
<h2>${pick('Психология в повседневной жизни','Psychology in everyday life')}</h2><div class="reading-list">${articles}</div>
<h2>${pick('Перед записью','Before booking')}</h2><div class="reading-list">${practical}</div>
${trustPanel()}<a class="btn btn-primary arrow" href="${base}#booking">${pick('Выбрать время','Choose a time')}</a>
<nav class="related" aria-label="${pick('Информация о консультациях','Consultation information')}"><a href="${base}first-visit.html">${pick('Как проходит первая встреча','What happens in the first session')}</a><a href="${base}#pricing">${pick('Форматы и стоимость','Sessions and fees')}</a></nav></div></main>`;
    page(slug,title+' — '+name,desc,[{'@type':'CollectionPage',name:title,url:root+base+slug,inLanguage:lang,mainEntity:{'@type':'ItemList',itemListElement:[...Object.entries(guides).map(([id,data])=>[id,data[lang][2]]),...Object.entries(readings).map(([id,data])=>[id,data[lang].title])].map(([id,label],i)=>({'@type':'ListItem',position:i+1,name:label,url:root+base+id+'.html'}))}},crumb.schema],body);
  }
  {
    const slug='first-visit.html';
    const title=pick('Первая онлайн-консультация психолога','Your first online counselling session');
    const intro=pick('Можно прийти без готового запроса. Первая встреча — возможность познакомиться, обсудить, что сейчас занимает ваши мысли, и понять, подходит ли вам совместная работа.','You do not need to have it all figured out. The first meeting is an opportunity to get to know each other, discuss what is on your mind, and see if working together feels right.');
    const desc=pick('Как проходит первая встреча у психолога Юлии Турбасовой: индивидуальный онлайн-формат, 60 минут, 1000 ₽, запись через календарь и Telegram.','What to expect in your first session with Julia Turbasova: individual online counselling, 60 minutes, 1000 RUB, booking via the calendar and Telegram.');
    const crumb=breadcrumb(slug,title,false);
    const info=pick([
      ['До встречи','Выберите свободную дату и время по Москве в календаре. В Telegram необходимо подтвердить запись и дать согласие на обработку данных. Условия бронирования и отмены доступны в разделе стоимости и частых вопросов.'],
      ['На встрече','Индивидуальные консультации для взрослых проходят по видеосвязи в Яндекс Телемосте. Ссылка придёт в бот, через который вы записались. Не нужно заранее формулировать идеальный запрос.'],
      ['После встречи','Можно начать с одной консультации. Дальше вы сами решаете, как часто встречаться.'],
      ['Если остались вопросы','Можно написать Юлии перед первой встречей. Консультации не заменяют экстренную помощь; при непосредственной опасности обратитесь в местную экстренную службу (112 в России).']
    ],[
      ['Before the session','Choose an available date and time (Moscow time) in the calendar. Confirm your appointment and consent to data processing in Telegram. Booking and cancellation terms are in the fees and FAQ sections.'],
      ['During the session','Individual consultations for adults take place by video via Yandex Telemost. The joining link arrives in the bot you used to book. You do not need to formulate a perfect question beforehand.'],
      ['After the session','You can start with a single consultation. You decide how often to meet after that.'],
      ['If you have questions','You can contact Julia before the first meeting. Counselling is not a substitute for emergency assistance; in immediate danger, contact your local emergency service (112 in Russia).']
    ]);
    const body=`${subHeader(slug)}<main class="doc guide discovery"><div class="wrap">${crumb.html}
<h1>${title}</h1><p class="reading-intro">${intro}</p>
<div class="visit-facts"><span>${pick('60 минут','60 minutes')}</span><span>${pick('1000 ₽','1000 RUB')}</span><span>${pick('Видеосвязь','Video call')}</span></div>
<a class="btn btn-primary arrow" href="${base}#booking">${pick('Выбрать время','Choose a time')}</a>
${info.map(([h,p])=>`<section><h2>${attr(h)}</h2><p>${attr(p)}</p></section>`).join('\n')}
${trustPanel()}<nav class="related" aria-label="${pick('Подробнее','More information')}"><a href="${base}#pricing">${pick('Форматы и стоимость','Sessions and fees')}</a><a href="${base}#faq">${pick('Частые вопросы','Frequently asked questions')}</a><a href="${base}#contacts">${pick('Связаться с Юлией','Contact Julia')}</a><a href="${base}guides.html">${pick('Материалы','Reading materials')}</a></nav></div></main>`;
    page(slug,title+' — '+name,desc,[{'@type':'WebPage',name:title,url:root+base+slug,inLanguage:lang,about:author},crumb.schema],body);
  }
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
emit('site/sitemap.xml','<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'+urls.map(url=>{
  if (url.startsWith('/docs/')) return `  <url><loc>${root+url}</loc></url>`;
  const ru=url.startsWith('/en/')?'/'+url.slice(4):url;
  const en='/en/'+ru.slice(1);
  return `  <url><loc>${root+url}</loc><xhtml:link rel="alternate" hreflang="ru" href="${root+ru}"/><xhtml:link rel="alternate" hreflang="en" href="${root+en}"/><xhtml:link rel="alternate" hreflang="x-default" href="${root+ru}"/></url>`;
}).join('\n')+'\n</urlset>\n');
