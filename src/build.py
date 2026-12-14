#!/usr/bin/env python3
"""Сборка статического сайта HybridHub.

    python3 src/build.py

Берёт тексты из content/<slug>.json, настройки из src/site.json, файлы из src/assets/
и собирает две папки:

    docs/      боевой сайт. Шрифты лежат рядом, папку можно заливать на хостинг как есть.
               Название папки выбрано под GitHub Pages: он умеет публиковать только корень или docs/.
    preview/   та же вёрстка для просмотра в Claude: шрифты с Google Fonts и служебный мета-тег.

Телефон, адрес, домен и ссылка на Авито меняются в src/site.json.
Всё, что в текстах стоит в {{двойных скобках}}, на сайте подсвечено жёлтым: это нужно уточнить.
Нужен только Python 3, сторонних библиотек нет.
"""
import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import sys
from urllib.parse import quote

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC, CONTENT = ROOT / "src", ROOT / "content"
cfg = json.loads((SRC / "site.json").read_text(encoding="utf-8"))
ICON = json.loads((SRC / "icons.json").read_text(encoding="utf-8"))
_meta = SRC / "assets" / "img" / "meta.json"
IMGMETA = json.loads(_meta.read_text(encoding="utf-8")) if _meta.exists() else {}
DOMAIN = cfg["domain"].rstrip("/")
# Путь сайта внутри домена: "/" для своего домена, "/hybridhub/" для адреса вида имя.github.io/hybridhub
BASE_PATH = (re.sub(r"^https?://[^/]+", "", DOMAIN) or "") + "/"
YEAR = datetime.date.today().year
PREVIEW = False  # переключается в main() на время сборки папки preview/
# Черновик: незаполненное подсвечено жёлтым, сверху плашка для мастера. Без черновика сайт чистый,
# его можно показывать по рекламе: незаполненные цены выводятся как «по звонку».
DRAFT = bool(cfg.get("draft"))
NOINDEX = bool(cfg.get("noindex", DRAFT))  # закрыть сайт от поисковиков
# Номер счётчика Яндекс Метрики. Пока пусто, счётчика нет. Как только номер вписан в src/site.json,
# на всех страницах появляются код счётчика, цели и уведомление о cookies, а в подвале политика.
YM = re.sub(r"\D", "", str(cfg.get("metrika_id") or ""))
LEAKS = set()  # пометки {{...}}, которые в чистом режиме попали бы на страницу


def asset(name):
    """Адрес стилей или скрипта с меткой версии. Метка меняется вместе с файлом, поэтому после обновления
    сайта телефон не подставит старые стили из кэша к новой странице."""
    if PREVIEW:
        return "assets/" + name
    return "assets/%s?v=%s" % (name, hashlib.md5((SRC / "assets" / name).read_bytes()).hexdigest()[:8])


# ---------------------------------------------------------------- текст
PH = re.compile(r"\{\{(.+?)\}\}")
NB = " "
_SHORT = re.compile(r"(?<![\w-])([ВвКкСсИиАаОоУу]|[Вв]о|[Нн]а|[Сс]о|[Кк]о|[Оо]б|[Пп]о|[Зз]а|[Ии]з|[Оо]т|[Дд]о|[Нн]е|[Нн]и|[Нн]о|[Дд]ля|[Пп]ри|[Бб]ез|[Ии]ли)\s+(?=\S)")
_UNIT = re.compile(r"(\d\+?)\s+(?=(?:\d{3}(?!\d)|год|лет|мес|час|мин|дн|В(?!\w)|мА|тыс|млн|руб|₽|модул|шт|км|%))")
_PHONE = re.compile(r"\+7[  ]\d{3}[  ]\d{3}-\d{2}-\d{2}")
_HYPH = re.compile(r"(?<![\w-])(\w+-\w+)(?![\w-])")
_NUMHYPH = re.compile(r"(?<![\w-])\d+-[а-яё]+")
_RANGE = re.compile(r"(?<![\w.,-])\d+(?:[  ]\d{3})*(?:,\d+)?[–-]\d+(?:[  ]\d{3})*(?:,\d+)?(?![\w-])")  # 100–150, 273,6–288


def typo(s):
    """Неразрывные пробелы после коротких предлогов и между числом и единицей."""
    s = _SHORT.sub(lambda m: m.group(1) + NB, s)
    return _UNIT.sub(lambda m: m.group(1) + NB, s)


def ph_html(q):
    """То, что нужно уточнить у мастера. В черновике жёлтая пометка. В чистом режиме строки с пометками
    сборщик не выводит (см. keep), а если пометка всё же попала на страницу, предупреждает при сборке."""
    if DRAFT:
        return '<mark class="ph" title="Уточнить у мастера">%s</mark>' % q
    LEAKS.add(html.unescape(q))
    return '<span class="na" data-q="%s">%s</span>' % (q, q)


def keep(s):
    """В чистом режиме строку с пометкой {{...}} не показываем: посетитель не должен видеть пустые места."""
    return DRAFT or not PH.search(str(s or ""))


def t(s):
    """Текст для вывода: экранирование, типографика, подсветка того, что нужно уточнить."""
    s = typo(html.escape(str(s or ""), quote=False))
    s = _PHONE.sub(lambda m: '<span class="nw">%s</span>' % m.group(0), s)
    s = _NUMHYPH.sub(lambda m: '<span class="nw">%s</span>' % m.group(0), s)
    s = _RANGE.sub(lambda m: '<span class="nw">%s</span>' % m.group(0), s)
    return PH.sub(lambda m: ph_html(m.group(1)), s)


def typo_head(s):
    """Как typo(), но предлог не приклеивается к длинному слову: «на восстановленную» одной строкой
    в узкую колонку не помещается, а заголовку перенос после предлога не вредит."""
    def glue(m):
        # однобуквенный предлог или союз в конце строки режет глаз, его приклеиваем всегда;
        # двух- и трёхбуквенные только к коротким словам
        nxt = re.match(r"[\w-]+", s[m.end():])
        limit = {1: 99, 2: 10}.get(len(m.group(1)), 8)
        return m.group(1) + (NB if not nxt or len(nxt.group(0)) <= limit else " ")
    return _UNIT.sub(lambda m: m.group(1) + NB, _SHORT.sub(glue, s))


def head(s):
    """Заголовок: [текст в квадратных скобках] красится оранжевым, короткие слова через дефис не рвутся."""
    s = typo_head(html.escape(str(s or ""), quote=False))
    s = _HYPH.sub(lambda m: '<span class="nw">%s</span>' % m.group(1) if len(m.group(1)) <= 16 else m.group(1), s)
    s = _RANGE.sub(lambda m: m.group(0) if m.group(0).count("-") else '<span class="nw">%s</span>' % m.group(0), s)
    s = re.sub(r"\[(.+?)\]", r"<em>\1</em>", s)
    return PH.sub(lambda m: ph_html(m.group(1)), s)


def plain(s):
    return re.sub(r"[\[\]]", "", PH.sub(lambda m: m.group(1), str(s or "")))


# ---------------------------------------------------------------- заголовки по ширине колонки
# Заголовки набраны сверхузким шрифтом в верхнем регистре. Длинное русское слово («ВОССТАНОВЛЕННУЮ»)
# в узкой колонке шире самой колонки, и буквы обрезаются. Поэтому сборщик считает ширину самого длинного
# неразрывного куска заголовка в em и отдаёт её стилям в переменной --lw, а стили берут
# font-size = min(обычный размер, ширина колонки / --lw). Так слово всегда помещается целиком.
# Ширины символов Sofia Sans Extra Condensed 900 в тысячных долях em.
DISPLAY_W = {
    "A": 463, "B": 440, "C": 468, "D": 469, "E": 395, "F": 389, "G": 473, "H": 480, "I": 216,
    "J": 216, "K": 462, "L": 361, "M": 582, "N": 481, "O": 472, "P": 421, "Q": 472, "R": 452,
    "S": 408, "T": 404, "U": 472, "V": 464, "W": 645, "X": 446, "Y": 446, "Z": 404, "А": 463,
    "Б": 437, "В": 440, "Г": 341, "Д": 508, "Е": 395, "Ё": 395, "Ж": 682, "З": 432, "И": 478,
    "Й": 478, "К": 462, "Л": 457, "М": 582, "Н": 480, "О": 472, "П": 477, "Р": 421, "С": 468,
    "Т": 404, "У": 457, "Ф": 605, "Х": 446, "Ц": 512, "Ч": 462, "Ш": 647, "Щ": 679, "Ъ": 494,
    "Ы": 643, "Ь": 427, "Э": 454, "Ю": 672, "Я": 445, "0": 439, "1": 383, "2": 398, "3": 411,
    "4": 455, "5": 417, "6": 438, "7": 409, "8": 442, "9": 437, " ": 126, "-": 343, "–": 518,
    "—": 613, "+": 420, ".": 247, ",": 269, ":": 237, ";": 257, "!": 242, "?": 381, "(": 218,
    ")": 218, "/": 331, "%": 677, "№": 714, "«": 444, "»": 444, "\"": 372, "'": 187, "&": 473,
    "·": 257,
}
_TAG = re.compile(r"<[^>]+>")
_NWSPAN = re.compile(r'<span class="nw">(.*?)</span>', re.S)
_SOFT = re.compile(r"(?<=[-–—])(?=[^\W\d_])")  # после дефиса перед буквой браузер может перенести строку


def lw(*fragments, track=0.005, whole=False):
    """Ширина самого длинного неразрывного куска в em, с запасом 2 %. Принимает готовые куски HTML.
    whole=True меряет каждый кусок целиком, одной строкой, без переносов."""
    best = 0.0
    for fr in fragments:
        fr = _NWSPAN.sub(lambda m: m.group(1).replace(" ", NB).replace("-", "\u2011"), str(fr or ""))
        text = html.unescape(_TAG.sub("", fr)).upper()
        if whole:
            parts = [re.sub(r"\s+", " ", text.replace(NB, " ")).strip()]
        else:
            parts = [part for chunk in re.split(r"[ \n\t]+", text) for part in _SOFT.split(chunk)]
        for part in parts:
            w = sum(DISPLAY_W.get("-" if ch == "\u2011" else " " if ch == NB else ch, 560) for ch in part) / 1000 + track * len(part)
            best = max(best, w)
    return round(best * 1.02 + 0.005, 2) if best else 0


def lw_style(*fragments, name="--lw", track=0.005, whole=False):
    """Атрибут style с переменной --lw для заголовка или группы заголовков."""
    v = lw(*fragments, track=track, whole=whole)
    return ' style="%s:%s"' % (name, ("%.2f" % v).rstrip("0").rstrip(".")) if v else ""


def attr(s):
    return html.escape(plain(s), quote=True)


def is_ph(s):
    return bool(PH.search(str(s or ""))) or not str(s or "").strip()


def price(s):
    """Цена. Пока её нет, в черновике стоит жёлтая метка «уточнить», в чистом режиме «по звонку»:
    так честно, и посетитель видит, что делать. В режиме проверки (адрес с ?proverka) это место жёлтое."""
    m = PH.fullmatch(str(s or "").strip())
    if m:
        q = html.escape(m.group(1), quote=True)
        if DRAFT:
            return '<mark class="ph ph--chip" title="%s">уточнить</mark>' % q
        return '<span class="na" data-q="%s">по звонку</span>' % q
    return t(s)


def price_row(name, note, value):
    """Строка прайса. Если цена длинная («15 000–25 000 ₽», «по договорённости»), на телефоне она встаёт
    отдельной строкой под названием: в узкой правой колонке её пришлось бы рвать посреди слова."""
    pr = price(value)
    text = html.unescape(_TAG.sub("", _NWSPAN.sub(lambda m: m.group(1).replace(" ", NB), pr)))
    long_ = max((len(c) for c in text.split(" ")), default=0) > 11 or len(text) > 26
    return '<li%s><b>%s</b><span>%s</span><div class="p">%s</div></li>' % (' class="is-long"' if long_ else "", t(name), t(note), pr)


def href(slug):
    return "index.html" if slug == "index" else "%s.html" % slug


def page_url(slug):
    return DOMAIN + "/" + ("" if slug == "index" else href(slug))


_TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               "a b v g d e e zh z i y k l m n o p r s t u f h c ch sh sch _ y _ e yu ya".split()))


def anchor(name, used):
    """Якорь раздела из его названия: «Цены» даёт ceny, «Гарантия» garantiya. Нужен для быстрых ссылок
    в объявлениях Директа: адрес vvb-prius.html#ceny не меняется, если разделы поменять местами."""
    s = "".join(_TR.get(ch, ch) for ch in str(name).lower()).replace("_", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "razdel"
    base, k = s, 2
    while s in used:
        s, k = "%s-%d" % (base, k), k + 1
    used.add(s)
    return s


RESERVED_IDS = {"main", "faq", "zayavka", "menu", "lead", "f-name", "f-car", "f-topic", "f-msg", "f-status"}


# ---------------------------------------------------------------- структура сайта
HUBS = [("gibridy", "Гибриды"), ("akkumulyatory", "Аккумуляторы"), ("vskrytie-i-klyuchi", "Вскрытие и ключи"),
        ("vyezdnaya-pomoshch", "Выезд")]
FLAT = [("taksoparkam", "Таксопаркам"), ("ceny", "Цены"), ("uslugi", "Все услуги"), ("o-mastere", "О мастере"),
        ("kontakty", "Контакты")]
TOP_FLAT = ("taksoparkam", "ceny")  # что из FLAT показываем в верхнем меню на компьютере

PAGES, DIRS, NAMES, PARENT, KID = {}, [], {"index": "Главная"}, {}, {}

# картинка страницы: ключ файла в src/assets/img/<ключ>.webp
IMG = {"index": "hero", "gibridy": "hybrid", "vvb-prius": "modules", "vvb-toyota-lexus": "hybridcar",
       "perevod-na-litiy": "lithium", "akkumulyatory": "agm", "vosstanovlenie-agm": "agmbench",
       "akb-premium-avto": "parking", "registraciya-akb": "diag", "utechka-toka": "leak",
       "vskrytie-i-klyuchi": "keyhand", "vskrytie-avto": "docs", "klyuchi": "keys", "vyezdnaya-pomoshch": "mobile",
       "taksoparkam": "fleet", "o-mastere": "shelves"}
ALT = {"hero": "Высоковольтная батарея гибрида на верстаке, мастер замеряет модули",
       "hybrid": "Модули высоковольтной батареи с медными шинами и оранжевым силовым разъёмом",
       "modules": "Модули гибридной батареи на верстаке рядом с тестером",
       "hybridcar": "Высоковольтная батарея в багажнике гибрида, мастер снимает крышку",
       "lithium": "Литий-ионная сборка с платой управления на верстаке",
       "agm": "Аккумулятор в багажнике автомобиля, подключён тестер",
       "agmbench": "AGM-аккумулятор на верстаке, подключён к зарядному стенду",
       "parking": "Спортивный автомобиль на подземной парковке после долгой стоянки",
       "diag": "Диагностический планшет в салоне автомобиля",
       "leak": "Замер тока покоя токовыми клещами у аккумулятора",
       "keyhand": "Ключ в руке у двери автомобиля",
       "docs": "Владелец показывает мастеру документы на автомобиль",
       "keys": "Автомобильные ключи и программатор на верстаке",
       "mobile": "Мастер подключает пусковое устройство к аккумулятору во дворе",
       "fleet": "Ряд тёмных седанов на стоянке автопарка",
       "shelves": "Стеллажи с модулями гибридных батарей"}
# точка внимания на фото: (телефон, компьютер, отразить по горизонтали)
FOCUS = {"hero": ("68% 50%", "50% 45%", False), "hybrid": ("30% 55%", "50% 55%", True), "fleet": ("30% 60%", "50% 60%", True),
         "modules": ("60% 40%", "50% 35%", False), "keyhand": ("62% 50%", "50% 50%", False),
         "mobile": ("60% 55%", "50% 55%", False), "docs": ("50% 50%", "50% 45%", False),
         "shelves": ("55% 50%", "50% 50%", False), "parking": ("50% 60%", "50% 60%", False)}
# тема для готового сообщения в WhatsApp и пункт в форме заявки
TOPIC = {"gibridy": ("гибридная батарея", "Гибридная батарея (ВВБ)"),
         "vvb-prius": ("ремонт батареи Prius", "Гибридная батарея (ВВБ)"),
         "vvb-toyota-lexus": ("ремонт гибридной батареи Toyota или Lexus", "Гибридная батарея (ВВБ)"),
         "perevod-na-litiy": ("перевод гибрида на литий", "Перевод на литий"),
         "akkumulyatory": ("аккумулятор", "AGM-аккумулятор"),
         "vosstanovlenie-agm": ("восстановление AGM-аккумулятора", "AGM-аккумулятор"),
         "akb-premium-avto": ("аккумулятор машины, которая долго стояла", "Аккумулятор садится на стоянке"),
         "registraciya-akb": ("регистрация аккумулятора", "AGM-аккумулятор"),
         "utechka-toka": ("поиск утечки тока", "Аккумулятор садится на стоянке"),
         "vskrytie-i-klyuchi": ("вскрытие или ключ", "Машина не открывается, сел АКБ"),
         "vskrytie-avto": ("открыть машину с севшим аккумулятором", "Машина не открывается, сел АКБ"),
         "klyuchi": ("автомобильный ключ", "Ключи"),
         "vyezdnaya-pomoshch": ("выезд мастера", "Выезд мастера"),
         "taksoparkam": ("обслуживание автопарка", "Обслуживание автопарка")}
TOPICS = ["Гибридная батарея (ВВБ)", "Перевод на литий", "AGM-аккумулятор", "Машина не открывается, сел АКБ",
          "Аккумулятор садится на стоянке", "Ключи", "Выезд мастера", "Обслуживание автопарка", "Другое"]

SERVICE_TYPE = {"gibridy": "Ремонт гибридных батарей Toyota и Lexus",
                "vvb-prius": "Ремонт высоковольтной батареи Toyota Prius",
                "vvb-toyota-lexus": "Ремонт высоковольтной батареи гибридов Toyota и Lexus",
                "perevod-na-litiy": "Перевод гибрида на литий-ионную батарею",
                "akkumulyatory": "Восстановление и обслуживание аккумуляторов премиальных автомобилей",
                "vosstanovlenie-agm": "Восстановление AGM-аккумулятора",
                "akb-premium-avto": "Обслуживание аккумулятора автомобиля на длительной стоянке",
                "registraciya-akb": "Регистрация аккумулятора в блоке управления",
                "utechka-toka": "Поиск утечки тока в автомобиле",
                "vskrytie-i-klyuchi": "Вскрытие автомобиля и изготовление ключей",
                "vskrytie-avto": "Вскрытие автомобиля при севшем аккумуляторе",
                "klyuchi": "Изготовление автомобильных ключей",
                "vyezdnaya-pomoshch": "Выездная помощь при разряженном аккумуляторе",
                "taksoparkam": "Обслуживание аккумуляторов и гибридных батарей таксопарка"}

HUB_H2 = {"gibridy": "Три услуги для гибридов", "akkumulyatory": "Четыре услуги по аккумуляторам",
          "vskrytie-i-klyuchi": "Открыть машину и сделать ключ"}

TEL = "tel:" + cfg["phone_tel"]


def wa(slug=None):
    msg = "Здравствуйте! Пишу с сайта %s." % cfg["brand"]
    if slug in TOPIC:
        msg += " Вопрос: %s." % TOPIC[slug][0]
    return "https://wa.me/%s?text=%s" % (cfg["whatsapp"], quote(msg))


def img(key, sizes="100vw", eager=False, flip=None, alt=None):
    m = IMGMETA.get(key)
    if not m:
        return ""
    if flip is None:
        flip = FOCUS.get(key, ("", "", False))[2]
    load = ' fetchpriority="high"' if eager else ' loading="lazy"'
    return ('<img src="assets/img/%s.webp" srcset="assets/img/%s-s.webp %dw, assets/img/%s.webp %dw" sizes="%s" '
            'width="%d" height="%d" alt="%s"%s decoding="async"%s>') % (
        key, key, m["sw"], key, m["w"], sizes, m["w"], m["h"], html.escape(ALT.get(key, "") if alt is None else alt, quote=True),
        ' class="flip"' if flip else "", load)


LOGO = ('<span class="logo__mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>'
        '<span class="logo__t">Hybrid<b>Hub</b></span>')


def cta(slug=None, cls="", place=""):
    where = ' data-place="%s"' % place if place else ""
    return (f'<div class="cta-row{cls}"{where}>'
            f'<a class="btn btn--hv" href="{TEL}">{ICON["phone"]}Позвонить мастеру</a>'
            f'<a class="btn btn--wa" href="{wa(slug)}" target="_blank" rel="noopener">{ICON["wa"]}Написать в WhatsApp</a>'
            '</div>')


# ---------------------------------------------------------------- шапка, меню, подвал
def header(cur):
    parent = PARENT.get(cur)

    def here(s, also_parent=False):
        if s == cur:
            return ' aria-current="page"'
        if also_parent and s == parent:
            return ' aria-current="true"'
        return ""

    nav, menu = [], []
    for slug, name, kids in DIRS:
        if kids:
            drop = '<a href="%s"%s>Всё направление</a>' % (href(slug), here(slug)) + "".join(
                '<a href="%s"%s>%s</a>' % (href(s), here(s), t(n)) for s, n in kids)
            nav.append('<li class="has-drop"><a href="%s"%s>%s</a><div class="drop">%s</div></li>' % (
                href(slug), here(slug, True), name, drop))
            sub = '<div class="menu__sub">%s</div>' % "".join(
                '<a href="%s"%s>%s</a>' % (href(s), here(s), t(n)) for s, n in kids)
        else:
            nav.append('<li><a href="%s"%s>%s</a></li>' % (href(slug), here(slug), name))
            sub = ""
        menu.append('<div class="menu__g"><a class="menu__dir" href="%s"%s>%s</a>%s</div>' % (
            href(slug), here(slug, True), name, sub))
    for s, n in FLAT:
        if s in TOP_FLAT:
            nav.append('<li><a href="%s"%s>%s</a></li>' % (href(s), here(s), n))
    flat = "".join('<a href="%s"%s>%s</a>' % (href(s), here(s), n) for s, n in FLAT)
    return f'''<a class="skip" href="#main">К содержанию</a>
<header class="hdr" data-place="header">
<div class="wrap hdr__in">
<a class="logo" href="index.html" aria-label="{attr(cfg["brand"])}, на главную">{LOGO}</a>
<nav class="nav" aria-label="Основное меню"><ul>{"".join(nav)}</ul></nav>
<a class="hdr__tel" href="{TEL}">{t(cfg["phone_display"])}</a>
<a class="btn btn--wa btn--s hdr__wa" href="{wa(cur)}" target="_blank" rel="noopener">{ICON["wa"]}WhatsApp</a>
<button class="burger" type="button" data-menu-open aria-expanded="false" aria-controls="menu"><i></i><span>Меню</span></button>
</div>
</header>
<div class="menu" id="menu" role="dialog" aria-label="Меню" hidden>
<div class="menu__top"><a class="logo" href="index.html">{LOGO}</a><button class="menu__close" type="button" data-menu-close aria-label="Закрыть меню">×</button></div>
<nav class="menu__nav" aria-label="Разделы сайта">{"".join(menu)}<div class="menu__flat">{flat}</div></nav>
</div>'''


def footer(cur):
    cols = []
    for slug, name, kids in DIRS:
        links = "".join('<li><a href="%s">%s</a></li>' % (href(s), t(n)) for s, n in kids)
        if not kids:
            links = '<li><a href="%s">Выездная помощь</a></li>' % href(slug)
        cols.append('<h3><a href="%s">%s</a></h3><ul>%s</ul>' % (href(slug), name, links))
    svc = "".join('<li><a href="%s">%s</a></li>' % (href(s), n) for s, n in FLAT)
    extra = ""
    if not is_ph(cfg.get("address")):
        extra += '<li><span class="k">Мастерская</span><span class="v">%s</span></li>' % t(cfg["address"])
    if not is_ph(cfg.get("hours")):
        extra += '<li><span class="k">Режим работы</span><span class="v">%s</span></li>' % t(cfg["hours"])
    photo = "<span>Фотографии на сайте иллюстративные.</span>" if cfg.get("photo_note", True) else ""
    pol = '<span><a href="politika.html">Политика конфиденциальности</a></span>' if "politika" in PAGES else ""
    return f'''<footer class="ftr" data-place="footer">
<div class="wrap">
<div class="ftr__g">
<div><a class="logo" href="index.html">{LOGO}</a>
<p>{t(cfg["tagline"])}. {t(cfg["city"])} и область.</p>
<a class="ftr__tel" href="{TEL}">{t(cfg["phone_display"])}</a>
<p>Звонок или <a href="{wa(cur)}" target="_blank" rel="noopener">WhatsApp</a></p>
<ul class="contact-list">{extra}</ul></div>
<div>{cols[0]}</div>
<div>{cols[1]}</div>
<div>{cols[2]}<div class="ftr__gap"></div>{cols[3]}</div>
<div><h3>Мастерская</h3><ul>{svc}</ul></div>
</div>
<div class="ftr__b"><span>© {YEAR} {t(cfg["brand"])}. Информация на сайте не является публичной офертой. Точную стоимость называем после диагностики.</span>
<span>Вскрытие автомобилей и изготовление ключей только для владельцев, по документам.</span>
<span>Названия марок автомобилей принадлежат их владельцам и указаны, чтобы было понятно, с какими машинами мы работаем.</span>
{photo}{pol}</div>
</div>
</footer>
<div class="bar" data-place="bar">
<a class="btn btn--hv" href="{TEL}">{ICON["phone"]}Позвонить</a>
<a class="btn btn--wa" href="{wa(cur)}" target="_blank" rel="noopener">{ICON["wa"]}WhatsApp</a>
</div>
<script src="{asset("site.js")}" defer></script>'''


def lead_form(slug):
    topic = TOPIC.get(slug, ("", ""))[1]
    opts = "".join("<option%s>%s</option>" % (" selected" if o == topic else "", o) for o in TOPICS)
    extra = ""
    if not is_ph(cfg.get("address")):
        extra += '<li><span class="k">Мастерская</span><span class="v">%s</span></li>' % t(cfg["address"])
    if not is_ph(cfg.get("hours")):
        extra += '<li><span class="k">Режим работы</span><span class="v">%s</span></li>' % t(cfg["hours"])
    extra = '<ul class="contact-list">%s</ul>' % extra if extra else ""
    return f'''<div class="hazard" aria-hidden="true"></div>
<section class="sec sec--dark lead" id="zayavka" data-place="lead">
<div class="wrap lead-box">
<div>
<span class="eyebrow">Связаться с мастером</span>
<h2>{head("Позвоните или напишите. Назовём цену и срок")}</h2>
<p>{t("Достаточно марки, года и того, что происходит с машиной. Фото ошибки на панели ускоряет ответ.")}</p>
<a class="bigtel" href="{TEL}">{t(cfg["phone_display"])}</a>
{cta(slug)}
{extra}
</div>
<form class="form" id="lead" data-wa="{attr(cfg["whatsapp"])}" novalidate>
<p class="form__t">Или опишите задачу здесь</p>
<label for="f-name">Как к вам обращаться<input id="f-name" class="ym-disable-keys" name="name" autocomplete="name" placeholder="Имя"></label>
<label for="f-car">Автомобиль<input id="f-car" class="ym-disable-keys" name="car" placeholder="Например, BMW X5 2020"></label>
<label for="f-topic">Что нужно<select id="f-topic" name="topic">{opts}</select></label>
<label for="f-msg">Что происходит<textarea id="f-msg" class="ym-disable-keys" name="msg" placeholder="Например: три недели стояла на паркинге и не открывается"></textarea></label>
<button class="btn btn--wa btn--wide" type="submit">{ICON["wa"]}Отправить в WhatsApp</button>
<small id="f-status" role="status">Откроется WhatsApp с готовым сообщением. Больше данные никуда не уходят.</small>
</form>
</div>
</section>'''


# ---------------------------------------------------------------- общие блоки
def crumbs(slug):
    items = ['<li><a href="index.html">Главная</a></li>']
    p = PARENT.get(slug)
    if p:
        items.append('<li><a href="%s">%s</a></li>' % (href(p), NAMES[p]))
    items.append('<li aria-current="page">%s</li>' % t(NAMES.get(slug, "")))
    return '<nav aria-label="Хлебные крошки"><ol class="crumbs">%s</ol></nav>' % "".join(items)


def hero_bg(key, eager=True):
    if key not in IMGMETA:
        return ""
    pos, pos_d, _ = FOCUS.get(key, ("50% 50%", "50% 50%", False))
    return '<div class="hero__bg" style="--pos:%s;--pos-d:%s">%s</div>' % (pos, pos_d, img(key, eager=eager, alt=""))


def tiles(items, kv=("v", "k")):
    # в чистом режиме плитку без значения (цена ещё не известна) не показываем; плиток может быть от 1 до 4
    items = [x for x in (items or []) if keep(x.get(kv[0])) and keep(x.get(kv[1]))]
    if not items:
        return ""
    vals = [price(x[kv[0]]) for x in items]
    # ширину слова считаем для каждой плитки: плитки бывают разной ширины (цена на телефоне во всю строку),
    # и длинное «по договорённости» не должно уменьшать цифры в соседних плитках
    lis = "".join('<li%s><span class="v">%s</span><span class="k">%s</span></li>' % (
        lw_style(v, track=0.01) if 'class="ph' not in v else "", v, t(x[kv[1]])) for v, x in zip(vals, items))
    n = len(items)
    return '<div class="wrap"><ul class="tiles%s">%s</ul></div>' % ("" if n == 4 else " tiles--%d" % n, lis)


def proof(d=None):
    """Полоса доверия сразу под заголовком: опыт, отзывы и третий факт страницы (гарантия или выезд).
    Она попадает в первый экран телефона, поэтому с неё начинается каждая страница под рекламу.
    Первые два факта общие (src/site.json, поле proof), третий страница может заменить полем proof3."""
    items = list(cfg.get("proof", []))
    if d and d.get("proof3"):
        items = items[:2] + [d["proof3"]]
    if not items:
        return ""
    lis = "".join('<li><b>%s</b><span>%s</span></li>' % (t(x["v"]).replace("+", "<i>+</i>"), t(x["k"])) for x in items)
    return '<ul class="proof"%s>%s</ul>' % (lw_style(*[x["v"] for x in items], track=0.01, whole=True), lis)


HS = [92, 95, 90, 94, 96, 91, 93, 95, 89, 94, 92, 96, 90, 93, 95, 91, 54, 94, 92, 96, 90, 93, 95, 89, 94, 91, 95, 92]


def ornament():
    bars = "".join('<rect x="%d" y="%d" width="12" height="%d" rx="2" fill="%s"/>' % (
        i * 20, 100 - h, h, "#ff5a14" if h < 60 else "#1fc48c") for i, h in enumerate(HS))
    return '<svg class="hero__orn" viewBox="0 0 552 100" preserveAspectRatio="none" aria-hidden="true">%s</svg>' % bars


def hero(d, tiles_html="", plain_hero=False, trust=False):
    slug = d["slug"]
    key = None if plain_hero else IMG.get(slug)
    has = key in IMGMETA
    # пункты под заголовком повторяют плитки, поэтому выводим их только на страницах без плиток
    bul = "" if tiles_html else "".join("<li><span>%s</span></li>" % t(b) for b in d.get("hero_bullets", []) if keep(b))
    eyebrow = '<p class="eyebrow">%s</p>' % t(d["eyebrow"]) if d.get("eyebrow") else ""
    # на странице контактов номер виден сразу, текстом: на телефоне кнопки первого экрана убраны в нижнюю панель
    tel = '<a class="bigtel bigtel--hero" href="%s">%s</a>' % (TEL, t(cfg["phone_display"])) if slug == "kontakty" else ""
    return f'''<section class="hero{" hero--img" if has else " hero--plain"}" data-place="hero">
{hero_bg(key) if has else ornament()}
<div class="wrap hero__in hero__in--one"><div>
{crumbs(slug)}
{eyebrow}
<h1{lw_style(head(d["h1"]))}>{head(d["h1"])}</h1>
{proof(d) if trust else ""}
<p class="lead">{t(d.get("lead", ""))}</p>
{tel}
{'<ul class="hero__bul">%s</ul>' % bul if bul else ""}
{cta(slug)}
</div></div>
{tiles_html}
</section>'''


def pack():
    hs = HS
    cells = "".join('<i%s style="--h:%d;--i:%d"%s></i>' % (
        ' class="bad"' if h < 60 else "", h, i, ' data-v="6,4 В"' if h < 60 else "") for i, h in enumerate(hs))
    bad = "Модуль 17 просел до 6,4 В. Блок управления видит перекос и зажигает ошибку гибридной системы."
    ok = "Слабый модуль заменили на проверенный со склада. Напряжения выровнялись, батарея снова в работе."
    return f'''<div class="pack" data-pack data-bad="{bad}" data-ok="{ok}">
<div class="pack__top"><span>Пример: Prius 20 и 30<br>28 модулей в батарее</span><b>201,6 В</b></div>
<div class="pack__cells" role="img" aria-label="Схема батареи из 28 модулей. Семнадцатый модуль просел до 6,4 вольта">{cells}</div>
<div class="pack__axis" aria-hidden="true"><span>01</span><span>07</span><span>14</span><span>21</span><span>28</span></div>
<div class="pack__read"><div><span>Разброс</span><b data-spread>1,4 В</b></div><div><span>Ошибка</span><b data-code>P0A80</b></div><div><span>Слабых</span><b data-weak>1 из 28</b></div></div>
<p class="pack__status"><i class="pack__dot" aria-hidden="true"></i><span data-status aria-live="polite">{bad}</span></p>
<button class="pack__btn" type="button" data-fix aria-pressed="false">Заменить слабый модуль</button>
</div>'''


def faq_block(faq, bg=""):
    if not faq:
        return ""
    items = "".join("<details><summary><span>%s</span></summary><p>%s</p></details>" % (t(x["q"]), t(x["a"])) for x in faq)
    return f'''<section class="sec{bg}" id="faq"><div class="wrap split">
<div class="sec__head"><p class="eyebrow">Вопросы</p><h2>Частые вопросы</h2><p>{t("Не нашли свой? Позвоните или напишите в WhatsApp, ответит мастер.")}</p></div>
<div class="faq">{items}</div></div></section>'''


def sec_head(s, eyebrow=None):
    eb = '<p class="eyebrow">%s</p>' % t(eyebrow) if eyebrow else ""
    intro = "<p>%s</p>" % t(s["intro"]) if s.get("intro") else ""
    return '<div class="sec__head">%s<h2>%s</h2>%s</div>' % (eb, head(s.get("h2", "")), intro)


def blurb(slug):
    """Короткое описание страницы для карточек-ссылок."""
    if slug in KID:
        return KID[slug]["text"]
    return PAGES.get(slug, {}).get("lead", "")


def related(d, bg=""):
    rel = [s for s in d.get("related", []) if s in PAGES and s != d["slug"]][:3]
    if not rel:
        return ""
    cards = "".join('<a class="card" href="%s"><h3>%s</h3><p>%s</p><span class="more">Подробнее</span></a>' % (
        href(s), t(NAMES.get(s, PAGES[s].get("h1", ""))), t(blurb(s))) for s in rel)
    return ('<section class="sec%s"><div class="wrap"><div class="sec__head"><p class="eyebrow">Рядом</p>'
            '<h2>%s</h2></div><div class="grid grid--3">%s</div></div></section>') % (bg, head("Что ещё может пригодиться"), cards)


# ---------------------------------------------------------------- секции страниц услуг
def render_sections(d):
    """Возвращает (html, оглавление, фон следующего блока)."""
    out, toc = [], []
    light = 0  # 0 бумага, 1 белый
    slug = d["slug"]
    used = set(RESERVED_IDS)
    for i, s in enumerate(d.get("sections", [])):
        ty = s.get("type")
        sid = anchor(s["nav"], used) if s.get("nav") else "s%d" % (i + 1)
        if s.get("nav"):
            toc.append((sid, s["nav"]))
        if ty == "callout":
            bg = " sec--card" if light else ""
            out.append('<section class="sec sec--tight%s" id="%s"><div class="wrap"><div class="callout"><h3>%s</h3><p>%s</p></div></div></section>' % (
                bg, sid, t(s.get("title")), t(s.get("text"))))
            continue
        if ty == "steps":
            body = '<ol class="steps">%s</ol>' % "".join(
                "<li><h3>%s</h3><p>%s</p></li>" % (t(x.get("title")), t(x.get("text"))) for x in s.get("items", []))
            out.append('<section class="sec sec--dark" id="%s"><div class="wrap split">%s%s</div></section>' % (sid, sec_head(s), body))
            continue
        bg = " sec--card" if light else ""
        light ^= 1
        if ty == "text":
            fact = ""
            if s.get("fact"):
                val = t(s["fact"].get("value"))
                # короткое значение («100–150 тыс. руб.») ставим одной строкой, чтобы «руб.» не падало вниз;
                # длинное пусть переносится, тогда считаем только самый длинный кусок
                fit = lw_style(val, track=0.01, whole=lw(val, track=0.01, whole=True) <= 8)
                fact = '<div class="fact"%s><b>%s</b><span>%s</span></div>' % (fit, val, t(s["fact"].get("label")))
            body = '<div class="prose">%s%s</div>' % ("".join("<p>%s</p>" % t(p) for p in s.get("paragraphs", []) if keep(p)), fact)
            out.append('<section class="sec%s" id="%s"><div class="wrap split">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        elif ty == "list":
            body = '<ul class="checks">%s</ul>' % "".join("<li><span>%s</span></li>" % t(v) for v in s.get("items", []) if keep(v))
            out.append('<section class="sec%s" id="%s"><div class="wrap split">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        elif ty == "cards":
            n = len(s.get("items", []))
            body = '<div class="grid %s">%s</div>' % ("grid--2" if n in (2, 4) else "grid--3", "".join(
                '<div class="card"><h3>%s</h3><p>%s</p></div>' % (t(x.get("title")), t(x.get("text"))) for x in s["items"]))
            out.append('<section class="sec%s" id="%s"><div class="wrap">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        elif ty == "compare":
            def side(x):
                return "<div><h3>%s</h3><ul>%s</ul></div>" % (t(x.get("title")), "".join("<li><span>%s</span></li>" % t(v) for v in x.get("items", [])))
            body = '<div class="cmp"%s>%s%s</div>' % (
                lw_style(t(s["left"].get("title")), t(s["right"].get("title")), track=0.01), side(s["left"]), side(s["right"]))
            out.append('<section class="sec%s" id="%s"><div class="wrap">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        elif ty == "table":
            cols = s.get("columns", [])
            thead = "".join("<th>%s</th>" % t(c) for c in cols)
            rows = "".join("<tr>%s</tr>" % "".join(
                '<td data-label="%s"><span>%s</span></td>' % (attr(cols[k]) if k < len(cols) else "", t(c)) for k, c in enumerate(r)) for r in s.get("rows", []))
            note = '<p class="note">%s</p>' % t(s["note"]) if s.get("note") else ""
            body = '<div class="tbl"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>%s' % (thead, rows, note)
            out.append('<section class="sec%s" id="%s"><div class="wrap">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        elif ty == "prices":
            rows = "".join(price_row(x.get("name"), x.get("note"), x.get("price")) for x in s.get("items", []))
            note = '<p class="note">%s</p>' % t(s["note"]) if s.get("note") else ""
            body = '<div><ul class="rows rows--price">%s</ul>%s%s</div>' % (rows, note, cta(slug, " cta-row--light", "prices"))
            out.append('<section class="sec%s" id="%s"><div class="wrap split">%s%s</div></section>' % (bg, sid, sec_head(s), body))
        else:
            print("WARN unknown section type:", ty, "in", slug, file=sys.stderr)
    return "".join(out), toc, light


def tocbar(toc):
    if len(toc) < 3:
        return ""
    links = "".join('<a href="#%s">%s</a>' % (sid, t(n)) for sid, n in toc)
    return '<nav class="tocbar" aria-label="Разделы страницы"><div class="wrap"><div class="toc">%s</div></div></nav>' % links


# ---------------------------------------------------------------- страницы
def build_service(d):
    slug = d["slug"]
    secs, toc, light = render_sections(d)
    if d.get("faq"):
        toc.append(("faq", "Вопросы"))
    extra = ""
    if slug == "vvb-prius":  # фирменная схема батареи после первого блока
        first_end = secs.find("</section>") + len("</section>")
        widget = f'''<section class="sec sec--dark"><div class="wrap packsec">
<div class="sec__head"><p class="eyebrow">Наглядно</p><h2>{head("Один слабый модуль останавливает всю батарею")}</h2>
<p>{t("В батарее Prius 20 и 30 стоит 28 модулей. Нажмите кнопку и посмотрите, что меняется после замены одного из них.")}</p></div>
{pack()}</div></section>'''
        secs = secs[:first_end] + widget + secs[first_end:]
    faq_bg = " sec--card" if light else ""
    rel_bg = "" if light else " sec--card"
    if slug == "proverka":  # кнопка, которая включает жёлтую подсветку незаполненного на всём сайте
        extra = ('<section class="sec sec--tight"><div class="wrap"><div class="callout"><h3>Посмотреть на сайте</h3>'
                 '<p>%s</p><p><a class="more" href="index.html?proverka">Включить режим проверки</a></p></div></div></section>') % t(
            "В режиме проверки места, которые ещё нужно заполнить, подсвечены жёлтым на всех страницах. "
            "Выключается ссылкой в жёлтой плашке сверху.")
        secs = extra + secs
        extra = ""
    body = (hero(d, tiles(d.get("summary"), kv=("v", "k")), trust=slug in TOPIC) + tocbar(toc) + secs + extra
            + faq_block(d.get("faq"), faq_bg) + related(d, rel_bg) + lead_form(slug))
    kind = "service" if slug in TOPIC else "page"
    return page(d, body, kind)


def build_hub(d):
    slug = d["slug"]
    kids = []
    for i, c in enumerate(d.get("children", [])):
        key = IMG.get(c["slug"])
        pic = img(key, sizes="(min-width:760px) 45vw, 100vw") if key in IMGMETA else ""
        bul = "".join("<li><span>%s</span></li>" % t(b) for b in c.get("bullets", []))
        pv = price(c.get("price"))
        if not pv.startswith("<mark"):  # настоящая цена одним куском: подпись и цена стоят в flex-строке
            pv = '<span class="kid__pv">%s</span>' % pv
        kids.append(f'''<a class="kid" href="{href(c["slug"])}">
<div class="kid__img">{pic}<span class="kid__n">{i + 1:02d}</span></div>
<div class="kid__body"><h3>{head(c["title"])}</h3><p>{t(c["text"])}</p><ul>{bul}</ul>
<div class="kid__foot"><span class="kid__price">Цена {pv}</span><span class="more">Подробнее</span></div></div>
</a>''')
    kids_fit = lw_style(*[head(c["title"]) for c in d.get("children", [])])
    sits = "".join('<a href="%s"><b>%s</b><span>%s</span></a>' % (href(s["slug"]), t(s["q"]), t(s["a"]))
                   for s in d.get("situations", []) if s.get("slug") in PAGES)
    about = d.get("about", {})
    body = f'''{hero(d, tiles(d.get("facts")), trust=True)}
<section class="sec" id="uslugi"><div class="wrap">
<div class="sec__head"><p class="eyebrow">{t(NAMES[slug])}</p><h2>{head(HUB_H2.get(slug, "Услуги направления"))}</h2></div>
<div class="kids"{kids_fit}>{"".join(kids)}</div>
</div></section>
<section class="sec sec--card" id="situacii"><div class="wrap">
<div class="sec__head"><p class="eyebrow">С чем приходят</p><h2>{head("Узнали свою ситуацию?")}</h2><p>{t("Нажмите на неё и попадёте на страницу с подробностями.")}</p></div>
<div class="pick">{sits}</div>
</div></section>
<section class="sec" id="o-napravlenii"><div class="wrap split">
<div class="sec__head"><h2>{head(about.get("h2", ""))}</h2></div>
<div class="prose">{"".join("<p>%s</p>" % t(p) for p in about.get("paragraphs", []) if keep(p))}</div>
</div></section>
{faq_block(d.get("faq"), " sec--card")}
{lead_form(slug)}'''
    return page(d, body, "service")


def build_home(d):
    w, fl, av, ab = d.get("workshop", {}), d.get("fleet", {}), d.get("avito", {}), d.get("about", {})
    # быстрый выбор направления: главная работает как визитка по ссылке из соцсетей
    def nohyph(s):  # «премиум-авто» в узкой плитке не рвём по дефису
        return _HYPH.sub(lambda m: '<span class="nw">%s</span>' % m.group(1) if len(m.group(1)) <= 14 else m.group(1), s)
    quick = "".join('<a href="%s"><b>%s</b><span>%s</span></a>' % (href(x["slug"]), t(x.get("short_title") or x["title"]), nohyph(t(x.get("short", ""))))
                    for x in d.get("doors", []))
    quick_fit = lw_style(*[t(x.get("short_title") or x["title"]) for x in d.get("doors", [])])
    brands = d.get("brands", [])
    track = "".join('<span%s>%s</span><i></i>' % (' class="on"' if i % 2 == 0 else "", html.escape(b)) for i, b in enumerate(brands))
    door_img = {"gibridy": "hybrid", "akkumulyatory": "agm", "vskrytie-i-klyuchi": "keyhand", "vyezdnaya-pomoshch": "mobile"}
    doors = []
    for i, x in enumerate(d.get("doors", [])):
        links = "".join('<a href="%s"><span>%s</span></a>' % (href(l["slug"]), t(l["t"])) for l in x.get("links", []))
        key = door_img.get(x["slug"])
        doors.append(f'''<article class="door">
<div class="door__img">{img(key, sizes="(min-width:760px) 50vw, 100vw", flip=False) if key in IMGMETA else ""}</div>
<span class="door__n">{i + 1:02d}</span>
<h3 class="door__t"><a href="{href(x["slug"])}">{t(x["title"])}</a></h3>
<p>{t(x["text"])}</p>
<div class="door__links">{links}</div>
</article>''')
    nums, nums_w = [], 0.0
    for x in w.get("nums", []):
        n = int(x["n"])
        shown = ("{:,}".format(n).replace(",", NB)) if n >= 10000 else str(n)
        suf = "<sup>%s</sup>" % html.escape(x["suf"]) if x.get("suf") else ""
        unit = "<small>%s</small>" % t(x["unit"]) if x.get("unit") else ""
        nums.append('<li><b><span data-count="%d">%s</span>%s%s</b><span>%s</span></li>' % (n, shown, suf, unit, t(x["k"])))
        # цифра, знак «+» в 0,6 кегля и единица в 0,44 кегля стоят в одну строку без переноса
        one = lw(shown, track=0.01) + 0.6 * lw(x.get("suf") or "", track=0.01)
        if x.get("unit"):
            one += 0.44 * (lw(x["unit"], track=0.03) + 0.14)
        nums_w = max(nums_w, one)
    nums_fit = ' style="--lw:%s"' % ("%.2f" % nums_w).rstrip("0").rstrip(".") if nums_w else ""
    steps = "".join("<li><h3>%s</h3><p>%s</p></li>" % (t(x["title"]), t(x["text"])) for x in d.get("steps", []))
    fleet_bul = "".join("<li><span>%s</span></li>" % t(b) for b in fl.get("bullets", []))
    av_text = av.get("text", "")
    if cfg.get("avito_url"):
        avito_btn = '<a class="btn btn--line" href="%s" target="_blank" rel="noopener">%s</a>' % (attr(cfg["avito_url"]), t(av.get("cta")))
    elif DRAFT:
        avito_btn = '<p><mark class="ph">Сюда встанет ссылка на профиль Авито и 3 настоящих отзыва</mark></p>'
    else:  # ссылки на профиль пока нет: не обещаем «их можно прочитать»
        avito_btn = '<span class="na" data-q="ссылка на профиль Авито"></span>'
        av_text = av.get("text_nolink") or av_text
    body = f'''<section class="hero hero--home{" hero--img" if "hero" in IMGMETA else ""}" data-place="hero">
{hero_bg("hero")}
<div class="wrap hero__in"><div>
<p class="h1-city">{t(d.get("city", ""))}</p>
<h1{lw_style(head(d["h1"]))}>{head(d["h1"])}</h1>
<nav class="qp" aria-label="Направления"{quick_fit}>{quick}</nav>
{proof()}
<p class="lead">{t(d.get("lead", ""))}</p>
{cta()}
</div>
{pack()}
</div>
</section>
<div class="brands"><p class="sr">Работаем с автомобилями {", ".join(html.escape(b) for b in brands)}.</p>
<div class="brands__track" aria-hidden="true">{track}{track}</div></div>
<section class="sec" id="napravleniya"><div class="wrap">
<div class="sec__head"><p class="eyebrow">Направления</p><h2>{head(d.get("doors_h2", ""))}</h2><p>{t(d.get("doors_intro", ""))}</p></div>
<div class="doors"{lw_style(*[t(x["title"]) for x in d.get("doors", [])])}>{"".join(doors)}</div>
</div></section>
<section class="sec sec--dark" id="masterskaya"><div class="wrap nums">
<div><div class="sec__head"><p class="eyebrow">{t(w.get("eyebrow", ""))}</p><h2>{head(w.get("h2", ""))}</h2></div>
<div class="prose">{"".join("<p>%s</p>" % t(p) for p in w.get("paragraphs", []) if keep(p))}
<p><a class="more" href="{href(w.get("link", {}).get("slug", "o-mastere"))}">{t(w.get("link", {}).get("t", ""))}</a></p></div></div>
<ul class="nums__grid"{nums_fit}>{"".join(nums)}</ul>
</div></section>
<section class="sec" id="kak"><div class="wrap">
<div class="sec__head"><p class="eyebrow">Порядок работы</p><h2>{head(d.get("steps_h2", ""))}</h2></div>
<ol class="steps steps--row">{steps}</ol>
</div></section>
<section class="sec sec--flush" id="parkam"><div class="wrap">
<div class="band"><div class="band__img">{img("fleet", alt="") if "fleet" in IMGMETA else ""}</div>
<p class="eyebrow">{t(fl.get("eyebrow", ""))}</p><h2>{head(fl.get("h2", ""))}</h2><p>{t(fl.get("text", ""))}</p>
<ul>{fleet_bul}</ul>
<a class="btn btn--hv" href="{href(fl.get("slug", "taksoparkam"))}">{t(fl.get("cta", ""))}</a></div>
</div></section>
<section class="sec sec--card" id="otzyvy"><div class="wrap avito">
<div class="avito__big" aria-hidden="true">{t(av.get("big", ""))}</div>
<div><h2><span class="sr">{t(av.get("big", ""))} </span>{head(av.get("h2", ""))}</h2><p>{t(av_text)}</p>{avito_btn}</div>
</div></section>
<section class="sec" id="o-nas"><div class="wrap split">
<div class="sec__head"><h2>{head(ab.get("h2", ""))}</h2></div>
<div class="prose">{"".join("<p>%s</p>" % t(p) for p in ab.get("paragraphs", []) if keep(p))}</div>
</div></section>
{faq_block(d.get("faq"), " sec--card")}
{lead_form("index")}'''
    return page(d, body, "home")


def build_rows_page(d, key, with_price):
    """uslugi (items: name/text) и ceny (rows: name/note/price), сгруппированные по направлениям."""
    order, by_dir = [], {}
    for g in d.get("groups", []):
        if g["dir"] not in by_dir:
            by_dir[g["dir"]] = []
            order.append(g["dir"])
        by_dir[g["dir"]].append(g)
    used = set(RESERVED_IDS)
    toc = [(anchor(name, used), name) for name in order]
    out = []
    for i, name in enumerate(order):
        groups = []
        for g in by_dir[name]:
            if with_price:
                rows = "".join(price_row(x.get("name"), x.get("text") or x.get("note") or "", x.get("price")) for x in g.get(key, []))
            else:
                rows = "".join('<li><b>%s</b><span>%s</span></li>' % (
                    t(x.get("name")), t(x.get("text") or x.get("note") or "")) for x in g.get(key, []))
            link = '<a class="more" href="%s">Подробнее об услуге</a>' % href(g["slug"]) if g.get("slug") in PAGES else ""
            intro = "<p>%s</p>" % t(g["intro"]) if g.get("intro") else ""
            groups.append('<div class="grp"><div class="grp__h"%s><h3>%s</h3>%s</div>%s<ul class="rows%s">%s</ul></div>' % (
                lw_style(t(g["title"]), track=0.01), t(g["title"]), link, intro, " rows--price" if with_price else "", rows))
        out.append('<section class="sec%s" id="%s"><div class="wrap"><div class="sec__head"><p class="eyebrow">%02d</p><h2>%s</h2></div>%s</div></section>' % (
            " sec--card" if i % 2 else "", toc[i][0], i + 1, t(name), "".join(groups)))
    n = len(order)
    notes = ""
    if d.get("notes"):
        notes = ('<section class="sec%s"><div class="wrap split"><div class="sec__head"><h2>%s</h2></div>'
                 '<ul class="checks">%s</ul></div></section>') % (" sec--card" if n % 2 else "", head("Из чего складывается цена"), "".join("<li><span>%s</span></li>" % t(x) for x in d["notes"]))
        n += 1
    body = hero(d, plain_hero=True, trust=True) + tocbar(toc) + "".join(out) + notes + faq_block(d.get("faq"), " sec--card" if n % 2 else "") + lead_form(d["slug"])
    return page(d, body)


# ---------------------------------------------------------------- обёртка страницы
def jsonld(d, kind):
    slug = d["slug"]
    url = page_url(slug)
    biz = {"@type": "AutoRepair", "@id": DOMAIN + "/#business", "name": cfg["brand"], "description": plain(cfg["tagline"]),
           "url": DOMAIN + "/", "telephone": cfg["phone_tel"], "image": DOMAIN + "/assets/img/og.jpg",
           "areaServed": [{"@type": "City", "name": "Москва"}, {"@type": "AdministrativeArea", "name": "Московская область"}],
           "address": {"@type": "PostalAddress", "addressLocality": "Москва", "addressCountry": "RU"}}
    if not is_ph(cfg.get("address")):
        biz["address"]["streetAddress"] = cfg["address"]
    if cfg.get("avito_url"):
        biz["sameAs"] = [cfg["avito_url"]]
    if cfg.get("hours_schema"):  # например "Mo-Su 09:00-21:00"
        biz["openingHours"] = cfg["hours_schema"]
    graph = [biz]
    if kind == "home":
        graph.append({"@type": "WebSite", "@id": DOMAIN + "/#website", "url": DOMAIN + "/", "name": cfg["brand"], "inLanguage": "ru"})
    else:
        chain = [("Главная", DOMAIN + "/")]
        if PARENT.get(slug):
            chain.append((NAMES[PARENT[slug]], page_url(PARENT[slug])))
        chain.append((NAMES.get(slug, plain(d["h1"])), url))
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(chain)]})
    if kind == "service":
        graph.append({"@type": "Service", "@id": url + "#service", "name": plain(d["h1"]),
                      "description": plain(d.get("description", "")),
                      "serviceType": SERVICE_TYPE.get(slug, plain(d["h1"])), "provider": {"@id": DOMAIN + "/#business"},
                      "areaServed": biz["areaServed"], "url": url})
    if d.get("faq"):
        graph.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": plain(x["q"]), "acceptedAnswer": {"@type": "Answer", "text": plain(x["a"])}}
            for x in d["faq"]]})
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)


SEARCH_NOTE = ("Страница сайта автомастерской: ремонт высоковольтных батарей гибридов, восстановление AGM-аккумуляторов, "
               "вскрытие машин с севшим аккумулятором и автомобильные ключи. Тёмный дизайн с оранжевым акцентом, крупные "
               "заголовки, фотографии, карточки услуг, цены, вопросы и ответы, кнопки звонка и WhatsApp. "
               "Многостраничный сайт-визитка автосервиса, лендинг услуг.")
GFONTS = ("https://fonts.googleapis.com/css2?family=Sofia+Sans+Extra+Condensed:wght@800;900&family=Golos+Text:wght@400;500;600"
          "&family=JetBrains+Mono:wght@500;700&display=swap")


METRIKA = ('''<script>
(function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};m[i].l=1*new Date();
for(var j=0;j<document.scripts.length;j++){if(document.scripts[j].src===r){return;}}
k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)})
(window,document,"script","https://mc.yandex.ru/metrika/tag.js?id=%(id)s","ym");
ym(%(id)s,"init",{ssr:true,webvisor:true,clickmap:true,accurateTrackBounce:true,trackLinks:true});
</script>
''')


def metrika_head():
    """Код счётчика Яндекс Метрики. Его нет, пока в src/site.json пустое поле metrika_id, и нет в превью."""
    return METRIKA % {"id": YM} if YM and not PREVIEW else ""


def metrika_body():
    if not YM or PREVIEW:
        return ""
    return '<noscript><div><img src="https://mc.yandex.ru/watch/%s" style="position:absolute;left:-9999px" alt=""></div></noscript>\n' % YM


def page(d, body, kind="page"):
    slug = d["slug"]
    url = page_url(slug)
    for f in ("title", "description"):
        if "{{" in d.get(f, ""):
            print("WARN placeholder in", f, "of", slug, file=sys.stderr)
    has_ph = 'class="ph' in body
    h2_fit = lw_style(*re.findall(r"<h2[^>]*>(.*?)</h2>", body, flags=re.S), name="--lw2")
    check = ' <a href="proverka.html">Список вопросов</a>' if "proverka" in PAGES and slug != "proverka" else ""
    draft = ('<div class="draft"><div class="wrap">Черновик. Жёлтое уточнит мастер.%s</div></div>' % check
             if DRAFT and (has_ph or slug == "proverka") else "")
    key = IMG.get(slug)
    preload = ""
    if key in IMGMETA and kind != "plain" and slug not in ("uslugi", "ceny", "kontakty"):
        m = IMGMETA[key]
        preload = '<link rel="preload" as="image" href="assets/img/%s.webp" imagesrcset="assets/img/%s-s.webp %dw, assets/img/%s.webp %dw" imagesizes="100vw">\n' % (
            key, key, m["sw"], key, m["w"])
    if PREVIEW:
        fonts = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
                 '<link href="%s" rel="stylesheet">') % GFONTS
        search = '\n<meta name="claude:search" content="%s">' % SEARCH_NOTE
        robots = '<meta name="robots" content="noindex">\n'
    else:
        fonts = ('<link rel="preload" href="assets/fonts/sofia-xcond-cyrillic.woff2" as="font" type="font/woff2" crossorigin>\n'
                 '<link rel="preload" href="assets/fonts/golos-cyrillic.woff2" as="font" type="font/woff2" crossorigin>\n'
                 '<link rel="stylesheet" href="%s">' % asset("fonts.css"))
        search, robots = "", ""
    if slug in ("proverka", "politika") or NOINDEX:
        # пока сайт закрыт (поле noindex в src/site.json), поисковикам его не показываем; на рекламу это не влияет
        robots = '<meta name="robots" content="noindex">\n'
    return f'''<!DOCTYPE html>
<html lang="ru"{' data-ym="%s"' % YM if YM and not PREVIEW else ""}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{attr(d["title"])}</title>{search}
<meta name="description" content="{attr(d.get("description", ""))}">
{robots}<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ru_RU">
<meta property="og:site_name" content="{attr(cfg["brand"])}">
<meta property="og:title" content="{attr(d["title"])}">
<meta property="og:description" content="{attr(d.get("description", ""))}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{DOMAIN}/assets/img/og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{attr(cfg["brand"])}: {attr(plain(cfg["tagline"]).lower())}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{attr(d["title"])}">
<meta name="twitter:description" content="{attr(d.get("description", ""))}">
<meta name="twitter:image" content="{DOMAIN}/assets/img/og.jpg">
<meta name="theme-color" content="#0a0e12">
<meta name="format-detection" content="telephone=no">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
{preload}{fonts}
<link rel="stylesheet" href="{asset("site.css")}">
<script>document.documentElement.className="js"</script>
<script type="application/ld+json">{jsonld(d, kind)}</script>
{metrika_head()}</head>
<body>
{metrika_body()}{draft}
{header(slug)}
<main id="main"{h2_fit}>
{body}
</main>
{footer(slug)}
</body>
</html>
'''


# ---------------------------------------------------------------- запуск
def load():
    for f in sorted(CONTENT.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # битый файл не должен ронять всю сборку
            print("BAD JSON", f.name, e, file=sys.stderr)
            continue
        d.setdefault("slug", f.stem)
        PAGES[d["slug"]] = d
    NAMES.update(dict(HUBS))
    NAMES.update(dict(FLAT))
    if cfg.get("proverka") is False:
        PAGES.pop("proverka", None)  # служебная страница для мастера; в меню её нет, поисковикам закрыта
    if "proverka" in PAGES:
        NAMES["proverka"] = "Проверка перед запуском"
    if not YM:
        PAGES.pop("politika", None)  # политика нужна, когда на сайте работает счётчик Метрики
    if "politika" in PAGES:
        NAMES["politika"] = "Политика конфиденциальности"
        op = str(cfg.get("operator") or "").strip() or "{{кто оператор: ФИО или название ИП и ИНН}}"
        for sec in PAGES["politika"].get("sections", []):
            for key in ("paragraphs", "items"):
                sec[key] = [x.replace("$operator", op).replace("$phone", cfg["phone_display"]) for x in sec.get(key, [])]
    for slug, name in HUBS:
        kids = [(c["slug"], c["title"]) for c in PAGES.get(slug, {}).get("children", [])]
        DIRS.append((slug, name, kids))
        for c in PAGES.get(slug, {}).get("children", []):
            NAMES[c["slug"]] = c["title"]
            PARENT[c["slug"]] = slug
            KID[c["slug"]] = c
    missing = [s for s in NAMES if s not in PAGES]
    if missing:
        print("MISSING content:", missing, file=sys.stderr)


def build_all(out, preview):
    global PREVIEW
    PREVIEW = preview
    if out.exists():
        shutil.rmtree(out)
    skip = shutil.ignore_patterns("fonts", "fonts.css", "meta.json", "og.jpg") if preview else shutil.ignore_patterns("meta.json")
    shutil.copytree(SRC / "assets", out / "assets", ignore=skip)
    urls = []
    for slug, d in PAGES.items():
        if slug == "index":
            html_out = build_home(d)
        elif slug in dict(HUBS) and d.get("children"):
            html_out = build_hub(d)
        elif slug == "uslugi":
            html_out = build_rows_page(d, "items", with_price=False)
        elif slug == "ceny":
            html_out = build_rows_page(d, "rows", with_price=True)
        else:
            html_out = build_service(d)
        (out / href(slug)).write_text(html_out, encoding="utf-8")
        if slug not in ("proverka", "politika"):
            urls.append(page_url(slug))
    if preview:
        return
    d404 = {"slug": "404", "title": "Страница не найдена | %s" % cfg["brand"], "description": "",
            "eyebrow": "Ошибка 404", "h1": "Такой страницы нет",
            "lead": "Возможно, ссылка устарела. Выберите направление ниже или позвоните, подскажем."}
    links = "".join('<li><a class="btn btn--line" href="%s">%s</a></li>' % (href(s), n) for s, n in HUBS)
    body404 = hero(d404, plain_hero=True).replace(crumbs("404"), "") + (
        '<section class="sec"><div class="wrap"><ul class="e404">%s</ul></div></section>' % links) + lead_form("404")
    html404 = page(d404, body404, "plain")
    html404 = re.sub(r'<link rel="canonical"[^>]*>\n|<meta property="og:url"[^>]*>\n|<script type="application/ld\+json">.*?</script>\n', "", html404, flags=re.S)
    html404 = html404.replace('<meta name="robots" content="noindex">\n', "")
    html404 = html404.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="%s">\n<meta name="robots" content="noindex">' % BASE_PATH, 1)
    (out / "404.html").write_text(html404, encoding="utf-8")
    today = datetime.date.today().isoformat()
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % "\n".join(
            "  <url><loc>%s</loc><lastmod>%s</lastmod></url>" % (u, today) for u in sorted(urls)), encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % DOMAIN, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")  # GitHub Pages: отдавать файлы как есть
    llms = ["# %s" % cfg["brand"], "",
            "> %s. Москва и Московская область. Мастерская и выезд. Опыт более 10 лет, более 5000 отзывов на Авито, гарантия 1 год на высоковольтные батареи и AGM-аккумуляторы. Телефон и WhatsApp: %s." % (
                plain(cfg["tagline"]), cfg["phone_display"]), ""]
    facts = ["Телефон и WhatsApp: %s. Клиенты звонят или пишут в WhatsApp, онлайн-записи нет." % cfg["phone_display"],
             "Где работаем: Москва и Московская область, в мастерской и с выездом к машине.",
             "Мастер: %s, ремонтирует батареи и аккумуляторы более 10 лет." % cfg["master"],
             "Отзывы: более 5000 на Авито.",
             "Склад: около 100 000 проверенных модулей для гибридных батарей.",
             "Гарантия: 1 год на восстановленные и собранные высоковольтные батареи (ВВБ) и AGM-аккумуляторы.",
             "Машины: Toyota Prius 10, 20, 30 и 40, другие гибриды Toyota и Lexus; Porsche, BMW, Mercedes, Maybach, Audi.",
             "Цены: точную сумму называем после диагностики, ориентир даём по телефону.",
             "Вскрытие автомобилей и изготовление ключей: только владельцам, после проверки документов."]
    if not is_ph(cfg.get("address")):
        facts.append("Адрес мастерской: %s." % plain(cfg["address"]).rstrip("."))
    if not is_ph(cfg.get("hours")):
        facts.append("Режим работы: %s." % plain(cfg["hours"]).rstrip("."))
    if cfg.get("avito_url"):
        facts.append("Профиль с отзывами на Авито: %s" % cfg["avito_url"])
    llms += ["## Факты", ""] + ["- " + x for x in facts] + [""]
    tail = re.compile(r"\s*(?:Звоните|Позвоните)[^.]*\.\s*$")
    groups = [("Направления", ["index"] + [s for s, _ in HUBS])]
    groups += [(name, [s for s, _ in kids]) for _, name, kids in DIRS if kids]
    groups.append(("Мастерская", ["taksoparkam", "uslugi", "ceny"]))
    groups.append(("Optional", ["o-mastere", "kontakty"]))
    for title, slugs in groups:
        llms += ["## %s" % title, ""]
        for s in slugs:
            if s in PAGES:
                llms.append("- [%s](%s): %s" % (plain(PAGES[s].get("h1", s)), page_url(s),
                                                tail.sub("", plain(PAGES[s].get("description", "")))))
        llms.append("")
    (out / "llms.txt").write_text("\n".join(llms), encoding="utf-8")


def main():
    load()
    build_all(ROOT / "docs", preview=False)
    build_all(ROOT / "preview", preview=True)
    if LEAKS:
        print("WARN в чистом режиме на страницы попали пометки:", sorted(LEAKS), file=sys.stderr)
    if YM and not cfg.get("operator"):
        print("WARN Метрика включена, а в src/site.json не заполнено поле operator для политики", file=sys.stderr)
    mode = "черновик" if DRAFT else "чистый режим для рекламы"
    extra = ", служебная страница proverka.html" if "proverka" in PAGES else ""
    ym = ", Метрика %s" % YM if YM else ", Метрики нет (metrika_id пустой)"
    print("built %d pages -> docs/ and preview/ (%s%s%s)" % (len(PAGES), mode, extra, ym))


if __name__ == "__main__":
    main()
