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
      var a = d.createElement('a');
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
