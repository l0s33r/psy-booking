'use strict';

const byId = id => document.getElementById(id);
const dates = byId('dates');
const times = byId('times');
const statusLine = byId('status');
const refresh = byId('refresh');
const zoneLabel = () => schedule.tz === 'Europe/Moscow' ? 'Moscow time (UTC+3)' : schedule.tz;
const selectedFormat = () => document.querySelector('[name=format]:checked');
const descriptions = {
  diag: byId('description').textContent,
  regular: 'A follow-up session to explore a current difficulty and build on our earlier work.',
  extended: 'More time to explore a complex issue or work through several connected questions.'
};
const dayLabel = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short'
});
let schedule;
let telegram;
let selectedDay;
let loadedAt = 0;
let expiry;

async function request(name) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch('/api/' + name + '.php', {
      cache: 'no-store', signal: controller.signal
    });
    if (!response.ok) throw new Error('Service unavailable');
    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

function validate(data) {
  const record = value => value && typeof value === 'object' && !Array.isArray(value);
  if (!record(data.days) || !record(data.extended) || !data.tz ||
      !Number.isFinite(Date.parse(data.serverTime))) throw new Error('Invalid schedule');
  for (const [day, slots] of Object.entries(data.days)) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Array.isArray(slots) ||
        !slots.every(slot => /^([01]\d|2[0-3]):[0-5]\d$/.test(slot.t) && typeof slot.free === 'boolean') ||
        (day in data.extended && !Array.isArray(data.extended[day]))) {
      throw new Error('Invalid slots');
    }
  }
  return data;
}

function clearReview() {
  byId('review').hidden = true;
  byId('telegram').removeAttribute('href');
}

function choice(group, text, value, handler) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = text;
  button.value = value;
  button.setAttribute('aria-pressed', 'false');
  button.onclick = () => {
    for (const item of group.children) item.setAttribute('aria-pressed', String(item === button));
    handler(value);
  };
  group.append(button);
  return button;
}

function review(time) {
  if (!schedule || Date.now() - loadedAt >= 120000) return load();
  const format = selectedFormat();
  const title = format.parentElement.querySelector('strong').textContent;
  const price = format.parentElement.querySelector('b').textContent;
  const url = new URL(telegram);
  url.searchParams.set('start', 'book_' + selectedDay.replaceAll('-', '') + '_' +
    time.replace(':', '') + '_' + format.value);
  byId('telegram').href = url.href;
  const summary = title + ' · ' + dayLabel.format(new Date(selectedDay)) + ' at ' + time + ' · ' + price;
  byId('selection').textContent = summary;
  byId('review').hidden = false;
  statusLine.textContent = 'Selected ' + time + ' · ' + zoneLabel();
}

function render() {
  clearReview();
  times.replaceChildren();
  dates.replaceChildren();
  if (!schedule) return;
  const extended = selectedFormat().value === 'extended';
  const zone = zoneLabel();
  const available = Object.entries(schedule.days).map(([day, slots]) => [
    day, slots.filter(slot => slot.free && (!extended || schedule.extended[day]?.includes(slot.t)))
  ]).filter(([, slots]) => slots.length);
  if (!available.length) {
    statusLine.textContent = extended
      ? 'No 80-minute sessions available. Try a shorter session or check back later.'
      : 'No times available right now. Check back later or message Julia below.';
    return;
  }
  for (const [day, slots] of available) {
    const parts = dayLabel.formatToParts(new Date(day));
    const part = type => parts.find(piece => piece.type === type).value;
    const weekday = part('weekday');
    const date = part('day') + ' ' + part('month');
    const button = choice(dates, weekday, day, () => {
      selectedDay = day;
      clearReview();
      statusLine.textContent = 'Available times · ' + zone;
      times.replaceChildren();
      for (const slot of slots) choice(times, slot.t, slot.t, review);
    });
    const label = document.createElement('b');
    label.textContent = date;
    button.append(label);
    button.setAttribute('aria-label', weekday + ' ' + date);
  }
  const previous = Array.from(dates.children).find(item => item.value === selectedDay);
  (previous || dates.firstChild).click();
}

async function load() {
  if (refresh.disabled) return;
  clearTimeout(expiry);
  refresh.disabled = true;
  schedule = null;
  byId('channels').replaceChildren();
  render();
  statusLine.textContent = 'Checking availability…';
  try {
    const [data, links] = await Promise.all([request('availability'), request('links')]);
    telegram = new URL(links.telegram);
    if (telegram.protocol !== 'https:' || telegram.hostname !== 't.me' ||
        !/^\/[a-z0-9_]+\/?$/i.test(telegram.pathname)) throw new Error('Invalid bot link');
    for (const channel of ['vk', 'max']) {
      if (!links[channel] || !links[channel].startsWith('https://')) continue;
      const link = document.createElement('a');
      link.href = links[channel];
      link.textContent = 'Book separately in ' + channel.toUpperCase();
      byId('channels').append(' · ', link);
    }
    schedule = validate(data);
    loadedAt = Date.now();
    render();
    expiry = setTimeout(() => {
      schedule = null;
      render();
      statusLine.textContent = 'Refresh to see current availability.';
    }, 120000);
  } catch {
    schedule = null;
    render();
    statusLine.textContent = 'Couldn’t load available times. Try Refresh or contact Julia below.';
  } finally {
    refresh.disabled = false;
  }
}

byId('formats').onchange = () => {
  byId('description').textContent = descriptions[selectedFormat().value];
  render();
};
refresh.onclick = load;
window.addEventListener('online', load);
window.addEventListener('pageshow', event => { if (event.persisted) load(); });
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && Date.now() - loadedAt > 60000) load();
});
load();
