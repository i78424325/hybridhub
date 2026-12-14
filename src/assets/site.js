(function () {
  var d = document, root = d.documentElement;

  /* ---- мобильное меню ---- */
  var menu = d.getElementById('menu');
  var opener = d.querySelector('[data-menu-open]');
  function setMenu(open) {
    if (!menu || !opener) return;
    menu.hidden = !open;
    root.classList.toggle('no-scroll', open);
    opener.setAttribute('aria-expanded', String(open));
    var target = open ? menu.querySelector('[data-menu-close]') : opener;
    if (target) target.focus();
  }
  if (menu && opener) {
    opener.addEventListener('click', function () { setMenu(true); });
    menu.addEventListener('click', function (e) {
      if (e.target.closest('[data-menu-close]') || e.target.closest('a')) setMenu(false);
    });
    d.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !menu.hidden) setMenu(false);
    });
  }

  /* ---- схема батареи: один слабый модуль из 28 ---- */
  d.querySelectorAll('[data-pack]').forEach(function (p) {
    var btn = p.querySelector('[data-fix]');
    var status = p.querySelector('[data-status]');
    var spread = p.querySelector('[data-spread]');
    var code = p.querySelector('[data-code]');
    var weak = p.querySelector('[data-weak]');
    var bad = p.querySelector('.bad');
    function set(fixed) {
      p.classList.toggle('is-fixed', fixed);
      if (status) status.textContent = fixed ? p.getAttribute('data-ok') : p.getAttribute('data-bad');
      if (spread) spread.textContent = fixed ? '0,1 В' : '1,4 В';
      if (code) code.textContent = fixed ? 'нет' : 'P0A80';
      if (weak) weak.textContent = fixed ? '0 из 28' : '1 из 28';
      if (bad) bad.setAttribute('data-v', fixed ? '7,8 В' : '6,4 В');
      if (btn) {
        btn.textContent = fixed ? 'Показать поломку снова' : 'Заменить слабый модуль';
        btn.setAttribute('aria-pressed', String(fixed));
      }
    }
    if (btn) btn.addEventListener('click', function () { set(!p.classList.contains('is-fixed')); });
    if (bad) bad.addEventListener('click', function () { set(!p.classList.contains('is-fixed')); });
  });

  /* ---- счётчики: в разметке стоят итоговые числа, анимация только поверх ---- */
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fmt(n) { var s = String(n); return n >= 10000 ? s.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0') : s; }
  function run(el) {
    var to = +el.getAttribute('data-count'), t0 = null, dur = 1100;
    function frame(ts) {
      if (t0 === null) t0 = ts;
      var k = Math.min(1, (ts - t0) / dur);
      k = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(Math.round(to * k));
      if (k < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }
  var nums = d.querySelectorAll('[data-count]');
  if (nums.length && !reduce && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        io.unobserve(e.target);
        run(e.target);
      });
    }, { threshold: 0.6 });
    nums.forEach(function (n) { io.observe(n); });
  }

  /* ---- блоки мягко появляются при прокрутке; без скрипта и при reduced motion они просто видны ---- */
  var rv = d.querySelectorAll('.sec__head, .prose, .grid > *, .checks, .steps, .cmp, .tbl, .rows, .callout, .faq, .door, .kid, .pick, .band, .nums__grid, .avito, .form, .pack');
  if (rv.length && !reduce && 'IntersectionObserver' in window) {
    var io2 = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        io2.unobserve(e.target);
        e.target.classList.add('in');
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
    rv.forEach(function (el) {
      if (el.closest('.hero')) return;
      if (el.parentElement && el.parentElement.classList.contains('grid')) {
        el.style.setProperty('--d', (Array.prototype.indexOf.call(el.parentElement.children, el) % 3) * 90 + 'ms');
      }
      el.classList.add('rv');
      io2.observe(el);
    });
  }

  /* ---- Яндекс Метрика: номер счётчика стоит в <html data-ym>. Пока его нет, цели никуда не уходят.
     Цели (JavaScript-событие): call, whatsapp, form и общая contact на любой из них.
     Параметр place говорит, где нажали: hero, bar, header, lead, prices, footer, form ---- */
  var YM = +root.getAttribute('data-ym') || 0;
  function goal(name, place) {
    if (!YM || typeof window.ym !== 'function') return;
    try { window.ym(YM, 'reachGoal', name, { place: place || 'page' }); } catch (e) {}
  }
  d.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[href]') : null;
    if (!a) return;
    var h = a.getAttribute('href') || '';
    var box = a.closest('[data-place]');
    var where = box ? box.getAttribute('data-place') : 'page';
    if (h.indexOf('tel:') === 0) { goal('call', where); goal('contact', where); }
    else if (h.indexOf('https://wa.me/') === 0) { goal('whatsapp', where); goal('contact', where); }
  });

  /* ---- метки рекламы (utm_source и другие, yclid): источник запоминаем на время визита
     и дописываем в сообщение WhatsApp, чтобы мастер видел, откуда пришёл клиент ---- */
  var utm = {};
  try {
    var qs = new URLSearchParams(location.search), got = false;
    ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term', 'yclid'].forEach(function (k) {
      var v = qs.get(k);
      if (v) { utm[k] = v.slice(0, 120); got = true; }
    });
    if (got) sessionStorage.setItem('hh-utm', JSON.stringify(utm));
    else utm = JSON.parse(sessionStorage.getItem('hh-utm') || '{}') || {};
  } catch (e) { utm = {}; }
  var SRC_NAMES = { yandex: 'Яндекс', ya: 'Яндекс', direct: 'Яндекс', yandex_direct: 'Яндекс', 'yandex.direct': 'Яндекс',
    instagram: 'Instagram', insta: 'Instagram', ig: 'Instagram', vk: 'ВКонтакте', vkontakte: 'ВКонтакте',
    telegram: 'Telegram', tg: 'Telegram', avito: 'Авито', whatsapp: 'WhatsApp', '2gis': '2ГИС', google: 'Google',
    youtube: 'YouTube', dzen: 'Дзен' };
  var src = String(utm.utm_source || (utm.yclid ? 'yandex' : '')).toLowerCase().trim();
  src = src ? (SRC_NAMES[src] || src.replace(/[^0-9a-zа-яё ._-]/g, '').slice(0, 30)) : '';
  if (src) {
    d.querySelectorAll('a[href^="https://wa.me/"]').forEach(function (a) {
      if (a.href.indexOf('?text=') > 0) a.href += encodeURIComponent('\nИсточник: ' + src);
    });
  }

  /* ---- режим проверки для мастера: ссылка с ?proverka подсвечивает жёлтым то, что ещё не заполнено,
     на всех страницах до конца визита. Выключается ссылкой с ?proverka=0 ---- */
  try {
    var pv = new URLSearchParams(location.search).get('proverka');
    if (pv !== null) sessionStorage.setItem('hh-review', pv === '0' ? '0' : '1');
    if (sessionStorage.getItem('hh-review') === '1') {
      root.classList.add('review');
      var rb = d.createElement('div');
      rb.className = 'draft';
      rb.innerHTML = '<div class="wrap">Режим проверки: жёлтым отмечено то, что уточнит мастер. ' +
        '<a href="proverka.html">Список вопросов</a> · <a href="?proverka=0">Выключить</a></div>';
      d.body.insertBefore(rb, d.body.firstChild);
    }
  } catch (e) {}

  /* ---- уведомление о cookies: только когда на сайте работает Метрика.
     Появляется, когда человек начал листать (или через 8 секунд),
     чтобы не закрывать первый экран с предложением и кнопками. ---- */
  if (YM) {
    try {
      if (!localStorage.getItem('hh-cookies')) {
        var ckDone = false, ckTimer;
        var ckScroll = function () { if (window.scrollY > window.innerHeight * 0.4) showCookie(); };
        var showCookie = function () {
          if (ckDone) return;
          ckDone = true;
          clearTimeout(ckTimer);
          window.removeEventListener('scroll', ckScroll);
          var ck = d.createElement('div');
          ck.className = 'cookie';
          ck.setAttribute('role', 'region');
          ck.setAttribute('aria-label', 'Cookies');
          ck.innerHTML = '<p>Сайт использует cookies и Яндекс Метрику. <a href="politika.html">Подробнее</a></p>' +
            '<button type="button">Понятно</button>';
          ck.querySelector('button').addEventListener('click', function () {
            try { localStorage.setItem('hh-cookies', '1'); } catch (e) {}
            ck.remove();
          });
          d.body.appendChild(ck);
        };
        window.addEventListener('scroll', ckScroll, { passive: true });
        ckTimer = setTimeout(showCookie, 8000);
      }
    } catch (e) {}
  }

  /* ---- заявка без сервера: собираем текст и открываем WhatsApp ---- */
  var f = d.getElementById('lead');
  if (f) {
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var v = function (id) { var el = d.getElementById(id); return el ? el.value.trim() : ''; };
      var lines = ['Здравствуйте! Заявка с сайта.'];
      if (v('f-name')) lines.push('Имя: ' + v('f-name'));
      if (v('f-car')) lines.push('Автомобиль: ' + v('f-car'));
      if (v('f-topic')) lines.push('Вопрос: ' + v('f-topic'));
      if (v('f-msg')) lines.push('Подробности: ' + v('f-msg'));
      if (src) lines.push('Источник: ' + src);
      goal('form', 'lead');
      var a = d.createElement('a');
      a.setAttribute('data-place', 'form');
      a.href = 'https://wa.me/' + f.getAttribute('data-wa') + '?text=' + encodeURIComponent(lines.join('\n'));
      a.target = '_blank';
      a.rel = 'noopener';
      d.body.appendChild(a);
      a.click();
      a.remove();
      var s = d.getElementById('f-status');
      if (s) s.textContent = 'Открываем WhatsApp с готовым сообщением. Если он не открылся, позвоните по номеру слева.';
    });
  }
})();
