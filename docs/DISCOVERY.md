# Search visibility and acquisition / Видимость в поиске и привлечение

[English](#english) · [Русский](#русский)

## English

The public site is a real practice, not a lead-generation microsite. Publish useful content only when Julia has approved authorship and medical or psychological statements. Do not invent testimonials, degrees, outcomes or dates. The reading hub and first-session information page reuse existing practice descriptions; the booking and payment implementation is unchanged.

### Free setup by the site owner

1. [Google Search Console](https://search.google.com/search-console/): add the Domain property `juliaturbasova.ru` (DNS TXT verification) or URL-prefix property `https://juliaturbasova.ru/` using the provider's supported verification method. Use the owner's access to DNS/hosting, never copy credentials into Git. Open Sitemaps and submit `https://juliaturbasova.ru/sitemap.xml`.
2. [Yandex Webmaster](https://webmaster.yandex.ru/): add and verify the canonical HTTPS domain with one of the supported methods. Submit the same sitemap under indexing. Check site diagnostics and inspect the home, guide hub and first-session URLs in both languages.
3. Check canonical URLs and reciprocal language alternates. The guides and first-session pages have indexable HTML and no JavaScript requirement. Support cards remain noindex; shared legal documents keep their canonical URLs. Do not set a fake city address for an online-only practice.
4. Revisit indexing and aggregate query reports weekly, not hourly; submit new pages after substantive updates. No guarantee of rankings or indexing. Verify public search snippets and mobile display.

Official instructions: [Google sitemap](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap), [Google languages](https://developers.google.com/search/docs/specialty/international/localized-versions), [Google helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content), [Yandex sitemap](https://yandex.ru/support/webmaster/ru/indexing-options/sitemap), [Yandex search presentation](https://yandex.ru/support/webmaster/ru/recommendations/search-results-presentation.html).

### Reporting (no new trackers)

Search Console and Webmaster can show aggregate impressions, clicks and CTR without installing a browser analytics script. Existing Yandex Metrica loads only after consent; session replay, click maps and automatic outbound link tracking are disabled in the site's config. The site's reviewed constant goals are `book_click`, `slot_selected`, `format_selected`, `bot_click`, `card_open`, `card_booking_click`. Do not add event parameters, search terms, appointment details, user identifiers, health/consultation topics or full messenger links. Do not turn on Webvisor or third-party pixels. Existing Metrica is not anonymous by definition; use only aggregate reports and respect consent and the published privacy policy. This change adds no new collection mechanism.

Use weekly aggregate counts (not unique people) for impressions, clicks, book clicks and bot handoffs. Handoff is **not** confirmed booking or paid conversion. If Julia wants a confirmed-bookings metric, use a manually provided total for the period; no integration or access to consultation records is needed. Do not correlate web sessions with patient records. A small practice should avoid publishing low-count breakdowns or identifiable times. No tracking in the reading or first-session pages.

### Content workflow

The existing reading pages can be shared in channel posts and short videos, each with a unique useful question and a clear link to the matching page. Publish new article drafts only with Julia's professional review. Homepage information, appointment instructions, pricing and FAQ are the source of truth. When factual information on the homepage changes, also review first-session and practical information pages in scripts/reading.json. Editorial pages are identified as site-produced AI-assisted information; they are not Julia’s own articles or individual psychological recommendations. Run `node scripts/pages.mjs`, CI, and test the packaged website before merging; the hosting server can pull main independently of CI.

## Русский

Сайт частной практики должен отвечать на вопросы посетителей, а не лишь привлекать трафик. Новые материалы, психологические рекомендации и авторство согласовываются с Юлией. Не выдумывать отзывы, квалификацию, результаты и даты. Страницы материалов и первой встречи используют уже опубликованное описание работы и записи. Оплата и логика бронирования не изменились.

### Бесплатная настройка владельцем

1. В [Google Search Console](https://search.google.com/search-console/) добавить домен `juliaturbasova.ru` (подтверждение TXT в DNS) или ресурс `https://juliaturbasova.ru/` с доступным способом подтверждения. После подтверждения отправить `https://juliaturbasova.ru/sitemap.xml` в разделе Sitemap. Не хранить ключи и пароли в Git.
2. В [Яндекс Вебмастере](https://webmaster.yandex.ru/) добавить канонический HTTPS-сайт и подтвердить права. Отправить тот же Sitemap в разделе индексирования. Проверить диагностику и статус главной, материалов и первой встречи на русском и английском.
3. Проверить канонические адреса и пары языков. Материалы доступны в статическом HTML, без JavaScript. Открытки остаются noindex, юридические документы — на канонических адресах. Не указывать вымышленные адреса офисов или регион онлайн-практики.
4. Раз в неделю проверять индексирование, запросы и сниппеты; переобход — после содержательных изменений. Индексация и позиции не гарантированы.

Официальные инструкции: [Sitemap Google](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap), [языковые версии Google](https://developers.google.com/search/docs/specialty/international/localized-versions), [полезный контент Google](https://developers.google.com/search/docs/fundamentals/creating-helpful-content), [Sitemap Яндекс](https://yandex.ru/support/webmaster/ru/indexing-options/sitemap), [сниппеты Яндекса](https://yandex.ru/support/webmaster/ru/recommendations/search-results-presentation.html).

### Отчётность без нового сбора данных

Search Console и Вебмастер дают сводные показы, клики и CTR без установки дополнительного счётчика на сайт. Существующая Метрика загружается только после согласия. Вебвизор, карта кликов и автоматическое отслеживание исходящих ссылок отключены в коде. Допускаются только фиксированные цели `book_click`, `slot_selected`, `format_selected`, `bot_click`, `card_open`, `card_booking_click`, без параметров. Не добавлять текст запроса, диагнозы, темы встреч, дату/время записи, пользовательские ID или полные ссылки мессенджеров; не подключать пиксели и не включать Вебвизор. Метрика не является анонимной по определению; использовать только сводные отчёты, соблюдая согласие и политику. Новый механизм сбора данных не добавлен.

Еженедельно сверять число показов, кликов, нажатий «Записаться» и переходов в бот, а не число уникальных людей. Переход в бот — не подтверждённая или оплаченная запись. Если нужна фактическая конверсия, Юлия может вручную сообщить только общее количество записей за период; не связывать персональные записи с веб-сессиями и не публиковать малые группы, по которым можно узнать клиента. На новых статических страницах нет счётчиков.

### Публикации

Уже существующие статьи можно использовать в Telegram и коротких роликах: один конкретный вопрос, содержательный ответ и ссылка на соответствующий материал. Новые авторские тексты и психологические рекомендации — только после проверки Юлией. Сайт, цены и FAQ — источник актуальных условий. При корректировке фактической информации главной страницы проверять страницу первой встречи и практические материалы в scripts/reading.json. Редакционные страницы отмечены как информационные материалы, подготовленные с помощью ИИ, а не авторские тексты Юлии и не индивидуальные психологические рекомендации. После изменений запускать `node scripts/pages.mjs` и тесты пакета до слияния: сервер может забрать main независимо от CI.
