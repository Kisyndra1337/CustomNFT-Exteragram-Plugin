"""Custom NFT — конструктор своего NFT-подарка для exteraGram.

Каталог подарков, конструктор в стиле нативного (карточка-шапка + плавающие
табы Models / Backdrops / Symbols), свои названия, свой градиент фона и свой
узор картинкой, добавление и показ в профиле.

Рендер подарка и структура конструктора взяты из eblanNFT (@xarmaq).
"""

import base64
import json
import os
import random
import time

import re

from base_plugin import BasePlugin, HookResult

try:
    from base_plugin import MethodHook
except Exception:
    MethodHook = None

try:
    from hook_utils import find_class
except Exception:
    find_class = None

# ui.settings в SDK 1.4.3.3 беднее, чем в 1.4.3.10 — берём по одному компоненту
try:
    from ui.settings import Header
except Exception:
    Header = None
try:
    from ui.settings import Text
except Exception:
    Text = None
try:
    from ui.settings import Divider
except Exception:
    Divider = None
try:
    from ui.settings import Switch
except Exception:
    Switch = None
try:
    from ui.settings import Input
except Exception:
    Input = None

try:
    from android_utils import run_on_ui_thread
except Exception:
    run_on_ui_thread = None
try:
    from android_utils import OnClickListener
except Exception:
    OnClickListener = None

if run_on_ui_thread is None:
    def run_on_ui_thread(func, delay=0):
        """Запасной вариант, если android_utils недоступен: зовём прямо здесь."""
        try:
            func()
        except Exception:
            pass

try:
    from client_utils import get_last_fragment, get_connections_manager
except Exception:
    get_last_fragment = get_connections_manager = None

try:
    from ui.bulletin import BulletinHelper
except Exception:
    BulletinHelper = None

try:
    from ui.alert import AlertDialogBuilder
except Exception:
    AlertDialogBuilder = None

try:
    from file_utils import get_images_dir
except Exception:
    get_images_dir = None
try:
    from file_utils import get_documents_dir
except Exception:
    get_documents_dir = None
try:
    from file_utils import get_cache_dir
except Exception:
    get_cache_dir = None

# наборы стикеров и эмодзи: узор из них — настоящий TL-документ, а значит
# такой узор, в отличие от фото с диска, доезжает и до профиля
try:
    from org.telegram.messenger import MediaDataController
except Exception:
    MediaDataController = None

try:
    from android.widget import (EditText, FrameLayout, ImageView, LinearLayout,
                                ScrollView, TextView)
    from android.graphics import BitmapFactory
    from android.graphics.drawable import GradientDrawable
    from android.view import Gravity, View
    from android.util import TypedValue
    from org.telegram.messenger import AndroidUtilities, ImageLocation
    from org.telegram.ui.ActionBar import BottomSheet, Theme
    from org.telegram.ui.Components import BackupImageView
    from org.telegram.tgnet import RequestDelegate
    from java import dynamic_proxy, jarray, jbyte, jfloat, jint, jclass
except Exception:
    EditText = FrameLayout = ImageView = LinearLayout = ScrollView = TextView = None
    BitmapFactory = GradientDrawable = Gravity = View = TypedValue = None
    AndroidUtilities = ImageLocation = BottomSheet = Theme = BackupImageView = None
    RequestDelegate = dynamic_proxy = jarray = jbyte = jfloat = jint = jclass = None

__id__ = "custom_nft"
__name__ = "Custom NFT"
__description__ = "Каталог и конструктор NFT в одном экране, свои фоны с палитрой, свой узор, показ в профиле."
__author__ = "@you"
__version__ = "1.12.0"
__icon__ = "exteraPlugins/1"
__app_version__ = ">=12.5.1"
__sdk_version__ = ">=1.4.3.3"

DEFAULT_TITLE = "Custom NFT"

# Пресеты градиента: (название, центр, края, цвет узора)
GRADIENT_PRESETS = (
    ("Indigo", 0x7B5CFF, 0x2A1A66, 0xFFFFFF),
    ("Ocean", 0x3EC8FF, 0x0B2E5C, 0xE6F7FF),
    ("Sunset", 0xFF7A59, 0x5A1E3C, 0xFFE4D6),
    ("Emerald", 0x3BE08A, 0x0C3B2E, 0xDFFFF0),
    ("Gold", 0xFFC94D, 0x4A2E05, 0xFFF3D6),
    ("Rose", 0xFF6FA5, 0x4A1030, 0xFFE0EC),
    ("Steel", 0x9AA7B8, 0x1E2733, 0xF0F4F8),
    ("Magma", 0xFF4D4D, 0x3A0A0A, 0xFFD9D9),
)
COLOR_SLOTS = (("center", "Центр"), ("edge", "Края"), ("pattern_color", "Узор"))
CREATE_BG_NAME = "＋ Создать свой фон"
# свои фоны в нативной сетке — клоны настоящего атрибута; без своего backdrop_id
# клиент считает их всех одним фоном и рисует не тот, по которому нажали
CUSTOM_BACKDROP_ID_BASE = 900000

KIND_LABELS = {"model": "model", "backdrop": "backdrop", "pattern": "symbol"}
KIND_RU = {"model": "модель", "backdrop": "фон", "pattern": "узор"}
NAME_KEYS = {"model": "name_model", "backdrop": "name_backdrop", "pattern": "name_pattern"}
TABS = (("model", "Models", "◆"), ("backdrop", "Backdrops", "◑"), ("pattern", "Symbols", "♡"))

IMAGE_EXT = [".png", ".jpg", ".jpeg", ".webp"]

# сколько наборов и стикеров показывать в выборе узора, чтобы шит не раздувался
MAX_STICKER_SETS = 40
MAX_STICKERS_PER_SET = 30

# код запроса для системного выбора картинки; свой, чтобы не пересечься с клиентом
PICK_IMAGE_REQUEST = 40311
MIME_EXT = {"image/png": ".png", "image/webp": ".webp",
            "image/jpeg": ".jpg", "image/jpg": ".jpg"}

# Имя запроса профильных подарков зависит от сборки клиента — вешаемся на все варианты.
SAVED_GIFTS_REQUESTS = (
    "getSavedStarGifts",
    "TL_stars$getSavedStarGifts",
    "TL_stars_getSavedStarGifts",
    "TL_payments_getSavedStarGifts",
    "payments_getSavedStarGifts",
)

# ======================================================================
# нативный каталог: перехват ResaleGiftsFragment (порт из eblanNFT)
# ======================================================================
# Хуки холодные — методы зовутся только пока открыт экран каталога, профиль
# и остальной клиент их не задевают.

if MethodHook is not None:

    class _CatalogHook(MethodHook):
        """Общее: сработать только на нашем экземпляре фрагмента."""

        def __init__(self, plugin):
            super().__init__()
            self.plugin = plugin

        def _mine(self, param):
            try:
                ctrl = getattr(self.plugin, "_catalog_ctrl", None)
                if ctrl is None or ctrl.fragment is None:
                    return None
                return ctrl if ctrl.fragment.equals(param.thisObject) else None
            except Exception:
                return None

    class _CatalogUpdateHook(_CatalogHook):
        """Серверное обновление списка гасим — список у нас свой."""

        def before_hooked_method(self, param):
            if self._mine(param) is not None:
                try:
                    param.setResult(None)
                except Exception:
                    pass

    class _CatalogFillHook(_CatalogHook):
        """Вместо лотов перепродажи кладём в адаптер подарки каталога."""

        def before_hooked_method(self, param):
            ctrl = self._mine(param)
            if ctrl is None:
                return
            try:
                param.setResult(None)
                ctrl._fill(param.args[0], param.args[1])
            except Exception:
                pass

    class _CatalogClickHook(_CatalogHook):
        """Тап по ячейке уводит в наш конструктор, а не в покупку."""

        def before_hooked_method(self, param):
            ctrl = self._mine(param)
            if ctrl is None:
                return
            try:
                param.setResult(None)
                ctrl._click_item(param.args[0])
            except Exception:
                pass

else:
    _CatalogUpdateHook = _CatalogFillHook = _CatalogClickHook = None


class _NativeCatalog:
    """Каталог NFT на настоящем экране Telegram: те же ячейки подарков, что
    в «Мои подарки → + → NFT подарок» у eblanNFT. Тап открывает конструктор."""

    def __init__(self, plugin):
        self.plugin = plugin
        self.fragment = None
        self.adapter = None
        self.items = []
        self._retry = 0
        self._cell_variant = -1

    def show(self):
        plugin = self.plugin
        Fragment = jclass("org.telegram.ui.Gifts.ResaleGiftsFragment")
        uid = plugin._my_uid()
        title = "Каталог NFT"
        # сигнатура конструктора гуляет между сборками — перебираем известные
        attempts = (
            lambda: Fragment(uid, title, 0, None),
            lambda: Fragment(int(uid), title, 0, None),
            lambda: Fragment(uid, title, None),
            lambda: Fragment(uid, title),
            lambda: Fragment(uid),
            lambda: Fragment(),
        )
        last = None
        for index, build in enumerate(attempts):
            try:
                fragment = build()
            except Exception as error:
                last = error
                continue
            if fragment is not None:
                self.fragment = fragment
                plugin.log("catalog: fragment ctor variant=%d" % index)
                break
        if self.fragment is None:
            raise last or Exception("ResaleGiftsFragment ctor unavailable")
        plugin._catalog_ctrl = self
        get_last_fragment().presentFragment(self.fragment)
        run_on_ui_thread(self._init, 150)

    def _init(self):
        plugin = self.plugin
        try:
            list_view = plugin._jfield(self.fragment, "listView")
            empty = plugin._jfield(self.fragment, "emptyView")
            if empty is not None:
                try:
                    empty.setVisibility(View.GONE)
                    empty.setAlpha(0.0)
                except Exception:
                    pass
            self.adapter = plugin._jfield(list_view, "adapter") if list_view is not None else None
            self.items = plugin._catalog_items()
            plugin.log("catalog: init adapter=%s items=%d" % (
                self.adapter is not None, len(self.items or [])))
            self._refresh()
            if not self.items:
                plugin._toast("Загружаю каталог подарков…")
                try:
                    controller = plugin._stars_controller()
                    if controller is not None:
                        controller.loadStarGifts()
                except Exception:
                    pass
                run_on_ui_thread(self._retry_load, 1000)
        except Exception as error:
            plugin.log("catalog init: " + repr(error))

    def _retry_load(self):
        if self.fragment is None or self.items:
            return
        self.items = self.plugin._catalog_items()
        self._refresh()
        if self.items:
            return
        self._retry += 1
        if self._retry < 8:
            run_on_ui_thread(self._retry_load, 1000)
        else:
            self.plugin._toast("Каталог пуст — открой раздел «Подарки» и попробуй снова")

    def _refresh(self):
        try:
            action_bar = self.plugin._jfield(self.fragment, "actionBar")
            if action_bar is not None:
                count = len(self.items or [])
                try:
                    action_bar.setSubtitle(("%d NFT" % count) if count else "Пусто")
                except Exception:
                    pass
            if self.adapter is not None:
                self.adapter.update(True)
                list_view = self.plugin._jfield(self.fragment, "listView")
                if list_view is not None:
                    try:
                        list_view.scrollToPosition(0)
                    except Exception:
                        pass
        except Exception:
            pass

    def _make_cell(self, factory, gift):
        """У asStarGift между сборками разная арность — пробуем по убыванию."""
        for index in range(6):
            try:
                cell = factory.asStarGift(*([0, gift] + [False] * (5 - index)))
            except Exception:
                continue
            if cell is not None:
                if self._cell_variant != index:
                    self._cell_variant = index
                    self.plugin.log("catalog: asStarGift argc=%d" % (7 - index))
                return cell
        return None

    def _fill(self, items, adapter):
        plugin = self.plugin
        try:
            factory = jclass("org.telegram.ui.Gifts.GiftSheet$GiftCell$Factory")
        except Exception as error:
            plugin.log("catalog: нет GiftCell.Factory: " + repr(error))
            return
        added = 0
        for gift in list(self.items or []):
            plugin._unsell(gift)
            cell = self._make_cell(factory, gift)
            if cell is None:
                continue
            try:
                cell.object = gift
            except Exception:
                pass
            items.add(cell)
            added += 1
        plugin.log("catalog: fill %d/%d" % (added, len(self.items or [])))

    def _click_item(self, item):
        plugin = self.plugin
        try:
            gift = getattr(item, "object", None) or plugin._jfield(item, "object")
            if gift is None:
                return
            try:
                self.fragment.finishFragment()
            except Exception:
                pass
            plugin._catalog_ctrl = None
            run_on_ui_thread(lambda: plugin._pick_base_gift(gift), 120)
        except Exception as error:
            plugin.log("catalog click: " + repr(error))


class CustomNFTPlugin(BasePlugin):

    # ==================================================================
    # lifecycle
    # ==================================================================

    def on_plugin_load(self):
        self._saved_cache = {}
        self._sheet = None
        self._catalog_sheet = None
        self._native_sheet = None
        self._sheet_hook_refs = []
        self._catalog_hook_refs = []
        self._catalog_hooks_done = False
        self._catalog_ctrl = None
        self._image_observer = None
        self._image_state = None
        self._image_done = 0
        self._activity_hook_refs = []
        hooked = []
        for name in SAVED_GIFTS_REQUESTS:
            try:
                self.add_hook(name)
                hooked.append(name)
            except Exception:
                continue
        self.log("Custom NFT loaded, hooks: %s" % ", ".join(hooked))
        try:
            self._install_gift_sheet_hooks()
        except Exception as error:
            self.log("gift sheet hooks: " + repr(error))

    def on_plugin_unload(self):
        self._close_sheet()
        self._close_catalog()
        self._stop_image_result()
        for ref in (getattr(self, "_sheet_hook_refs", []) or []) + \
                   (getattr(self, "_catalog_hook_refs", []) or []) + \
                   (getattr(self, "_activity_hook_refs", []) or []):
            try:
                self.unhook_method(ref)
            except Exception:
                continue
        self._sheet_hook_refs = []
        self._catalog_hook_refs = []
        self._activity_hook_refs = []
        self._catalog_hooks_done = False
        self._catalog_ctrl = None

    # ==================================================================
    # нативный шит подарка: тап по проценту открывает каталог
    # ==================================================================

    def _install_gift_sheet_hooks(self):
        if MethodHook is None or getattr(self, "hook_method", None) is None:
            self.log("gift sheet hooks: MethodHook недоступен")
            return
        sheet_class = None
        for name in ("org.telegram.ui.Stars.StarGiftSheet",
                     "org.telegram.ui.Stars.StarsIntroActivity$StarGiftSheet"):
            try:
                sheet_class = find_class(name) if find_class else None
                if sheet_class is None:
                    from java.lang import Class as JavaClass
                    sheet_class = JavaClass.forName(name)
                if sheet_class is not None:
                    break
            except Exception:
                sheet_class = None
        if sheet_class is None:
            self.log("gift sheet hooks: класс шита не найден")
            return

        plugin = self

        class _SetHook(MethodHook):
            def after_hooked_method(self, param):
                try:
                    sheet = getattr(param, "thisObject", None)
                    if sheet is None:
                        return
                    # шит достраивает вёрстку уже после set() — цепляемся несколько раз
                    for delay in (120, 380, 900):
                        run_on_ui_thread(lambda s=sheet: plugin._wire_percent_taps(s), delay)
                except Exception:
                    pass

        refs = []
        try:
            for method in sheet_class.getDeclaredMethods():
                try:
                    if str(method.getName()) != "set":
                        continue
                    method.setAccessible(True)
                    ref = self.hook_method(method, _SetHook())
                    if ref is not None:
                        refs.append(ref)
                except Exception:
                    continue
        except Exception as error:
            self.log("gift sheet hooks: " + repr(error))
        self._sheet_hook_refs = refs
        self.log("gift sheet hooks: %d" % len(refs))

    def _sheet_root_view(self, sheet):
        for getter in ("getContainerView", "getWindowView", "getContentView"):
            try:
                view = getattr(sheet, getter)()
                if view is not None:
                    return view
            except Exception:
                continue
        for field in ("containerView", "windowView", "container"):
            view = self._jfield(sheet, field)
            if view is not None:
                return view
        return None

    def _wire_percent_taps(self, sheet):
        """Делает проценты в таблице характеристик кликабельными."""
        if not self.get_setting("percent_opens_catalog", True):
            return
        root = self._sheet_root_view(sheet)
        if root is None:
            return
        found = []
        try:
            self._collect_percent_views(root, found)
        except Exception as error:
            self.log("percent scan: " + repr(error))
            return
        for view, kind in found:
            try:
                if bool(getattr(view, "_cnft_wired", False)):
                    continue
            except Exception:
                pass
            try:
                view.setClickable(True)
                view.setOnClickListener(self._click(lambda v, k=kind: self._open_from_percent(k)))
                try:
                    view._cnft_wired = True
                except Exception:
                    pass
            except Exception:
                continue
        if found:
            self.log("percent taps wired: %d" % len(found))

    _PERCENT_RE = re.compile(r"^\s*\d+([.,]\d+)?\s*%\s*$")
    _ROW_KINDS = (
        ("model", ("model", "модель")),
        ("pattern", ("symbol", "символ", "узор", "pattern")),
        ("backdrop", ("backdrop", "фон")),
    )

    def _collect_percent_views(self, view, out, depth=0):
        if view is None or depth > 14:
            return
        text = None
        try:
            if hasattr(view, "getText"):
                text = str(view.getText() or "")
        except Exception:
            text = None
        if text and self._PERCENT_RE.match(text):
            out.append((view, self._row_kind(view)))
            return
        try:
            count = int(view.getChildCount())
        except Exception:
            return
        for index in range(count):
            try:
                self._collect_percent_views(view.getChildAt(index), out, depth + 1)
            except Exception:
                continue

    def _row_kind(self, view):
        """По соседним подписям в строке понимаем, какая это характеристика."""
        try:
            parent = view.getParent()
        except Exception:
            parent = None
        for _ in range(3):
            if parent is None:
                break
            labels = []
            try:
                self._collect_texts(parent, labels)
            except Exception:
                labels = []
            joined = " ".join(labels).lower()
            for kind, words in self._ROW_KINDS:
                for word in words:
                    if word in joined:
                        return kind
            try:
                parent = parent.getParent()
            except Exception:
                break
        return "model"

    def _collect_texts(self, view, out, depth=0):
        if view is None or depth > 4 or len(out) > 24:
            return
        try:
            if hasattr(view, "getText"):
                value = str(view.getText() or "")
                if value:
                    out.append(value)
                    return          # пустой текст — это контейнер, идём глубже
        except Exception:
            pass
        try:
            count = int(view.getChildCount())
        except Exception:
            return
        for index in range(count):
            try:
                self._collect_texts(view.getChildAt(index), out, depth + 1)
            except Exception:
                continue

    def _open_from_percent(self, kind):
        self._start_tab = kind if kind in ("model", "pattern", "backdrop") else "model"
        self._open_constructor()

    # ==================================================================
    # настройки
    # ==================================================================

    # --- совместимость с ui.settings разных SDK --------------------------

    def _ui(self, component, **kwargs):
        """Создать элемент настроек, отбрасывая параметры, которых нет в старом SDK."""
        if component is None:
            return None
        optional = ("create_sub_fragment", "link_alias", "on_long_click", "accent",
                    "red", "icon", "subtext", "on_change", "on_click", "default")
        attempt = dict(kwargs)
        while True:
            try:
                return component(**attempt)
            except Exception:
                dropped = None
                for name in optional:
                    if name in attempt:
                        dropped = name
                        break
                if dropped is None:
                    return None
                attempt.pop(dropped, None)

    def _supports_sub_pages(self):
        cached = getattr(self, "_sub_pages_ok", None)
        if cached is not None:
            return cached
        ok = False
        if Text is not None:
            try:
                Text(text="probe", create_sub_fragment=lambda: [])
                ok = True
            except Exception:
                ok = False
        self._sub_pages_ok = ok
        return ok

    def _row(self, text, subtext=None, icon=None, on_click=None, accent=False, red=False):
        item = self._ui(Text, text=text, subtext=subtext, icon=icon, accent=accent, red=red,
                        on_click=(lambda view: on_click()) if on_click else None)
        return item

    def _text_field(self, key, label, default="", subtext=None, icon=None, numeric=False):
        """Input, а если его нет в SDK — строка, открывающая диалог ввода."""
        item = self._ui(Input, key=key, text=label, default=default, subtext=subtext, icon=icon)
        if item is not None:
            return item
        current = str(self.get_setting(key, default) or "")

        def _open():
            self._input_dialog(label, current, lambda value: self.set_setting(
                key, value.strip(), reload_settings=True), numeric=numeric)

        return self._row(label, subtext=current or subtext, icon=icon, on_click=_open)

    def _toggle(self, key, label, default, subtext=None, icon=None):
        """Switch, а если его нет — строка-переключатель с текущим состоянием."""
        item = self._ui(Switch, key=key, text=label, default=default, subtext=subtext, icon=icon)
        if item is not None:
            return item
        value = bool(self.get_setting(key, default))

        def _flip():
            self.set_setting(key, not bool(self.get_setting(key, default)), reload_settings=True)

        return self._row("%s: %s" % (label, "вкл" if value else "выкл"),
                         subtext=subtext, icon=icon, on_click=_flip)

    def _divider(self, text=None):
        return self._ui(Divider, text=text) if text else self._ui(Divider)

    def _header(self, text):
        return self._ui(Header, text=text)

    @staticmethod
    def _clean(items):
        return [item for item in items if item is not None]

    # --- сами страницы ---------------------------------------------------

    def create_settings(self):
        if self._supports_sub_pages():
            entry = self._ui(Text, text="Custom NFT", subtext=self._summary(),
                             icon="msg_photo_settings",
                             create_sub_fragment=self._custom_nft_tab)
            if entry is not None:
                return self._clean([
                    self._header("Конструктор"),
                    entry,
                    self._divider("Каталог, конструктор, свой градиент и узор, показ в профиле."),
                ])
        # старый SDK без вложенных страниц — показываем всё одной портянкой
        return self._clean([self._header("Custom NFT")] + self._custom_nft_tab())

    def _custom_nft_tab(self):
        items = [
            self._header("Сборка"),
            self._row("Каталог NFT", "Выбрать базовый подарок и открыть конструктор",
                      "msg_premium_liststar", self._open_catalog, accent=True),
            self._row("Конструктор", self._summary(), "msg_photo_paint", self._open_constructor),
            self._row("Предпросмотр NFT", "Показать подарок так, как он выглядит в профиле",
                      "msg_view_file", self._open_preview),
            self._divider(),

            self._header("Название"),
            self._text_field("nft_title", "Название NFT", DEFAULT_TITLE,
                             "Показывается в шапке конструктора", "msg_edit"),
            self._text_field("name_model", "Название модели", "",
                             "Пусто — оригинальное имя", "msg_sticker"),
            self._text_field("name_backdrop", "Название фона", "",
                             "Пусто — оригинальное имя", "msg_colors"),
            self._text_field("name_pattern", "Название узора", "",
                             "Пусто — оригинальное имя", "msg_photo_settings"),
            self._divider(),

            self._header("Свои материалы"),
            self._row("Создать свой фон", "Палитра, пресеты и предпросмотр",
                      "msg_colors", self._edit_custom_backdrop, accent=True),
            self._row("Мои фоны (%d)" % len(self._custom_backdrops()),
                      self._custom_backdrop_summary(), "msg_photo_settings",
                      self._show_backdrops_dialog),
            self._row("Свой узор", self._custom_pattern_summary(),
                      "msg_gallery", self._pick_custom_pattern),
            self._divider("Градиент попадает и в профиль. Узор из стикера или эмодзи — "
                          "тоже: у них есть document. Фото с диска видно только в плагине."),

            self._header("Профиль"),
            self._toggle("show_in_profile", "Показывать в профиле", True,
                         "Подставлять свои NFT в список подарков профиля", "msg_view_file"),
            self._toggle("only_self", "Только в моём профиле", True,
                         "Выключено — видно и на чужих профилях (локально)", "msg_contacts"),
            self._toggle("pin_to_top", "Закреплять в профиле", False,
                         "Флаг pinned_to_top у новых NFT", "msg_pin"),
            self._toggle("native_constructor", "Нативный конструктор", True,
                         "Открывать StarGiftPreviewSheet Telegram, как в eblanNFT. "
                         "Свой узор из фото работает только в своём конструкторе",
                         "msg_photo_settings"),
            self._toggle("force_custom_backdrop", "Всегда свой градиент", False,
                         "Подменять фон своим при сохранении из нативного конструктора",
                         "msg_colors"),
            self._row("Диагностика NFT", "Что лежит в последнем добавленном подарке",
                      "msg_info", self._show_diagnostics),
            self._text_field("nft_num", "Номер экземпляра", "1",
                             "Коллекционный номер: «Название #N»", "msg_info", numeric=True),
            self._row("Добавить в профиль", "Собрать NFT из текущего выбора",
                      "msg_addbot", self._add_to_profile, accent=True),
        ]

        label = "Мои NFT (%d)" % len(self._entries())
        my_nfts = None
        if self._supports_sub_pages():
            my_nfts = self._ui(Text, text=label, subtext="Список добавленных, удаление",
                               icon="msg_list", create_sub_fragment=self._my_nfts_tab)
        if my_nfts is None:
            my_nfts = self._row(label, "Список добавленных, удаление", "msg_list",
                                self._show_my_nfts_dialog)
        items.append(my_nfts)

        items.append(self._divider())
        items.append(self._row("Сбросить выбор", None, "msg_delete", self._reset, red=True))
        return self._clean(items)

    def _entry_label(self, entry):
        return "%s #%s" % (entry.get("title") or DEFAULT_TITLE, entry.get("num") or 1)

    def _entry_subtext(self, entry):
        return "%s · %s · %s" % (entry.get("model_name") or "—",
                                 entry.get("backdrop_name") or "—",
                                 entry.get("pattern_name") or "—")

    def _show_my_nfts_dialog(self):
        """Список добавленных NFT диалогом — для SDK без вложенных страниц."""
        entries = self._entries()
        if not entries:
            self._toast("Пока пусто — собери NFT и добавь в профиль")
            return
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            self._toast("; ".join(self._entry_label(e) for e in entries))
            return
        names = ["%s — %s" % (self._entry_label(e), self._entry_subtext(e)) for e in entries]

        def _chosen(dialog, which):
            try:
                uid = entries[which].get("uid")
            except Exception:
                return
            try:
                dialog.dismiss()
            except Exception:
                pass
            self._confirm_remove(uid)

        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title("Мои NFT — нажми, чтобы удалить")
            builder.set_items(names, _chosen)
            builder.set_negative_button("Закрыть", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception as error:
            self._toast("список: " + repr(error)[:120])

    def _my_nfts_tab(self):
        entries = self._entries()
        items = [self._header("Добавленные NFT")]
        if not entries:
            items.append(self._row("Пока пусто", "Собери NFT и нажми «Добавить в профиль»",
                                   "msg_info"))
            return self._clean(items)
        for entry in entries:
            uid = entry.get("uid")
            items.append(self._row(
                self._entry_label(entry),
                self._entry_subtext(entry) + " — нажми, чтобы удалить",
                "msg_photo_settings",
                lambda u=uid: self._confirm_remove(u),
            ))
        items.append(self._divider())
        items.append(self._row("Удалить все", None, "msg_delete", self._remove_all, red=True))
        return self._clean(items)

    # ==================================================================
    # состояние
    # ==================================================================

    def _selection(self):
        try:
            raw = self.get_setting("selection_json", "")
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    def _save_selection(self, sel):
        try:
            self.set_setting("selection_json", json.dumps(sel), reload_settings=True)
        except Exception as error:
            self._toast("не сохранилось: " + repr(error)[:120])

    def _title(self):
        return str(self.get_setting("nft_title", DEFAULT_TITLE) or DEFAULT_TITLE)

    def _custom_name(self, kind):
        return str(self.get_setting(NAME_KEYS[kind], "") or "").strip()

    def _display_name(self, kind, obj=None, stored=None):
        custom = self._custom_name(kind)
        if custom:
            return custom
        name = self._raw_name(obj)
        if name:
            return name
        if stored:
            return str(stored.get("name") or "—")
        return "—"

    def _summary(self):
        sel = self._selection()
        if not sel:
            return "Ничего не выбрано — открой каталог или конструктор"
        parts = []
        for kind in ("model", "backdrop", "pattern"):
            stored = sel.get(kind)
            if stored:
                parts.append("%s: %s" % (KIND_RU[kind], self._display_name(kind, stored=stored)))
        return " · ".join(parts) if parts else "Ничего не выбрано"

    def _reset(self):
        self.set_setting("selection_json", "", reload_settings=True)
        self._toast("Выбор сброшен")

    # --- свой градиент -------------------------------------------------

    def _custom_backdrops(self):
        """Список сохранённых своих фонов (их может быть сколько угодно)."""
        try:
            raw = self.get_setting("custom_backdrops_json", "")
            data = json.loads(raw) if raw else []
            items = [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []
        except Exception:
            items = []
        if items:
            return items
        # миграция с одиночного фона из прошлых версий
        legacy = None
        try:
            raw = self.get_setting("custom_backdrop_json", "")
            legacy = json.loads(raw) if raw else None
        except Exception:
            legacy = None
        if isinstance(legacy, dict):
            legacy = dict(legacy)
            legacy.setdefault("id", "cb_legacy")
            self._save_custom_backdrops([legacy], reload_settings=False)
            return [legacy]
        return []

    def _save_custom_backdrops(self, items, reload_settings=True):
        try:
            self.set_setting("custom_backdrops_json", json.dumps(items),
                             reload_settings=reload_settings)
        except Exception as error:
            self._toast("фоны не сохранились: " + repr(error)[:110])

    def _custom_backdrop(self):
        """Последний сохранённый фон — для совместимости со старым кодом."""
        items = self._custom_backdrops()
        return items[-1] if items else None

    def _custom_backdrop_summary(self):
        items = self._custom_backdrops()
        if not items:
            return "Пока нет — «Создать свой фон» во вкладке Backgrounds"
        names = ", ".join(str(d.get("name") or "фон") for d in items[:3])
        return "%d шт.: %s%s" % (len(items), names, "…" if len(items) > 3 else "")

    def _custom_pattern(self):
        try:
            raw = self.get_setting("custom_pattern_json", "")
            data = json.loads(raw) if raw else None
            if isinstance(data, dict) and (data.get("path") or data.get("doc_id")):
                return data
        except Exception:
            pass
        return None

    def _custom_pattern_summary(self):
        data = self._custom_pattern()
        if not data:
            return "Не задан — стикер, эмодзи или фото"
        if data.get("doc_id"):
            return "Стикер из «%s» — виден и в профиле" % str(data.get("name") or "набора")
        return os.path.basename(str(data.get("path") or "")) + " — только в плагине"

    # ==================================================================
    # хранилище добавленных NFT
    # ==================================================================

    def _entries(self):
        try:
            raw = self.get_setting("my_nfts_json", "")
            data = json.loads(raw) if raw else []
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_entries(self, entries, reload_settings=True):
        try:
            self.set_setting("my_nfts_json", json.dumps(entries), reload_settings=reload_settings)
        except Exception as error:
            self._toast("не сохранилось: " + repr(error)[:120])

    def _confirm_remove(self, uid):
        try:
            uid = int(uid or 0)
        except Exception:
            uid = 0
        entries = [e for e in self._entries() if int(e.get("uid") or 0) != uid]
        self._save_entries(entries)
        self._saved_cache.pop(uid, None)
        self._remove_live(uid)
        self._notify_profile()
        self._toast("NFT удалён из профиля")

    def _remove_all(self):
        for entry in self._entries():
            try:
                self._remove_live(int(entry.get("uid") or 0))
            except Exception:
                continue
        self._save_entries([])
        self._saved_cache = {}
        self._notify_profile()
        self._toast("Все NFT удалены")

    # ==================================================================
    # источник данных: каталог и атрибуты
    # ==================================================================

    def _stars_controller(self):
        try:
            from org.telegram.messenger import UserConfig
            return jclass("org.telegram.ui.Stars.StarsController").getInstance(
                UserConfig.selectedAccount)
        except Exception:
            return None

    def _catalog_list(self):
        try:
            controller = self._stars_controller()
            if controller is None:
                return []
            for field in controller.getClass().getDeclaredFields():
                try:
                    field.setAccessible(True)
                    value = field.get(controller)
                except Exception:
                    continue
                if value is None:
                    continue
                try:
                    if "ArrayList" not in str(value.getClass().getName()):
                        continue
                    size = int(value.size())
                    if size <= 0:
                        continue
                    first = str(value.get(0).getClass().getName()).lower()
                    if "stargift" in first and "saved" not in first:
                        return [value.get(i) for i in range(size)]
                except Exception:
                    continue
        except Exception:
            pass
        return []

    def _is_upgradable(self, gift):
        try:
            if int(getattr(gift, "upgrade_stars", 0) or 0) > 0:
                return True
        except Exception:
            pass
        try:
            return "unique" in str(gift.getClass().getName()).lower()
        except Exception:
            return False

    def _catalog_items(self):
        gifts = [g for g in self._catalog_list() if self._is_upgradable(g)]
        try:
            return sorted(gifts, key=lambda g: -int(getattr(g, "stars", 0) or 0))
        except Exception:
            return gifts

    def _base_gift_id(self):
        try:
            saved = int(self.get_setting("base_gift_id", 0) or 0)
        except Exception:
            saved = 0
        if saved > 0:
            return saved
        for gift in self._catalog_items():
            try:
                gid = int(getattr(gift, "id", 0) or 0)
            except Exception:
                gid = 0
            if gid > 0:
                self.set_setting("base_gift_id", gid)
                return gid
        return 0

    def _fetch_attrs(self, gift_id, on_attrs):
        try:
            if RequestDelegate is None or get_connections_manager is None or jclass is None:
                on_attrs([], [], [])
                return
            request = jclass("org.telegram.tgnet.tl.TL_stars$getStarGiftUpgradeAttributes")()
            try:
                request.gift_id = int(gift_id)
            except Exception:
                pass

            plugin = self

            class _Delegate(dynamic_proxy(RequestDelegate)):
                def run(self2, response, error):
                    models, patterns, backdrops = [], [], []
                    try:
                        attrs = getattr(response, "attributes", None) if response is not None else None
                        plugin._raw_attrs = attrs
                        if attrs is not None:
                            for i in range(int(attrs.size())):
                                attr = attrs.get(i)
                                if attr is None:
                                    continue
                                cls = str(attr.getClass().getSimpleName()).lower()
                                if "model" in cls:
                                    models.append(attr)
                                elif "backdrop" in cls:
                                    backdrops.append(attr)
                                elif "pattern" in cls or "symbol" in cls:
                                    patterns.append(attr)
                    except Exception:
                        pass
                    try:
                        run_on_ui_thread(lambda: on_attrs(models, patterns, backdrops))
                    except Exception:
                        on_attrs(models, patterns, backdrops)

            get_connections_manager().sendRequest(request, _Delegate())
        except Exception as error:
            self._toast("атрибуты: " + repr(error)[:120])
            on_attrs([], [], [])

    def _load_attrs(self, on_ready, gift_id=0):
        gift_id = int(gift_id or 0) or self._base_gift_id()
        if gift_id <= 0:
            self._toast("Каталог пуст — открой «Подарки» в Telegram и повтори")
            return
        self._toast("Загружаю характеристики…")

        def _on(models, patterns, backdrops):
            try:
                if not (models or patterns or backdrops):
                    self._toast("Характеристики не пришли")
                    return
                on_ready(models, patterns, backdrops)
            except Exception as error:
                self._toast("ошибка: " + repr(error)[:120])
                self.log("load_attrs: " + repr(error))

        self._fetch_attrs(gift_id, _on)

    # ==================================================================
    # каталог NFT
    # ==================================================================

    def _resale_fragment_class(self):
        name = "org.telegram.ui.Gifts.ResaleGiftsFragment"
        try:
            if find_class is not None:
                fragment_class = find_class(name)
                if fragment_class is not None:
                    return fragment_class
        except Exception:
            pass
        try:
            from java.lang import Class as JavaClass
            return JavaClass.forName(name)
        except Exception:
            return None

    def _install_catalog_hooks(self):
        """Ставим лениво: методы фрагмента каталога зовутся, только пока он открыт."""
        if getattr(self, "_catalog_hooks_done", False):
            return True
        if MethodHook is None or _CatalogFillHook is None or getattr(self, "hook_method", None) is None:
            self.log("catalog hooks: MethodHook недоступен")
            return False
        fragment_class = self._resale_fragment_class()
        if fragment_class is None:
            self.log("catalog hooks: ResaleGiftsFragment не найден")
            return False
        hooks = {"updateList": _CatalogUpdateHook, "fillItems": _CatalogFillHook,
                 "onItemClick": _CatalogClickHook}
        refs = []
        try:
            for method in fragment_class.getDeclaredMethods():
                try:
                    hook = hooks.get(str(method.getName()))
                    if hook is None:
                        continue
                    method.setAccessible(True)
                    ref = self.hook_method(method, hook(self))
                    if ref is not None:
                        refs.append(ref)
                except Exception:
                    continue
        except Exception as error:
            self.log("catalog hooks: " + repr(error))
            return False
        if not refs:
            self.log("catalog hooks: методы не найдены")
            return False
        self._catalog_hook_refs = refs
        self._catalog_hooks_done = True
        self.log("catalog hooks: %d" % len(refs))
        return True

    def _unsell(self, gift):
        """Снимаем ленту «продан» с ячейки каталога — она тут не по делу."""
        try:
            self._jset(gift, "sold_out", False)
        except Exception:
            pass
        total = self._to_int(getattr(gift, "availability_total", 0), 0)
        if self._to_int(getattr(gift, "availability_remains", 0), 0) <= 0:
            self._jset(gift, "availability_remains", total if total > 0 else 1)

    def _open_native_catalog(self):
        if jclass is None or get_last_fragment is None:
            return False
        if not self.get_setting("native_catalog", True):
            return False
        if not self._install_catalog_hooks():
            return False
        try:
            self._close_catalog()
            self._catalog_ctrl = None
            _NativeCatalog(self).show()
            return True
        except Exception as error:
            self.log("native catalog: " + repr(error))
            self._catalog_ctrl = None
            return False

    def _open_catalog(self):
        """Каталог NFT: сначала настоящий экран Telegram (как «Мои подарки → + →
        NFT подарок» в eblanNFT), и только если он не поднялся — свой BottomSheet."""
        if self._open_native_catalog():
            return
        if BottomSheet is None:
            self._toast("UI недоступен")
            return
        gifts = self._catalog_items()
        if not gifts:
            try:
                controller = self._stars_controller()
                if controller is not None:
                    controller.loadStarGifts()
            except Exception:
                pass
            self._toast("Загружаю каталог подарков…")
            try:
                run_on_ui_thread(self._open_catalog_retry, 1800)
            except Exception:
                pass
            return
        self._show_catalog(gifts)

    def _open_catalog_retry(self):
        gifts = self._catalog_items()
        if not gifts:
            self._toast("Каталог пуст — открой раздел «Подарки» и попробуй снова")
            return
        self._show_catalog(gifts)

    def _star_balance(self):
        try:
            controller = self._stars_controller()
            balance = getattr(controller, "balance", None)
            if balance is None:
                return "0"
            amount = getattr(balance, "amount", None)
            return str(int(amount if amount is not None else balance))
        except Exception:
            return "0"

    def _show_catalog(self, gifts):
        ctx = self._context()
        if ctx is None:
            return
        try:
            root = LinearLayout(ctx)
            root.setOrientation(LinearLayout.VERTICAL)

            # шапка: «Каталог NFT / N NFT» слева, баланс звёзд справа
            head = FrameLayout(ctx)
            head.setPadding(AndroidUtilities.dp(16), AndroidUtilities.dp(14),
                            AndroidUtilities.dp(16), AndroidUtilities.dp(12))
            titles = LinearLayout(ctx)
            titles.setOrientation(LinearLayout.VERTICAL)
            title = TextView(ctx)
            title.setText("Каталог NFT")
            title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 21)
            title.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
            try:
                title.setTypeface(AndroidUtilities.bold())
            except Exception:
                pass
            titles.addView(title, LinearLayout.LayoutParams(-2, -2))
            count = TextView(ctx)
            count.setText("%d NFT" % len(gifts))
            count.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
            count.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
            titles.addView(count, LinearLayout.LayoutParams(-2, -2))
            head.addView(titles, FrameLayout.LayoutParams(-2, -2, Gravity.LEFT | Gravity.CENTER_VERTICAL))

            balance_box = LinearLayout(ctx)
            balance_box.setOrientation(LinearLayout.VERTICAL)
            balance_box.setGravity(Gravity.RIGHT)
            balance_label = TextView(ctx)
            balance_label.setText("Balance")
            balance_label.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
            balance_label.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
            balance_box.addView(balance_label, LinearLayout.LayoutParams(-2, -2))
            balance_value = TextView(ctx)
            balance_value.setText("⭐ " + self._star_balance())
            balance_value.setGravity(Gravity.RIGHT)
            balance_value.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
            balance_value.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
            balance_box.addView(balance_value, LinearLayout.LayoutParams(-2, -2))
            head.addView(balance_box, FrameLayout.LayoutParams(-2, -2, Gravity.RIGHT | Gravity.CENTER_VERTICAL))
            root.addView(head, LinearLayout.LayoutParams(-1, -2))

            scroll = ScrollView(ctx)
            grid = LinearLayout(ctx)
            grid.setOrientation(LinearLayout.VERTICAL)
            pad = AndroidUtilities.dp(10)
            grid.setPadding(pad, 0, pad, AndroidUtilities.dp(20))
            row = None
            for index, gift in enumerate(gifts):
                if index % 3 == 0:
                    row = LinearLayout(ctx)
                    row.setOrientation(LinearLayout.HORIZONTAL)
                    rlp = LinearLayout.LayoutParams(-1, -2)
                    rlp.topMargin = AndroidUtilities.dp(8)
                    grid.addView(row, rlp)
                cell = self._catalog_cell(ctx, gift)
                clp = LinearLayout.LayoutParams(0, -2, 1.0)
                clp.rightMargin = AndroidUtilities.dp(8) if (index % 3 != 2) else 0
                row.addView(cell, clp)
            scroll.addView(grid)
            root.addView(scroll, LinearLayout.LayoutParams(-1, AndroidUtilities.dp(560)))

            builder = BottomSheet.Builder(ctx)
            builder.setCustomView(root)
            self._catalog_sheet = builder.create()
            self._show_sheet_animated(self._catalog_sheet, root)
        except Exception as error:
            self._toast("каталог: " + repr(error)[:140])
            self.log("catalog: " + repr(error))

    def _catalog_cell(self, ctx, gift):
        """Ячейка каталога: стикер, лента «limited», пилюля с ценой."""
        cell = FrameLayout(ctx)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(16))
        background.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
        cell.setBackground(self._ripple_bg(background,
                                           Theme.getColor(Theme.key_featuredStickers_addButton)))

        column = LinearLayout(ctx)
        column.setOrientation(LinearLayout.VERTICAL)
        column.setGravity(Gravity.CENTER_HORIZONTAL)
        column.setPadding(AndroidUtilities.dp(6), AndroidUtilities.dp(14),
                          AndroidUtilities.dp(6), AndroidUtilities.dp(12))

        thumb = FrameLayout(ctx)
        document = getattr(gift, "sticker", None) or getattr(gift, "document", None)
        self._add_doc(ctx, thumb, document, AndroidUtilities.dp(84))
        column.addView(thumb, LinearLayout.LayoutParams(
            AndroidUtilities.dp(88), AndroidUtilities.dp(88), Gravity.CENTER_HORIZONTAL))

        try:
            stars = int(getattr(gift, "stars", 0) or 0)
        except Exception:
            stars = 0
        price = TextView(ctx)
        price.setText("⭐ %s" % ("{:,}".format(stars) if stars else "—"))
        price.setGravity(Gravity.CENTER)
        price.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
        price.setTextColor(self._col(0xFFFFD98A))
        price_bg = GradientDrawable()
        price_bg.setCornerRadius(AndroidUtilities.dp(14))
        price_bg.setColor(self._col(0x33FFC864))
        price.setBackground(price_bg)
        price.setPadding(AndroidUtilities.dp(12), AndroidUtilities.dp(5),
                         AndroidUtilities.dp(12), AndroidUtilities.dp(5))
        plp = LinearLayout.LayoutParams(-2, -2)
        plp.topMargin = AndroidUtilities.dp(10)
        plp.gravity = Gravity.CENTER_HORIZONTAL
        column.addView(price, plp)
        cell.addView(column, FrameLayout.LayoutParams(-1, -2))

        # диагональная лента в правом верхнем углу
        try:
            limited = bool(getattr(gift, "limited", False)) or \
                int(getattr(gift, "availability_total", 0) or 0) > 0
        except Exception:
            limited = False
        if limited:
            ribbon = TextView(ctx)
            ribbon.setText("limited")
            ribbon.setGravity(Gravity.CENTER)
            ribbon.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11)
            ribbon.setTextColor(self._argb_signed(0xFFFFFF))
            ribbon_bg = GradientDrawable()
            ribbon_bg.setColor(self._col(0xFF3E7BB8))
            ribbon.setBackground(ribbon_bg)
            ribbon.setPadding(AndroidUtilities.dp(18), AndroidUtilities.dp(2),
                              AndroidUtilities.dp(18), AndroidUtilities.dp(2))
            try:
                ribbon.setRotation(45.0)
            except Exception:
                pass
            rlp = FrameLayout.LayoutParams(-2, -2, Gravity.RIGHT | Gravity.TOP)
            rlp.rightMargin = AndroidUtilities.dp(-14)
            rlp.topMargin = AndroidUtilities.dp(10)
            cell.addView(ribbon, rlp)

        cell.setOnClickListener(self._click(lambda v: self._pick_base_gift(gift)))
        return cell

    def _pick_base_gift(self, gift, state=None):
        """Смена базового подарка: перезагружаем его характеристики прямо в экране."""
        try:
            gift_id = int(getattr(gift, "id", 0) or 0)
        except Exception:
            gift_id = 0
        if gift_id <= 0:
            self._toast("У подарка нет id")
            return
        self.set_setting("base_gift_id", gift_id)
        title = str(getattr(gift, "title", "") or "").strip()
        if title and not str(self.get_setting("nft_title", "") or "").strip():
            self.set_setting("nft_title", title)
        if state is None:
            # из каталога — закрываем его и уходим в конструктор выбранного подарка
            self._close_catalog()
            self._start_tab = "model"
            self._load_attrs(self._open_constructor_with, gift_id)
            return

        state["gift"] = gift

        def _reloaded(models, patterns, backdrops):
            state["pools"]["model"] = models
            state["pools"]["pattern"] = patterns
            state["pools"]["backdrop"] = backdrops
            state["model"] = models[0] if models else None
            state["pattern"] = patterns[0] if patterns else None
            if not isinstance(state.get("backdrop"), dict):
                state["backdrop"] = backdrops[0] if backdrops else None
            state["tab"] = "model"
            refresh = state.get("refresh")
            if refresh:
                refresh()
            switch = state.get("switch_tab")
            if switch:
                switch("model")

        self._load_attrs(_reloaded, gift_id)

    # ==================================================================
    # конструктор (шапка-карточка + сетка + плавающие табы)
    # ==================================================================

    def _open_constructor(self):
        if BottomSheet is None:
            self._toast("UI недоступен")
            return
        self._load_attrs(self._open_constructor_with)

    def _open_constructor_with(self, models, patterns, backdrops):
        """Сначала пробуем нативный конструктор Telegram, иначе — свой."""
        if self.get_setting("native_constructor", True):
            raw = getattr(self, "_raw_attrs", None)
            if raw is not None and self._show_native_constructor(raw, models, patterns, backdrops):
                return
        self._show_constructor(models, patterns, backdrops)

    # ---- нативный StarGiftPreviewSheet (порт из eblanNFT) ----------------

    def _show_native_constructor(self, raw, models, patterns, backdrops):
        if jclass is None:
            return False
        fragment = get_last_fragment()
        activity = fragment.getParentActivity() if fragment else None
        if activity is None:
            return False
        try:
            Sheet = jclass("org.telegram.ui.Stars.StarGiftPreviewSheet")
        except Exception as error:
            self.log("native ctor: нет StarGiftPreviewSheet — " + repr(error)[:90])
            return False
        try:
            from org.telegram.messenger import UserConfig
            account = UserConfig.selectedAccount
            try:
                resources = fragment.getResourceProvider()
            except Exception:
                resources = None

            # свои фоны и кнопку «Создать» подмешиваем в список атрибутов —
            # нативная сетка отрисует их как обычные квадраты фонов
            attrs = self._augment_attrs(raw, backdrops)

            sheet = Sheet(activity, resources, account, str(self._title()), attrs, False)
            self._native_sheet = sheet
            self._native_gen = getattr(self, "_native_gen", 0) + 1
            self._last_native_backdrop = None
            self._native_marks = {}
            sheet.show()
            self._kill_sheet_anim(sheet)

            seed = (self._restore(models, "model") or (models[0] if models else None),
                    self._restore(patterns, "pattern") or (patterns[0] if patterns else None),
                    self._restore(backdrops, "backdrop") or (backdrops[0] if backdrops else None))
            # свой градиент нативный шит не покажет — он рисует только серверные фоны
            if isinstance(seed[2], dict):
                seed = (seed[0], seed[1], backdrops[0] if backdrops else None)
            if isinstance(seed[1], dict):
                seed = (seed[0], patterns[0] if patterns else None, seed[2])

            # кнопку play в шапке превращаем в «сохранить»
            try:
                button = self._jfield(sheet, "headerPlay")
                if button is not None:
                    try:
                        from org.telegram.messenger import R as TgR
                        icon = int(getattr(TgR.drawable, "msg_send", 0) or 0) or \
                            int(getattr(TgR.drawable, "ic_ab_done", 0) or 0)
                        if icon:
                            button.setImageResource(icon)
                    except Exception:
                        pass
                    button.setOnClickListener(self._click(
                        lambda v: self._save_from_native(sheet, backdrops)))
            except Exception as error:
                self.log("native ctor button: " + repr(error)[:90])

            run_on_ui_thread(lambda: self._seed_sheet(sheet, seed), 60)
            gen = self._native_gen
            run_on_ui_thread(lambda: self._watch_native_selection(sheet, gen), 500)
            self._toast("Кнопка ▶ в шапке — сохранить NFT")
            return True
        except Exception as error:
            self.log("native ctor: " + repr(error))
            self._toast("Нативный конструктор недоступен, открываю свой")
            return False

    def _custom_backdrop_id(self, item_id):
        """Свой backdrop_id для клона: у донора он один на всех, и клиент считает
        все мои фоны одним и тем же — подсвечивает и рисует чужой."""
        digits = "".join(ch for ch in str(item_id or "") if ch.isdigit())
        return CUSTOM_BACKDROP_ID_BASE + (int(digits) if digits else 0)

    def _make_backdrop_attr(self, donor, name, center, edge, pattern_color,
                            rarity=10, backdrop_id=0):
        """TL-атрибут фона с моими цветами — нативная сетка рисует его как свой."""
        clone = self._clone_attr(donor, "")
        if clone is None:
            return None
        self._jset(clone, "name", str(name))
        self._jset(clone, "center_color", self._col(0xFF000000 | (int(center) & 0xFFFFFF)))
        self._jset(clone, "edge_color", self._col(0xFF000000 | (int(edge) & 0xFFFFFF)))
        self._jset(clone, "pattern_color", self._col(0xFF000000 | (int(pattern_color) & 0xFFFFFF)))
        self._jset(clone, "text_color", self._col(0xFF000000 | (int(pattern_color) & 0xFFFFFF)))
        self._jset(clone, "rarity_permille", int(rarity))
        if backdrop_id:
            for field in ("backdrop_id", "backdropId"):
                if self._jset(clone, field, int(backdrop_id)):
                    break
        return clone

    def _match_custom_backdrop(self, attr):
        """Свой фон, вернувшийся из нативной сетки клоном, — снова наш dict.
        Иначе он сохранится как TL-атрибут, которого нет в списке от сервера,
        и при следующем открытии фон просто пропадёт."""
        if attr is None or isinstance(attr, dict):
            return None
        wanted = 0
        for field in ("backdrop_id", "backdropId"):
            wanted = self._to_int(self._jfield(attr, field), 0)
            if wanted:
                break
        name = self._raw_name(attr)
        for item in self._custom_backdrops():
            same_id = wanted and wanted == self._custom_backdrop_id(item.get("id"))
            same_name = name and name == str(item.get("name") or "")
            if same_id or same_name:
                option = dict(item)
                option["custom"] = "backdrop"
                return option
        return None

    def _custom_pattern_attrs(self, raw):
        """Свой узор-стикер как настоящий атрибут — нативная сетка покажет его
        рядом с обычными узорами. Фото с диска сюда не годится: нет документа."""
        data = self._custom_pattern()
        if not data or not data.get("doc_id"):
            return []
        donors = []
        try:
            for index in range(int(raw.size())):
                item = raw.get(index)
                if self._kind_of(item) == "pattern":
                    donors.append(item)
                    break
        except Exception:
            return []
        attr = self._pattern_attr(data, donors)
        return [attr] if attr is not None else []

    def _match_custom_pattern(self, attr):
        """Свой узор, вернувшийся из сетки клоном, — снова наш dict."""
        if attr is None or isinstance(attr, dict):
            return None
        data = self._custom_pattern()
        wanted = self._to_int(data.get("doc_id"), 0) if data else 0
        if not wanted:
            return None
        doc_id = 0
        for field in ("document_id", "documentId"):
            doc_id = self._to_int(self._jfield(attr, field), 0)
            if doc_id:
                break
        if not doc_id:
            doc_id = self._doc_id_of(self._document_of(attr))
        if doc_id != wanted:
            return None
        option = dict(data)
        option["custom"] = "pattern"
        return option

    def _augment_attrs(self, raw, backdrops):
        """Новый список атрибутов: кнопка «Создать свой фон» и мои фоны — первыми
        среди фонов, чтобы в сетке Backdrops они стояли в начале."""
        donor = backdrops[0] if backdrops else None
        if donor is None or jclass is None:
            return raw
        try:
            extra = []
            create = self._make_backdrop_attr(donor, CREATE_BG_NAME, 0x2E2E2E, 0x121212,
                                              0xFFFFFF, rarity=0,
                                              backdrop_id=CUSTOM_BACKDROP_ID_BASE)
            if create is not None:
                extra.append(create)
            for item in self._custom_backdrops():
                attr = self._make_backdrop_attr(
                    donor, item.get("name") or "Мой фон",
                    int(item.get("center") or 0), int(item.get("edge") or 0),
                    int(item.get("pattern_color") or 0xFFFFFF),
                    backdrop_id=self._custom_backdrop_id(item.get("id")))
                if attr is not None:
                    extra.append(attr)
            patterns = self._custom_pattern_attrs(raw)
            if not extra and not patterns:
                return raw

            ArrayList = jclass("java.util.ArrayList")
            merged = ArrayList()
            inserted = False
            pattern_done = not patterns
            size = int(raw.size())
            for index in range(size):
                item = raw.get(index)
                kind = self._kind_of(item)
                if not inserted and kind == "backdrop":
                    for attr in extra:
                        merged.add(attr)
                    inserted = True
                if not pattern_done and kind == "pattern":
                    for attr in patterns:
                        merged.add(attr)
                    pattern_done = True
                merged.add(item)
            if not inserted:
                for attr in extra:
                    merged.add(attr)
            if not pattern_done:
                for attr in patterns:
                    merged.add(attr)
            self.log("attrs augmented: +%d фон, +%d узор" % (len(extra), len(patterns)))
            return merged
        except Exception as error:
            self.log("augment attrs: " + repr(error))
            return raw

    def _watch_native_selection(self, sheet, gen):
        """Следим за выбором в нативном шите: тап по «Создать свой фон» открывает палитру."""
        if gen != getattr(self, "_native_gen", 0) or getattr(self, "_native_sheet", None) is not sheet:
            return
        try:
            if hasattr(sheet, "isShowing") and not bool(sheet.isShowing()):
                self._native_sheet = None
                return
        except Exception:
            pass
        try:
            model, pattern, backdrop = self._read_sheet_attrs(sheet)
            if self._raw_name(backdrop) == CREATE_BG_NAME:
                previous = getattr(self, "_last_native_backdrop", None)
                self._seed_sheet(sheet, (model, pattern, previous))
                self._edit_custom_backdrop(native=True)
            else:
                if backdrop is not None:
                    self._last_native_backdrop = backdrop
                # выбор записываем на лету: раньше он сохранялся только при
                # добавлении в профиль, и до тех пор «фон не выбирался»
                self._store_native_selection(model, pattern, backdrop)
        except Exception as error:
            self.log("watch selection: " + repr(error))
        run_on_ui_thread(lambda: self._watch_native_selection(sheet, gen), 400)

    def _store_native_selection(self, model, pattern, backdrop):
        """Сохраняем то, что выбрано в нативном шите, как только оно изменилось."""
        marks = dict(getattr(self, "_native_marks", None) or {})
        picked = {}
        for kind, obj in (("model", model), ("pattern", pattern), ("backdrop", backdrop)):
            if obj is None:
                continue
            mark = str(self._attr_id(obj))
            if marks.get(kind) == mark:
                continue
            marks[kind] = mark
            picked[kind] = obj
        if not picked:
            return
        self._native_marks = marks
        self._store_state(picked)

    def _seed_sheet(self, sheet, seed):
        """Предвыбор модели/узора/фона в нативном шите."""
        if sheet is None:
            return
        model, pattern, backdrop = seed if seed else (None, None, None)
        if model is None and pattern is None and backdrop is None:
            return
        try:
            Attributes = jclass("org.telegram.ui.Stars.StarGiftPreviewSheet$Attributes")
            attrs_obj = Attributes(backdrop, pattern, model)
        except Exception as error:
            self.log("seed attrs: " + repr(error)[:90])
            return
        self._jset(sheet, "selectedAttributes", attrs_obj)
        try:
            top = self._jfield(sheet, "topView")
            if top is not None:
                try:
                    top.setPreviewAttributes(attrs_obj)
                except Exception:
                    pass
                try:
                    ArrayList = jclass("java.util.ArrayList")
                    items = ArrayList()
                    for obj in (model, pattern, backdrop):
                        if obj is not None:
                            items.add(obj)
                    top.setPreviewingAttributes(items)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            ModeCls = jclass("org.telegram.ui.Stars.StarGiftPreviewSheet$Mode")
            mode = getattr(ModeCls, "SELECTED", None)
            if mode is None:
                mode = ModeCls.valueOf("SELECTED")
            if mode is not None:
                sheet.setMode(mode)
        except Exception:
            pass
        try:
            sheet.updateHeaderAttributes(False)
        except Exception:
            pass

    def _kill_sheet_anim(self, sheet):
        """Без этого обводка выбранной ячейки мигает при переключении модели."""
        try:
            recycler = self._jfield(sheet, "recyclerListView")
            if recycler is None:
                return
            try:
                animator = recycler.getItemAnimator()
            except Exception:
                animator = None
            if animator is not None:
                for setter in ("setAddDuration", "setRemoveDuration",
                               "setMoveDuration", "setChangeDuration"):
                    try:
                        getattr(animator, setter)(0)
                    except Exception:
                        continue
                try:
                    animator.setSupportsChangeAnimations(False)
                except Exception:
                    pass
            try:
                recycler.setItemAnimator(None)
            except Exception:
                pass
        except Exception:
            pass

    def _read_sheet_attrs(self, sheet):
        """Что сейчас выбрано в нативном шите."""
        model = pattern = backdrop = None
        try:
            attrs = self._jfield(sheet, "selectedAttributes")
            if attrs is not None:
                model = getattr(attrs, "model", None)
                pattern = getattr(attrs, "pattern", None)
                backdrop = getattr(attrs, "backdrop", None)
        except Exception:
            pass
        if model is None and pattern is None and backdrop is None:
            try:
                top = self._jfield(sheet, "topView")
                if top is not None:
                    for getter, slot in (("getUpgradeImageViewAttribute", "model"),
                                         ("getUpgradePatternAttribute", "pattern"),
                                         ("getUpgradeBackdropAttribute", "backdrop")):
                        try:
                            value = getattr(top, getter)()
                        except Exception:
                            value = None
                        if slot == "model":
                            model = value
                        elif slot == "pattern":
                            pattern = value
                        else:
                            backdrop = value
            except Exception:
                pass
        return model, pattern, backdrop

    def _save_from_native(self, sheet, backdrops):
        try:
            model, pattern, backdrop = self._read_sheet_attrs(sheet)
            if model is None and backdrop is None:
                self._toast("Не удалось прочитать выбор из шита")
                return
            state = {"model": model, "pattern": pattern, "backdrop": backdrop}
            if self.get_setting("force_custom_backdrop", False):
                stored = self._selection().get("backdrop") or {}
                option = dict(stored) if stored.get("custom") else self._custom_backdrop_option()
                if option is not None:
                    state["backdrop"] = option
                    self._toast("Фон подменён своим: " + str(option.get("name") or "свой"))
            self._store_state(state)
            try:
                sheet.dismiss()
            except Exception:
                pass
            self._native_sheet = None
            self._open_preview_to_add()
        except Exception as error:
            self._toast("сохранение: " + repr(error)[:130])
            self.log("save_from_native: " + repr(error))

    def _open_preview_to_add(self):
        """Кнопки добавления только сохраняют конфиг, а собирается подарок в
        «Предпросмотр NFT»: там характеристики перечитываются под текущий базовый
        подарок, и в профиль уезжает ровно то, что показано на карточке."""
        self._toast("Выбор сохранён — проверь и добавь из предпросмотра")
        run_on_ui_thread(self._open_preview, 250)

    def _show_constructor(self, models, patterns, backdrops):
        ctx = self._context()
        if ctx is None:
            return

        state = {
            "model": self._restore(models, "model") or (models[0] if models else None),
            "pattern": self._restore(patterns, "pattern") or (patterns[0] if patterns else None),
            "backdrop": self._restore(backdrops, "backdrop") or (backdrops[0] if backdrops else None),
            "gift": self._find_base_gift(self._to_int(self.get_setting("base_gift_id", 0), 0)),
            "tab": getattr(self, "_start_tab", "model") or "model",
            "pools": {"model": models, "pattern": patterns, "backdrop": backdrops},
        }
        if state["tab"] not in state["pools"]:
            state["tab"] = "model"
        self._start_tab = "model"

        try:
            root = FrameLayout(ctx)
            column = LinearLayout(ctx)
            column.setOrientation(LinearLayout.VERTICAL)

            header = FrameLayout(ctx)
            column.addView(header, LinearLayout.LayoutParams(-1, AndroidUtilities.dp(340)))

            # всегда видимая кнопка создания своего фона
            own_bg = self._pill(ctx, "＋  Создать свой фон",
                                Theme.getColor(Theme.key_featuredStickers_addButton),
                                lambda v: self._edit_custom_backdrop(state))
            oblp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(44))
            oblp.leftMargin = oblp.rightMargin = AndroidUtilities.dp(12)
            oblp.topMargin = AndroidUtilities.dp(10)
            column.addView(own_bg, oblp)

            scroll = ScrollView(ctx)
            grid_host = LinearLayout(ctx)
            grid_host.setOrientation(LinearLayout.VERTICAL)
            gpad = AndroidUtilities.dp(10)
            grid_host.setPadding(gpad, gpad, gpad, AndroidUtilities.dp(84))
            scroll.addView(grid_host)
            column.addView(scroll, LinearLayout.LayoutParams(-1, AndroidUtilities.dp(340)))

            root.addView(column, FrameLayout.LayoutParams(-1, -2))

            def rebuild_header():
                try:
                    self._build_header(ctx, header, state)
                except Exception as error:
                    self.log("header: " + repr(error))

            def build_grid():
                try:
                    grid_host.removeAllViews()
                    pool = list(state["pools"].get(state["tab"]) or [])
                    if state["tab"] == "backdrop":
                        # «Создать свой фон» всегда первой кнопкой, за ней — свои фоны
                        pool = self._backdrop_extra_options() + pool
                    elif state["tab"] == "pattern":
                        pool.insert(0, self._custom_pattern_option())
                    row = None
                    for index, item in enumerate(pool):
                        if index % 3 == 0:
                            row = LinearLayout(ctx)
                            row.setOrientation(LinearLayout.HORIZONTAL)
                            rlp = LinearLayout.LayoutParams(-1, -2)
                            rlp.topMargin = AndroidUtilities.dp(8)
                            grid_host.addView(row, rlp)
                        cell = self._option_cell(ctx, state, item, on_pick)
                        clp = LinearLayout.LayoutParams(0, -2, 1.0)
                        clp.rightMargin = AndroidUtilities.dp(8) if (index % 3 != 2) else 0
                        row.addView(cell, clp)
                except Exception as error:
                    self.log("grid: " + repr(error))

            def on_pick():
                rebuild_header()
                build_grid()

            state["refresh"] = on_pick

            tab_buttons = {}

            def set_tab(tab):
                if state.get("tab") == tab:
                    return
                state["tab"] = tab
                for key, (icon_view, label_view) in tab_buttons.items():
                    active = (key == tab)
                    color = (Theme.getColor(Theme.key_featuredStickers_addButton) if active
                             else Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
                    icon_view.setTextColor(color)
                    label_view.setTextColor(color)
                build_grid()
                self._stagger_children(grid_host, 10, 26, 8)

            state["switch_tab"] = set_tab
            tab_bar = self._tab_bar(ctx, state, tab_buttons, set_tab)
            tlp = FrameLayout.LayoutParams(-2, AndroidUtilities.dp(56),
                                           Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL)
            tlp.bottomMargin = AndroidUtilities.dp(14)
            root.addView(tab_bar, tlp)

            rebuild_header()
            build_grid()

            builder = BottomSheet.Builder(ctx)
            builder.setCustomView(root)
            self._sheet = builder.create()
            self._show_sheet_animated(self._sheet, column)
        except Exception as error:
            self._toast("конструктор: " + repr(error)[:140])
            self.log("constructor: " + repr(error))

    def _build_header(self, ctx, header, state):
        """Карточка сверху: градиент, узор, модель, название, чипы характеристик."""
        header.removeAllViews()
        center, edge, pattern_color = self._bd_colors(state.get("backdrop"))

        background = GradientDrawable()
        background.setShape(GradientDrawable.RECTANGLE)
        # скругляем только нижние углы — как у нативной карточки подарка
        try:
            radius = float(AndroidUtilities.dp(16))
            background.setCornerRadii(jarray(jfloat)(
                [0.0, 0.0, 0.0, 0.0, radius, radius, radius, radius]))
        except Exception:
            pass
        if center is not None and edge is not None and jarray is not None:
            try:
                background.setGradientType(GradientDrawable.RADIAL_GRADIENT)
                background.setGradientCenter(0.5, 0.42)
                background.setGradientRadius(AndroidUtilities.dp(230))
                background.setColors(jarray(jint)([center, edge]))
            except Exception:
                background.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
        else:
            background.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
        header.setBackground(background)

        # узор по всей карточке
        self._scatter_pattern(ctx, header, state.get("pattern"), pattern_color)

        white = self._argb_signed(0xFFFFFF)

        # верхний ряд: назад · #N ... ≈ $ · отправить
        top = FrameLayout(ctx)
        back = self._round_button(ctx, "←", lambda v: self._close_sheet())
        blp = FrameLayout.LayoutParams(AndroidUtilities.dp(38), AndroidUtilities.dp(38),
                                       Gravity.LEFT | Gravity.TOP)
        blp.leftMargin = AndroidUtilities.dp(12)
        blp.topMargin = AndroidUtilities.dp(12)
        top.addView(back, blp)

        num_pill = self._glass_pill(ctx, "#%s" % self._num(), lambda v: self._edit_num(state))
        nlp = FrameLayout.LayoutParams(-2, AndroidUtilities.dp(34), Gravity.LEFT | Gravity.TOP)
        nlp.leftMargin = AndroidUtilities.dp(58)
        nlp.topMargin = AndroidUtilities.dp(14)
        top.addView(num_pill, nlp)


        save_button = self._round_button(ctx, "➤", lambda v: self._save_and_add(state))
        slp = FrameLayout.LayoutParams(AndroidUtilities.dp(38), AndroidUtilities.dp(38),
                                       Gravity.RIGHT | Gravity.TOP)
        slp.rightMargin = AndroidUtilities.dp(12)
        slp.topMargin = AndroidUtilities.dp(12)
        top.addView(save_button, slp)

        rarity_total = self._total_rarity(state)
        value_pill = self._glass_pill(ctx, "≈ %.1f%%" % rarity_total, lambda v: self._save_selection_only(state))
        vlp = FrameLayout.LayoutParams(-2, AndroidUtilities.dp(34), Gravity.RIGHT | Gravity.TOP)
        vlp.rightMargin = AndroidUtilities.dp(58)
        vlp.topMargin = AndroidUtilities.dp(14)
        top.addView(value_pill, vlp)
        header.addView(top, FrameLayout.LayoutParams(-1, AndroidUtilities.dp(64), Gravity.TOP))

        # центральная колонка: модель + название + подпись + чипы
        column = LinearLayout(ctx)
        column.setOrientation(LinearLayout.VERTICAL)
        column.setGravity(Gravity.CENTER_HORIZONTAL)
        column.setPadding(AndroidUtilities.dp(10), AndroidUtilities.dp(60),
                          AndroidUtilities.dp(10), AndroidUtilities.dp(10))

        model_wrap = FrameLayout(ctx)
        self._add_doc(ctx, model_wrap, self._document_of(state.get("model")),
                      AndroidUtilities.dp(132))
        column.addView(model_wrap, LinearLayout.LayoutParams(
            AndroidUtilities.dp(132), AndroidUtilities.dp(132), Gravity.CENTER_HORIZONTAL))

        title = TextView(ctx)
        title.setText(self._title())
        title.setGravity(Gravity.CENTER)
        title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 24)
        title.setTextColor(white)
        title.setMaxLines(1)
        try:
            title.setTypeface(AndroidUtilities.bold())
        except Exception:
            pass
        title.setOnClickListener(self._click(lambda v: self._edit_title(state)))
        tlp = LinearLayout.LayoutParams(-1, -2)
        tlp.topMargin = AndroidUtilities.dp(4)
        column.addView(title, tlp)

        subtitle = TextView(ctx)
        subtitle.setText("Random Traits")
        subtitle.setGravity(Gravity.CENTER)
        subtitle.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        subtitle.setTextColor(white)
        try:
            subtitle.setAlpha(0.6)
        except Exception:
            pass
        column.addView(subtitle, LinearLayout.LayoutParams(-1, -2))

        chips = LinearLayout(ctx)
        chips.setOrientation(LinearLayout.HORIZONTAL)
        clp = LinearLayout.LayoutParams(-1, -2)
        clp.topMargin = AndroidUtilities.dp(12)
        for kind in ("model", "backdrop", "pattern"):
            chip = self._trait_chip(ctx, state.get(kind), kind)
            chip_lp = LinearLayout.LayoutParams(0, -2, 1.0)
            chip_lp.rightMargin = AndroidUtilities.dp(6)
            chips.addView(chip, chip_lp)
        column.addView(chips, clp)

        header.addView(column, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))

    def _tab_bar(self, ctx, state, tab_buttons, set_tab):
        """Плавающая панель Models / Backdrops / Symbols."""
        bar = LinearLayout(ctx)
        bar.setOrientation(LinearLayout.HORIZONTAL)
        bar.setGravity(Gravity.CENTER_VERTICAL)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(28))
        background.setColor(self._col(0xE6101010))
        bar.setBackground(background)
        bar.setPadding(AndroidUtilities.dp(6), 0, AndroidUtilities.dp(6), 0)
        try:
            bar.setElevation(float(AndroidUtilities.dp(6)))
        except Exception:
            pass

        for key, label, glyph in TABS:
            item = LinearLayout(ctx)
            item.setOrientation(LinearLayout.HORIZONTAL)
            item.setGravity(Gravity.CENTER)
            item.setPadding(AndroidUtilities.dp(14), AndroidUtilities.dp(10),
                            AndroidUtilities.dp(14), AndroidUtilities.dp(10))
            active = (key == state.get("tab"))
            color = (Theme.getColor(Theme.key_featuredStickers_addButton) if active
                     else Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))

            icon = TextView(ctx)
            icon.setText(glyph)
            icon.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 16)
            icon.setTextColor(color)
            item.addView(icon, LinearLayout.LayoutParams(-2, -2))

            text = TextView(ctx)
            text.setText(" " + label)
            text.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
            text.setTextColor(color)
            item.addView(text, LinearLayout.LayoutParams(-2, -2))

            item.setOnClickListener(self._click(lambda v, k=key: set_tab(k)))
            bar.addView(item, LinearLayout.LayoutParams(-2, -2))
            tab_buttons[key] = (icon, text)
        return bar

    def _trait_chip(self, ctx, obj, kind):
        """Чип характеристики со стеклянным фоном и бейджем редкости в углу."""
        wrap = FrameLayout(ctx)
        chip = LinearLayout(ctx)
        chip.setOrientation(LinearLayout.VERTICAL)
        chip.setGravity(Gravity.CENTER)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(12))
        background.setColor(self._col(0x33FFFFFF))
        chip.setBackground(background)
        chip.setPadding(AndroidUtilities.dp(8), AndroidUtilities.dp(12),
                        AndroidUtilities.dp(8), AndroidUtilities.dp(8))

        white = self._argb_signed(0xFFFFFF)
        name = TextView(ctx)
        name.setText(self._display_name(kind, obj))
        name.setGravity(Gravity.CENTER)
        name.setMaxLines(1)
        name.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
        name.setTextColor(white)
        try:
            name.setTypeface(AndroidUtilities.bold())
        except Exception:
            pass
        chip.addView(name, LinearLayout.LayoutParams(-1, -2))

        label = TextView(ctx)
        label.setText(KIND_LABELS[kind])
        label.setGravity(Gravity.CENTER)
        label.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12)
        label.setTextColor(white)
        try:
            label.setAlpha(0.6)
        except Exception:
            pass
        chip.addView(label, LinearLayout.LayoutParams(-1, -2))
        wrap.addView(chip, FrameLayout.LayoutParams(-1, -2))

        badge = TextView(ctx)
        badge.setText(self._rarity_text(obj))
        badge.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 10)
        badge.setTextColor(white)
        badge.setPadding(AndroidUtilities.dp(6), AndroidUtilities.dp(1),
                         AndroidUtilities.dp(6), AndroidUtilities.dp(1))
        badge_bg = GradientDrawable()
        badge_bg.setCornerRadius(AndroidUtilities.dp(8))
        badge_bg.setColor(self._col(0x55FFFFFF))
        badge.setBackground(badge_bg)
        blp = FrameLayout.LayoutParams(-2, -2, Gravity.RIGHT | Gravity.TOP)
        blp.rightMargin = AndroidUtilities.dp(4)
        wrap.addView(badge, blp)
        return wrap

    def _option_cell(self, ctx, state, item, on_pick):
        """Ячейка каталога: тёмная карточка, крупная картинка, процент в углу, имя снизу."""
        kind = self._kind_of(item) or state.get("tab")
        selected = self._same_option(item, state.get(kind))

        cell = FrameLayout(ctx)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(16))
        background.setColor(self._cell_bg_color(selected))
        if selected:
            try:
                background.setStroke(AndroidUtilities.dp(2),
                                     Theme.getColor(Theme.key_featuredStickers_addButton))
            except Exception:
                pass
        cell.setBackground(self._ripple_bg(background,
                                           Theme.getColor(Theme.key_featuredStickers_addButton)))

        column = LinearLayout(ctx)
        column.setOrientation(LinearLayout.VERTICAL)
        column.setGravity(Gravity.CENTER_HORIZONTAL)
        column.setPadding(AndroidUtilities.dp(6), AndroidUtilities.dp(12),
                          AndroidUtilities.dp(6), AndroidUtilities.dp(12))

        size = AndroidUtilities.dp(92)
        thumb = FrameLayout(ctx)
        is_create = isinstance(item, dict) and item.get("create")
        if is_create:
            # такой же квадрат, как у фонов, только с плюсом вместо узора
            self._fill_backdrop_rect(thumb, item, radius=14)
            plus = TextView(ctx)
            plus.setText("＋")
            plus.setGravity(Gravity.CENTER)
            plus.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 30)
            plus.setTextColor(self._argb_signed(0xFFFFFF))
            thumb.addView(plus, FrameLayout.LayoutParams(-1, -1, Gravity.CENTER))
        elif kind == "gift":
            document = getattr(item, "sticker", None) or getattr(item, "document", None)
            self._add_doc(ctx, thumb, document, AndroidUtilities.dp(84))
        elif kind == "backdrop":
            self._fill_backdrop_rect(thumb, item, radius=14)
            self._add_doc(ctx, thumb, self._document_of(state.get("model")),
                          AndroidUtilities.dp(70))
        elif kind == "model":
            self._add_doc(ctx, thumb, self._document_of(item), AndroidUtilities.dp(88))
        else:
            view = self._pattern_view(ctx, item, AndroidUtilities.dp(64), None)
            if view is not None:
                thumb.addView(view, FrameLayout.LayoutParams(
                    AndroidUtilities.dp(64), AndroidUtilities.dp(64), Gravity.CENTER))
        column.addView(thumb, LinearLayout.LayoutParams(size, size, Gravity.CENTER_HORIZONTAL))

        name = TextView(ctx)
        name.setText(self._option_title(item) or "—")
        name.setGravity(Gravity.CENTER)
        name.setMaxLines(1)
        name.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        name.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
        nlp = LinearLayout.LayoutParams(-1, -2)
        nlp.topMargin = AndroidUtilities.dp(10)
        column.addView(name, nlp)
        cell.addView(column, FrameLayout.LayoutParams(-1, -2))

        badge = TextView(ctx)
        badge.setText(self._rarity_text(item))
        badge.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12)
        badge.setTextColor(self._col(0xB3FFFFFF))
        badge.setPadding(AndroidUtilities.dp(7), AndroidUtilities.dp(2),
                         AndroidUtilities.dp(7), AndroidUtilities.dp(2))
        badge_bg = GradientDrawable()
        badge_bg.setCornerRadius(AndroidUtilities.dp(9))
        badge_bg.setColor(self._col(0x59FFFFFF if selected else 0x33FFFFFF))
        badge.setBackground(badge_bg)
        blp = FrameLayout.LayoutParams(-2, -2, Gravity.RIGHT | Gravity.TOP)
        blp.rightMargin = AndroidUtilities.dp(8)
        blp.topMargin = AndroidUtilities.dp(8)
        cell.addView(badge, blp)

        def pick(view):
            if kind == "gift":
                self._pick_base_gift(item, state)
                return
            if isinstance(item, dict) and item.get("create"):
                self._edit_custom_backdrop(state)          # «Создать свой фон»
                return
            if isinstance(item, dict) and item.get("placeholder"):
                self._pick_custom_pattern(state)           # «Своё фото» ещё не выбрано
                return
            state[kind] = item
            # записываем сразу: раньше выбор жил только до закрытия конструктора,
            # если не нажать пилюлю с процентом — отсюда «фон не выбирается»
            self._store_state({kind: item})
            on_pick()

        cell.setOnClickListener(self._click(pick))
        return cell

    # ==================================================================
    # свои материалы: градиент и узор из фото
    # ==================================================================

    def _backdrop_extra_options(self):
        """Первая ячейка вкладки Backgrounds — «Создать свой фон», затем свои фоны."""
        options = [{"custom": "backdrop", "create": True, "name": "Создать свой фон",
                    "center": 0x2B2B2B, "edge": 0x141414, "pattern_color": 0xFFFFFF,
                    "rarity": 0.0}]
        for item in self._custom_backdrops():
            option = dict(item)
            option["custom"] = "backdrop"
            option.pop("create", None)
            options.append(option)
        return options

    def _custom_backdrop_option(self):
        """Последний свой фон как готовая опция (для «Всегда свой градиент»)."""
        data = self._custom_backdrop()
        if data:
            option = dict(data)
            option["custom"] = "backdrop"
            return option
        return None

    def _option_title(self, item):
        if isinstance(item, dict):
            return str(item.get("name") or "—")
        name = self._raw_name(item)
        if name:
            return name
        try:
            return str(getattr(item, "title", "") or "—")
        except Exception:
            return "—"

    def _new_backdrop_id(self):
        existing = {str(d.get("id") or "") for d in self._custom_backdrops()}
        index = 1
        while ("cb_%d" % index) in existing:
            index += 1
        return "cb_%d" % index

    def _show_backdrops_dialog(self):
        """Список своих фонов: тап — редактировать, кнопка — удалить все."""
        items = self._custom_backdrops()
        if not items:
            self._toast("Пока нет своих фонов — нажми «Создать свой фон»")
            return
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            self._toast(", ".join(str(d.get("name") or "фон") for d in items))
            return
        names = ["%s  ·  #%06X → #%06X" % (d.get("name") or "фон",
                                           int(d.get("center") or 0) & 0xFFFFFF,
                                           int(d.get("edge") or 0) & 0xFFFFFF) for d in items]

        def _chosen(dialog, which):
            try:
                item = items[which]
            except Exception:
                return
            try:
                dialog.dismiss()
            except Exception:
                pass
            self._backdrop_actions(item)

        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title("Мои фоны (%d)" % len(items))
            builder.set_items(names, _chosen)
            builder.set_negative_button("Закрыть", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception as error:
            self._toast("фоны: " + repr(error)[:110])

    def _backdrop_actions(self, item):
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            return

        def _chosen(dialog, which):
            try:
                dialog.dismiss()
            except Exception:
                pass
            if which == 0:
                self._edit_custom_backdrop(existing=item)
            else:
                remaining = [d for d in self._custom_backdrops()
                             if str(d.get("id") or "") != str(item.get("id") or "")]
                self._save_custom_backdrops(remaining)
                self._toast("Фон удалён, осталось %d" % len(remaining))

        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title(str(item.get("name") or "Фон"))
            builder.set_items(["Изменить", "Удалить"], _chosen)
            builder.set_negative_button("Отмена", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception:
            pass

    def _custom_pattern_option(self):
        data = self._custom_pattern()
        if data:
            option = dict(data)
            option["custom"] = "pattern"
            return option
        return {"custom": "pattern", "placeholder": True, "name": "Своё фото", "rarity": 0.0}

    # --- визуальный подбор цвета: квадрат насыщенности + шкала оттенка -----

    def _hsv_to_color(self, hue, sat, val):
        try:
            Color = jclass("android.graphics.Color")
            return int(Color.HSVToColor(jarray(jfloat)([float(hue), float(sat), float(val)])))
        except Exception:
            return self._argb_signed(0xFFFFFF)

    def _color_to_hsv(self, color):
        try:
            Color = jclass("android.graphics.Color")
            out = jarray(jfloat)([0.0, 0.0, 0.0])
            Color.colorToHSV(self._col(0xFF000000 | (int(color) & 0xFFFFFF)), out)
            return float(out[0]), float(out[1]), float(out[2])
        except Exception:
            return 0.0, 0.0, 1.0

    def _linear_gradient(self, colors, orientation="LEFT_RIGHT", radius=0):
        try:
            Orientation = jclass("android.graphics.drawable.GradientDrawable$Orientation")
            drawable = GradientDrawable(getattr(Orientation, orientation),
                                        jarray(jint)([self._col(c) for c in colors]))
            if radius:
                drawable.setCornerRadius(AndroidUtilities.dp(radius))
            return drawable
        except Exception:
            fallback = GradientDrawable()
            fallback.setColor(self._col(colors[0]))
            return fallback

    def _sv_square_drawable(self, hue):
        """Белый→оттенок по горизонтали, прозрачный→чёрный по вертикали."""
        base = self._linear_gradient([0xFFFFFFFF, self._hsv_to_color(hue, 1.0, 1.0) & 0xFFFFFFFF],
                                     "LEFT_RIGHT", radius=12)
        overlay = self._linear_gradient([0x00000000, 0xFF000000], "TOP_BOTTOM", radius=12)
        try:
            LayerDrawable = jclass("android.graphics.drawable.LayerDrawable")
            Drawable = jclass("android.graphics.drawable.Drawable")
            return LayerDrawable(jarray(Drawable)([base, overlay]))
        except Exception:
            return base

    def _hue_bar_drawable(self):
        return self._linear_gradient(
            [0xFFFF0000, 0xFFFFFF00, 0xFF00FF00, 0xFF00FFFF,
             0xFF0000FF, 0xFFFF00FF, 0xFFFF0000], "LEFT_RIGHT", radius=8)

    def _on_touch(self, handler):
        """OnTouchListener из питоновской функции handler(view, x_ratio, y_ratio)."""
        plugin = self

        class _Touch(dynamic_proxy(View.OnTouchListener)):
            def onTouch(self2, view, event):
                try:
                    # палитра забирает жест себе, иначе ScrollView перехватит его
                    # на первом же движении пальца и цвет «прыгнет»
                    parent = view.getParent()
                    if parent is not None:
                        parent.requestDisallowInterceptTouchEvent(True)
                except Exception:
                    pass
                try:
                    width = max(int(view.getWidth() or 1), 1)
                    height = max(int(view.getHeight() or 1), 1)
                    x = min(max(float(event.getX()) / width, 0.0), 1.0)
                    y = min(max(float(event.getY()) / height, 0.0), 1.0)
                    handler(view, x, y)
                except Exception as error:
                    plugin.log("touch: " + repr(error))
                return True

        return _Touch()

    def _dot(self, ctx, size_dp=14):
        dot = FrameLayout(ctx)
        drawable = GradientDrawable()
        drawable.setShape(GradientDrawable.OVAL)
        drawable.setColor(self._col(0x00000000))
        try:
            drawable.setStroke(AndroidUtilities.dp(2), self._argb_signed(0xFFFFFF))
        except Exception:
            pass
        dot.setBackground(drawable)
        return dot

    def _edit_custom_backdrop(self, state=None, existing=None, native=False):
        """Визуальный редактор градиента: превью, пресеты, палитра и шкала оттенка."""
        ctx = self._context()
        if ctx is None or BottomSheet is None:
            self._toast("UI недоступен")
            return
        current = existing or {}
        preset = GRADIENT_PRESETS[len(self._custom_backdrops()) % len(GRADIENT_PRESETS)]
        data = {
            "id": str(current.get("id") or self._new_backdrop_id()),
            "name": str(current.get("name") or ("Мой фон %d" % (len(self._custom_backdrops()) + 1))),
            "center": int(current.get("center") or preset[1]) & 0xFFFFFF,
            "edge": int(current.get("edge") or preset[2]) & 0xFFFFFF,
            "pattern_color": int(current.get("pattern_color") or preset[3]) & 0xFFFFFF,
            "custom": "backdrop", "rarity": 0.0,
        }
        slot = {"key": "center"}
        hsv = {"h": 0.0, "s": 1.0, "v": 1.0}
        # своё название пресет затирать не должен — иначе оно «не отображается»
        renamed = {"by_user": bool(current.get("name"))}

        try:
            scroll = ScrollView(ctx)
            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            pad = AndroidUtilities.dp(14)
            col.setPadding(pad, pad, pad, AndroidUtilities.dp(22))

            preview = FrameLayout(ctx)
            plp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(120))
            col.addView(preview, plp)

            slot_row = LinearLayout(ctx)
            slot_row.setOrientation(LinearLayout.HORIZONTAL)
            srlp = LinearLayout.LayoutParams(-1, -2)
            srlp.topMargin = AndroidUtilities.dp(12)
            col.addView(slot_row, srlp)

            hex_view = TextView(ctx)
            hex_view.setGravity(Gravity.CENTER)
            hex_view.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 16)
            hex_view.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
            hlp = LinearLayout.LayoutParams(-1, -2)
            hlp.topMargin = AndroidUtilities.dp(10)
            col.addView(hex_view, hlp)

            # пресеты идут сразу под превью: ниже лежит квадрат насыщенности,
            # он забирает себе жесты, и доскроллить до них было нечем
            presets_title = TextView(ctx)
            presets_title.setText("Пресеты")
            presets_title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
            presets_title.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
            ptlp = LinearLayout.LayoutParams(-1, -2)
            ptlp.topMargin = AndroidUtilities.dp(14)
            col.addView(presets_title, ptlp)

            presets_host = LinearLayout(ctx)
            presets_host.setOrientation(LinearLayout.VERTICAL)
            col.addView(presets_host, LinearLayout.LayoutParams(-1, -2))

            square = FrameLayout(ctx)
            sq_dot = self._dot(ctx)
            square.addView(sq_dot, FrameLayout.LayoutParams(
                AndroidUtilities.dp(14), AndroidUtilities.dp(14), Gravity.LEFT | Gravity.TOP))
            sqlp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(170))
            sqlp.topMargin = AndroidUtilities.dp(14)
            col.addView(square, sqlp)

            hue_bar = FrameLayout(ctx)
            hue_bar.setBackground(self._hue_bar_drawable())
            hue_dot = self._dot(ctx, 16)
            hue_bar.addView(hue_dot, FrameLayout.LayoutParams(
                AndroidUtilities.dp(16), AndroidUtilities.dp(16), Gravity.LEFT | Gravity.CENTER_VERTICAL))
            hblp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(26))
            hblp.topMargin = AndroidUtilities.dp(12)
            col.addView(hue_bar, hblp)

            def paint_preview():
                try:
                    gradient = GradientDrawable()
                    gradient.setCornerRadius(AndroidUtilities.dp(16))
                    gradient.setGradientType(GradientDrawable.RADIAL_GRADIENT)
                    gradient.setGradientRadius(AndroidUtilities.dp(90))
                    gradient.setColors(jarray(jint)([
                        self._argb_signed(data["center"]), self._argb_signed(data["edge"])]))
                    preview.setBackground(gradient)
                    preview.removeAllViews()
                    label = TextView(ctx)
                    label.setText(data["name"])
                    label.setGravity(Gravity.CENTER)
                    label.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 17)
                    label.setTextColor(self._argb_signed(data["pattern_color"]))
                    preview.addView(label, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))
                except Exception:
                    pass

            def paint_hex():
                hex_view.setText("%s · #%06X" % (
                    dict(COLOR_SLOTS)[slot["key"]], data[slot["key"]] & 0xFFFFFF))

            def paint_slots():
                slot_row.removeAllViews()
                for key, label in COLOR_SLOTS:
                    chip = TextView(ctx)
                    chip.setText(label)
                    chip.setGravity(Gravity.CENTER)
                    chip.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
                    active = (key == slot["key"])
                    chip.setTextColor(Theme.getColor(Theme.key_dialogTextBlack) if active
                                      else Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
                    chip.setPadding(0, AndroidUtilities.dp(9), 0, AndroidUtilities.dp(9))
                    background = GradientDrawable()
                    background.setCornerRadius(AndroidUtilities.dp(14))
                    background.setColor(self._cell_bg_color(active))
                    try:
                        background.setStroke(AndroidUtilities.dp(2), self._argb_signed(data[key]))
                    except Exception:
                        pass
                    chip.setBackground(self._ripple_bg(background))
                    chip.setOnClickListener(self._click(lambda v, k=key: select_slot(k)))
                    clp = LinearLayout.LayoutParams(0, -2, 1.0)
                    clp.rightMargin = AndroidUtilities.dp(6)
                    slot_row.addView(chip, clp)

            def paint_square():
                square.setBackground(self._sv_square_drawable(hsv["h"]))
                try:
                    width = int(square.getWidth() or 0)
                    height = int(square.getHeight() or 0)
                    if width and height:
                        sq_dot.setTranslationX(float(hsv["s"] * width - AndroidUtilities.dp(7)))
                        sq_dot.setTranslationY(float((1.0 - hsv["v"]) * height - AndroidUtilities.dp(7)))
                    bar_width = int(hue_bar.getWidth() or 0)
                    if bar_width:
                        hue_dot.setTranslationX(float(hsv["h"] / 360.0 * bar_width - AndroidUtilities.dp(8)))
                except Exception:
                    pass

            def select_slot(key):
                slot["key"] = key
                h, s, v = self._color_to_hsv(data[key])
                hsv["h"], hsv["s"], hsv["v"] = h, s, v
                paint_slots()
                paint_hex()
                paint_square()

            def set_current(color):
                data[slot["key"]] = int(color) & 0xFFFFFF
                paint_preview()
                paint_slots()
                paint_hex()

            def on_square(view, x, y):
                hsv["s"], hsv["v"] = x, 1.0 - y
                set_current(self._hsv_to_color(hsv["h"], hsv["s"], hsv["v"]))
                paint_square()

            def on_hue(view, x, y):
                hsv["h"] = x * 360.0
                set_current(self._hsv_to_color(hsv["h"], hsv["s"], hsv["v"]))
                paint_square()

            try:
                square.setOnTouchListener(self._on_touch(on_square))
                hue_bar.setOnTouchListener(self._on_touch(on_hue))
            except Exception as error:
                self.log("touch listeners: " + repr(error))

            def apply_preset(preset):
                name, center, edge, pattern_color = preset
                if not renamed["by_user"]:
                    data["name"] = name
                data["center"], data["edge"], data["pattern_color"] = center, edge, pattern_color
                paint_preview()
                paint_slots()
                select_slot(slot["key"])

            row = None
            for index, preset in enumerate(GRADIENT_PRESETS):
                if index % 4 == 0:
                    row = LinearLayout(ctx)
                    row.setOrientation(LinearLayout.HORIZONTAL)
                    rlp = LinearLayout.LayoutParams(-1, -2)
                    rlp.topMargin = AndroidUtilities.dp(8)
                    presets_host.addView(row, rlp)
                swatch = FrameLayout(ctx)
                circle = GradientDrawable()
                circle.setShape(GradientDrawable.OVAL)
                try:
                    circle.setGradientType(GradientDrawable.RADIAL_GRADIENT)
                    circle.setGradientRadius(AndroidUtilities.dp(28))
                    circle.setColors(jarray(jint)([self._argb_signed(preset[1]),
                                                   self._argb_signed(preset[2])]))
                except Exception:
                    circle.setColor(self._argb_signed(preset[1]))
                swatch.setBackground(self._ripple_bg(circle))
                # подпись внутри кружка: пресет видно, даже если градиент не собрался
                caption = TextView(ctx)
                caption.setText(preset[0])
                caption.setGravity(Gravity.CENTER)
                caption.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11)
                caption.setTextColor(self._argb_signed(preset[3]))
                swatch.addView(caption, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))
                swatch.setOnClickListener(self._click(lambda v, p=preset: apply_preset(p)))
                wlp = LinearLayout.LayoutParams(0, AndroidUtilities.dp(56), 1.0)
                wlp.rightMargin = AndroidUtilities.dp(8)
                row.addView(swatch, wlp)

            buttons = LinearLayout(ctx)
            buttons.setOrientation(LinearLayout.HORIZONTAL)
            blp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(46))
            blp.topMargin = AndroidUtilities.dp(18)

            def _rename(view):
                self._input_dialog("Название фона", data["name"], lambda text: (
                    data.__setitem__("name", text.strip() or "Свой градиент"),
                    renamed.__setitem__("by_user", True), paint_preview()))

            rename_pill = self._pill(ctx, "Название",
                                     Theme.getColor(Theme.key_windowBackgroundWhiteGrayText), _rename)
            rlp2 = LinearLayout.LayoutParams(0, -1, 1.0)
            rlp2.rightMargin = AndroidUtilities.dp(8)
            buttons.addView(rename_pill, rlp2)

            def _use(applied, saved=False):
                if state is not None:
                    state["backdrop"] = dict(data)
                    refresh = state.get("refresh")
                    if refresh:
                        refresh()
                # фон выбран — сохраняем всегда, а не только для нативного шита
                self._store_state({"backdrop": dict(data)})
                if native:
                    if saved:
                        # фон уехал в список — переоткрываем конструктор, чтобы он
                        # появился ячейкой в сетке Backdrops
                        self.set_setting("force_custom_backdrop", False)
                        applied += ". Ищи его в Backdrops"
                        self._close_native_sheet()
                        run_on_ui_thread(self._open_constructor, 250)
                    else:
                        # разовый фон нативная сетка не покажет — подменим при сохранении NFT
                        self.set_setting("force_custom_backdrop", True)
                        applied += ". Подставится при сохранении NFT"
                self._close_gradient_sheet()
                self._toast(applied)

            def _apply_only(view):
                # фон применяется к сборке, но в список не попадает
                _use("Фон применён без сохранения")

            apply_pill = self._pill(ctx, "Применить",
                                    Theme.getColor(Theme.key_windowBackgroundWhiteGrayText),
                                    _apply_only)
            alp2 = LinearLayout.LayoutParams(0, -1, 1.0)
            alp2.rightMargin = AndroidUtilities.dp(8)
            buttons.addView(apply_pill, alp2)

            def _save(view):
                items = self._custom_backdrops()
                replaced = False
                for index, item in enumerate(items):
                    if str(item.get("id") or "") == data["id"]:
                        items[index] = dict(data)
                        replaced = True
                        break
                if not replaced:
                    items.append(dict(data))
                self._save_custom_backdrops(items)
                _use("Фон «%s» сохранён (%d шт.)" % (data["name"], len(items)), saved=True)

            buttons.addView(self._pill(ctx, "Сохранить",
                                       Theme.getColor(Theme.key_featuredStickers_addButton), _save),
                            LinearLayout.LayoutParams(0, -1, 1.0))
            col.addView(buttons, blp)

            paint_preview()
            paint_slots()
            select_slot("center")
            run_on_ui_thread(paint_square, 120)

            scroll.addView(col)
            builder = BottomSheet.Builder(ctx)
            builder.setCustomView(scroll)
            self._gradient_sheet = builder.create()
            self._show_sheet_animated(self._gradient_sheet, scroll)
        except Exception as error:
            self._toast("градиент: " + repr(error)[:120])
            self.log("gradient editor: " + repr(error))

    def _close_native_sheet(self):
        try:
            sheet = getattr(self, "_native_sheet", None)
            if sheet is not None:
                sheet.dismiss()
        except Exception:
            pass
        self._native_sheet = None
        self._native_gen = getattr(self, "_native_gen", 0) + 1

    def _close_gradient_sheet(self):
        try:
            if getattr(self, "_gradient_sheet", None) is not None:
                self._gradient_sheet.dismiss()
        except Exception:
            pass
        self._gradient_sheet = None

    def _pick_custom_pattern(self, state=None):
        """Свой узор: стикер или эмодзи (у них есть document, поэтому такой узор
        попадает и в профиль) либо картинка с диска (только внутри плагина)."""
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            self._pick_pattern_sticker(state)
            return

        def _chosen(dialog, which):
            try:
                dialog.dismiss()
            except Exception:
                pass
            if which == 0:
                self._pick_pattern_sticker(state)
            else:
                self._pick_pattern_photo(state)

        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title("Свой узор")
            builder.set_items(["Стикер или эмодзи — виден и в профиле",
                               "Фото из проводника — только в плагине"], _chosen)
            builder.set_negative_button("Отмена", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception as error:
            self.log("pattern choice: " + repr(error))
            self._pick_pattern_sticker(state)

    def _pick_pattern_photo(self, state=None):
        """Отправляем пользователя в системный проводник; если тот недоступен —
        показываем прежний список файлов из папок Telegram."""
        if self._open_system_picker(state):
            return
        self._pick_pattern_from_disk(state)

    # --- узор из стикера или премиум-эмодзи ------------------------------

    def _sticker_groups(self):
        """(название, [документы]) — недавние стикеры, паки эмодзи, наборы стикеров."""
        if MediaDataController is None:
            return []
        try:
            from org.telegram.messenger import UserConfig
            controller = MediaDataController.getInstance(UserConfig.selectedAccount)
        except Exception as error:
            self.log("sticker sets: " + repr(error))
            return []
        if controller is None:
            return []

        def _items(value):
            out = []
            try:
                for index in range(int(value.size())):
                    document = value.get(index)
                    if document is not None:
                        out.append(document)
            except Exception:
                pass
            return out

        groups = []
        try:
            recent = _items(controller.getRecentStickers(
                self._media_type(controller, "TYPE_IMAGE", 0)))
            if recent:
                groups.append(("Недавние", recent[:40]))
        except Exception:
            pass
        for attr, fallback, label in (("TYPE_EMOJIPACKS", 5, "Эмодзи"),
                                      ("TYPE_IMAGE", 0, "Стикеры")):
            try:
                sets = controller.getStickerSets(self._media_type(controller, attr, fallback))
                for index in range(int(sets.size())):
                    pack = sets.get(index)
                    documents = _items(self._jfield(pack, "documents"))
                    if not documents:
                        continue
                    title = ""
                    try:
                        title = str(self._jfield(self._jfield(pack, "set"), "title") or "")
                    except Exception:
                        title = ""
                    groups.append((title or label, documents))
            except Exception as error:
                self.log("sticker sets %s: %s" % (label, repr(error)))
        return groups

    def _media_type(self, controller, name, fallback):
        for holder in (MediaDataController, controller):
            try:
                value = getattr(holder, name, None)
                if value is not None:
                    return int(value)
            except Exception:
                continue
        return fallback

    def _doc_id_of(self, document):
        for field in ("id", "document_id"):
            value = self._to_int(self._jfield(document, field), 0)
            if value:
                return value
        return 0

    def _resolve_document(self, doc_id):
        """TL-документ по id: кэш плагина, затем кэш эмодзи клиента, затем наборы."""
        doc_id = self._to_int(doc_id, 0)
        if not doc_id:
            return None
        cache = getattr(self, "_doc_cache", None)
        if cache is None:
            cache = self._doc_cache = {}
        if doc_id in cache:
            return cache[doc_id]
        document = None
        try:
            from org.telegram.messenger import UserConfig
            drawable = jclass("org.telegram.ui.Components.AnimatedEmojiDrawable")
            document = drawable.findDocument(UserConfig.selectedAccount, doc_id)
        except Exception:
            document = None
        if document is None:
            for _, documents in self._sticker_groups():
                for item in documents:
                    if self._doc_id_of(item) == doc_id:
                        document = item
                        break
                if document is not None:
                    break
        if document is not None:
            cache[doc_id] = document
        return document

    def _pick_pattern_sticker(self, state=None):
        ctx = self._context()
        if ctx is None or BottomSheet is None:
            self._toast("UI недоступен")
            return
        groups = self._sticker_groups()
        if not groups:
            self._toast("Не нашёл наборов стикеров — открой их в Telegram и повтори")
            return
        try:
            scroll = ScrollView(ctx)
            column = LinearLayout(ctx)
            column.setOrientation(LinearLayout.VERTICAL)
            pad = AndroidUtilities.dp(12)
            column.setPadding(pad, pad, pad, AndroidUtilities.dp(24))

            head = TextView(ctx)
            head.setText("Узор из стикера или эмодзи")
            head.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 19)
            head.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
            try:
                head.setTypeface(AndroidUtilities.bold())
            except Exception:
                pass
            column.addView(head, LinearLayout.LayoutParams(-1, -2))

            hint = TextView(ctx)
            hint.setText("У них есть document — такой узор виден и в профиле")
            hint.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
            hint.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
            hlp = LinearLayout.LayoutParams(-1, -2)
            hlp.bottomMargin = AndroidUtilities.dp(6)
            column.addView(hint, hlp)

            cell = AndroidUtilities.dp(52)
            for title, documents in groups[:MAX_STICKER_SETS]:
                label = TextView(ctx)
                label.setText(title)
                label.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
                label.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
                llp = LinearLayout.LayoutParams(-1, -2)
                llp.topMargin = AndroidUtilities.dp(14)
                column.addView(label, llp)

                row = None
                for index, document in enumerate(documents[:MAX_STICKERS_PER_SET]):
                    if index % 5 == 0:
                        row = LinearLayout(ctx)
                        row.setOrientation(LinearLayout.HORIZONTAL)
                        rlp = LinearLayout.LayoutParams(-1, -2)
                        rlp.topMargin = AndroidUtilities.dp(6)
                        column.addView(row, rlp)
                    holder = FrameLayout(ctx)
                    self._add_doc(ctx, holder, document, cell)
                    holder.setOnClickListener(self._click(
                        lambda v, d=document, t=title: self._use_pattern_document(d, t, state)))
                    clp = LinearLayout.LayoutParams(0, cell, 1.0)
                    clp.rightMargin = AndroidUtilities.dp(6)
                    row.addView(holder, clp)

            scroll.addView(column)
            builder = BottomSheet.Builder(ctx)
            builder.setCustomView(scroll)
            self._sticker_sheet = builder.create()
            self._show_sheet_animated(self._sticker_sheet, scroll)
        except Exception as error:
            self._toast("стикеры: " + repr(error)[:130])
            self.log("sticker picker: " + repr(error))

    def _use_pattern_document(self, document, title="", state=None):
        doc_id = self._doc_id_of(document)
        if not doc_id:
            self._toast("У стикера нет id")
            return
        data = {"custom": "pattern", "kind": "document", "doc_id": doc_id,
                "name": str(title or "Свой узор"), "rarity": 0.0}
        cache = getattr(self, "_doc_cache", None)
        if cache is None:
            cache = self._doc_cache = {}
        cache[doc_id] = document
        self.set_setting("custom_pattern_json", json.dumps(data), reload_settings=True)
        self._store_state({"pattern": dict(data)})
        if state is not None:
            state["pattern"] = dict(data)
            self._refresh_state(state)
        try:
            sheet = getattr(self, "_sticker_sheet", None)
            if sheet is not None:
                sheet.dismiss()
        except Exception:
            pass
        self._sticker_sheet = None
        self._toast("Узор из «%s» выбран" % (title or "набора"))

    def _open_system_picker(self, state=None):
        ctx = self._context()
        if ctx is None or jclass is None:
            return False
        self._image_done = 0                  # новый выбор — ждём ответ заново
        if not self._await_image_result(state):
            return False
        try:
            Intent = jclass("android.content.Intent")
            intent = Intent(Intent.ACTION_GET_CONTENT)
            intent.setType("image/*")
            try:
                intent.addCategory(Intent.CATEGORY_OPENABLE)
            except Exception:
                pass
            chooser = Intent.createChooser(intent, "Картинка для узора")
            ctx.startActivityForResult(chooser, PICK_IMAGE_REQUEST)
            return True
        except Exception as error:
            self.log("system picker: " + repr(error))
            self._stop_image_result()
            return False

    def _await_image_result(self, state=None):
        """Ответ проводника ловим двумя путями: рассылкой onActivityResultReceived
        и хуком LaunchActivity.onActivityResult. Одного канала мало — какой из них
        живой, зависит от сборки, а без ответа выбор фото молча зависает."""
        self._stop_image_result()
        self._image_state = state
        armed = self._add_image_observer()
        if self._install_activity_result_hook():
            armed = True
        if not armed:
            self.log("image result: ни одного канала ответа")
        return armed

    def _add_image_observer(self):
        try:
            from org.telegram.messenger import NotificationCenter
        except Exception:
            return False
        event = getattr(NotificationCenter, "onActivityResultReceived", None)
        if event is None or dynamic_proxy is None or jclass is None:
            return False
        plugin = self
        try:
            Delegate = jclass("org.telegram.messenger.NotificationCenter$NotificationCenterDelegate")

            class _Observer(dynamic_proxy(Delegate)):
                def didReceivedNotification(self2, event_id, account, args):
                    try:
                        plugin._on_image_result(args)
                    except Exception as error:
                        plugin.log("image result: " + repr(error))

            observer = _Observer()
        except Exception as error:
            self.log("image observer: " + repr(error))
            return False
        # ссылку держим сами: без неё прокси соберёт сборщик мусора до ответа
        self._image_observer = observer
        self._image_event = event
        try:
            run_on_ui_thread(lambda: NotificationCenter.getGlobalInstance()
                             .addObserver(observer, event))
        except Exception as error:
            self.log("image observer add: " + repr(error))
            self._image_observer = None
            return False
        return True

    def _install_activity_result_hook(self):
        """Хук ставим один раз на всю жизнь плагина: он дешёвый и срабатывает
        только на наш код запроса."""
        if getattr(self, "_activity_hook_refs", None):
            return True
        if MethodHook is None or getattr(self, "hook_method", None) is None:
            return False
        activity_class = None
        for name in ("org.telegram.ui.LaunchActivity",):
            try:
                activity_class = find_class(name) if find_class else None
                if activity_class is None:
                    from java.lang import Class as JavaClass
                    activity_class = JavaClass.forName(name)
            except Exception:
                activity_class = None
            if activity_class is not None:
                break
        if activity_class is None:
            return False
        plugin = self

        class _ResultHook(MethodHook):
            def after_hooked_method(self2, param):
                try:
                    plugin._on_image_result(param.args)
                except Exception as error:
                    plugin.log("image result hook: " + repr(error))

        refs = []
        try:
            for method in activity_class.getDeclaredMethods():
                try:
                    if str(method.getName()) != "onActivityResult":
                        continue
                    method.setAccessible(True)
                    ref = self.hook_method(method, _ResultHook())
                    if ref is not None:
                        refs.append(ref)
                except Exception:
                    continue
        except Exception as error:
            self.log("activity result hook: " + repr(error))
            return False
        if not refs:
            return False
        self._activity_hook_refs = refs
        self.log("activity result hook: %d" % len(refs))
        return True

    def _stop_image_result(self):
        self._image_state = None
        observer = getattr(self, "_image_observer", None)
        event = getattr(self, "_image_event", None)
        self._image_observer = None
        if observer is None or event is None:
            return
        try:
            from org.telegram.messenger import NotificationCenter
            run_on_ui_thread(lambda: NotificationCenter.getGlobalInstance()
                             .removeObserver(observer, event))
        except Exception:
            pass

    def _on_image_result(self, args):
        try:
            request = int(args[0])
        except Exception:
            return
        if request != PICK_IMAGE_REQUEST:
            return
        state = getattr(self, "_image_state", None)
        if getattr(self, "_image_done", 0) == request:
            return                            # второй канал уже отработал
        self._image_done = request
        self._stop_image_result()
        try:
            result = int(args[1])
            data = args[2]
        except Exception:
            return
        if result == 0 or data is None:      # RESULT_CANCELED — пользователь вышел
            return
        try:
            uri = data.getData()
        except Exception:
            uri = None
        if uri is None:
            self._toast("Проводник не вернул файл")
            return
        path = self._import_picked_image(uri)
        if not path:
            self._toast("Не смог прочитать выбранный файл")
            return
        self._use_pattern_file(path, state)

    def _import_picked_image(self, uri):
        """Копируем выбранное фото к себе: URI проводника живёт недолго,
        а рисуем мы через BitmapFactory.decodeFile по пути."""
        ctx = self._context()
        if ctx is None or jclass is None:
            return ""
        stream = out = None
        try:
            resolver = ctx.getContentResolver()
            extension = MIME_EXT.get(str(resolver.getType(uri) or "").lower(), ".jpg")
            folder = os.path.join(str(ctx.getFilesDir().getAbsolutePath()), "custom_nft_patterns")
            if not os.path.isdir(folder):
                os.makedirs(folder)
            target = os.path.join(folder, "pattern_%d%s" % (int(time.time()), extension))

            stream = resolver.openInputStream(uri)
            if stream is None:
                return ""
            out = jclass("java.io.FileOutputStream")(target)
            buffer = jarray(jbyte)(65536)
            while True:
                read = int(stream.read(buffer))
                if read <= 0:
                    break
                out.write(buffer, 0, read)
            out.flush()
            return target if os.path.isfile(target) else ""
        except Exception as error:
            self.log("import image: " + repr(error))
            return ""
        finally:
            for closeable in (out, stream):
                try:
                    if closeable is not None:
                        closeable.close()
                except Exception:
                    pass

    def _use_pattern_file(self, path, state=None):
        data = {"custom": "pattern", "name": os.path.splitext(os.path.basename(path))[0],
                "path": path, "rarity": 0.0}
        self.set_setting("custom_pattern_json", json.dumps(data), reload_settings=True)
        # выбранное фото сразу становится текущим узором, иначе оно просто лежит
        # в настройках и нигде не появляется
        self._store_state({"pattern": dict(data)})
        if state is not None:
            state["pattern"] = dict(data)
            self._refresh_state(state)
        if state is None and self.get_setting("native_constructor", True):
            self._toast("Узор сохранён. Виден в своём конструкторе — "
                        "нативный шит чужие картинки не показывает")
        else:
            self._toast("Узор из фото сохранён")

    def _pick_pattern_from_disk(self, state=None):
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            self._toast("UI недоступен")
            return
        files = self._image_files()
        if not files:
            self._toast("Не нашёл картинок в галерее Telegram и Downloads")
            return

        names = [os.path.basename(path) for path in files[:60]]

        def _chosen(dialog, which):
            try:
                path = files[which]
            except Exception:
                return
            dialog.dismiss()
            self._use_pattern_file(path, state)

        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title("Своё фото узора")
            builder.set_items(names, _chosen)
            builder.set_negative_button("Отмена", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception as error:
            self._toast("выбор фото: " + repr(error)[:120])

    def _image_files(self):
        """Картинки для узора. Обходим папки сами через os — сигнатура list_dir
        в старом SDK другая, а os есть всегда."""
        files = []
        folders = []
        for getter in (get_images_dir, get_documents_dir, get_cache_dir):
            if getter is None:
                continue
            try:
                folder = getter()
                if folder:
                    folders.append(str(folder))
            except Exception:
                continue
        for extra in ("/sdcard/Pictures", "/sdcard/Download", "/sdcard/DCIM/Camera"):
            if os.path.isdir(extra):
                folders.append(extra)

        for folder in folders:
            try:
                for name in os.listdir(folder):
                    if os.path.splitext(name)[1].lower() not in IMAGE_EXT:
                        continue
                    path = os.path.join(folder, name)
                    if os.path.isfile(path):
                        files.append(path)
            except Exception:
                continue
        # свежие сверху, дубликаты убираем
        unique = []
        seen = set()
        for path in files:
            if path in seen:
                continue
            seen.add(path)
            unique.append(path)
        try:
            unique.sort(key=lambda p: -os.path.getmtime(p))
        except Exception:
            pass
        return unique

    def _parse_color(self, text, fallback=0):
        try:
            value = str(text or "").strip().lstrip("#")
            if len(value) == 3:
                value = "".join(ch * 2 for ch in value)
            return int(value, 16) & 0xFFFFFF
        except Exception:
            return int(fallback) & 0xFFFFFF

    # ==================================================================
    # рендер элементов
    # ==================================================================

    def _bd_colors(self, backdrop):
        """(center, edge, pattern_color) signed-int для любого вида фона.

        Цвета TL-атрибута читаем через _read_color: обычный getattr на приватном
        поле отдаёт 0, а нулевой цвет — это чёрная карточка вместо фона. Нули
        добиваем пресетом по имени фона, как это делает _fix_backdrop_colors."""
        if backdrop is None:
            return None, None, None
        if isinstance(backdrop, dict):
            values = [self._to_int(backdrop.get(key), 0) & 0xFFFFFF
                      for key in ("center", "edge", "pattern_color")]
        else:
            try:
                values = [self._read_color(backdrop, field) & 0xFFFFFF
                          for field in ("center_color", "edge_color", "pattern_color")]
            except Exception:
                return None, None, None
        preset = self._preset_for(self._raw_name(backdrop))
        return tuple(self._argb_signed(value or preset[index + 1])
                     for index, value in enumerate(values))

    def _document_of(self, obj):
        if obj is None:
            return None
        if isinstance(obj, dict):
            # свой узор из стикера или эмодзи — за ним стоит настоящий документ
            return self._resolve_document(obj.get("doc_id"))
        try:
            document = getattr(obj, "document", None)
        except Exception:
            document = None
        return document if document is not None else self._jfield(obj, "document")

    def _pattern_view(self, ctx, pattern, size, color):
        """View узора: TL-документ или картинка пользователя."""
        if pattern is None:
            return None
        if isinstance(pattern, dict):
            path = pattern.get("path")
            if not path:
                # узор-стикер рисуем тем же путём, что и обычный TL-узор
                document = self._resolve_document(pattern.get("doc_id"))
                return self._document_view(ctx, document, size, color) if document else None
            if BitmapFactory is None or ImageView is None:
                return None
            try:
                bitmap = BitmapFactory.decodeFile(str(path))
                if bitmap is None:
                    return None
                view = ImageView(ctx)
                view.setImageBitmap(bitmap)
                try:
                    view.setScaleType(ImageView.ScaleType.CENTER_CROP)
                except Exception:
                    pass
                if color is not None:
                    try:
                        view.setColorFilter(color)
                    except Exception:
                        pass
                return view
            except Exception:
                return None
        return self._document_view(ctx, self._document_of(pattern), size, color)

    def _document_view(self, ctx, document, size, color=None):
        """BackupImageView с TL-документом — и для узора-стикера, и для TL-узора."""
        if document is None or BackupImageView is None or ImageLocation is None:
            return None
        try:
            view = BackupImageView(ctx)
            location = ImageLocation.getForDocument(document)
            if location is not None:
                view.setImage(location, "%d_%d" % (size, size), None, 0, document)
            if color is not None:
                try:
                    view.setColorFilter(color)
                except Exception:
                    pass
            return view
        except Exception:
            return None

    def _scatter_pattern(self, ctx, wrap, pattern, color, alpha=0.35):
        """Узор, раскиданный по карточке — как на нативном подарке."""
        if pattern is None:
            return
        positions = (
            (Gravity.LEFT | Gravity.TOP, 18, 26, 26),
            (Gravity.RIGHT | Gravity.TOP, 18, 26, 26),
            (Gravity.LEFT | Gravity.TOP, 56, 96, 20),
            (Gravity.RIGHT | Gravity.TOP, 56, 96, 20),
            (Gravity.LEFT | Gravity.CENTER_VERTICAL, 12, 0, 24),
            (Gravity.RIGHT | Gravity.CENTER_VERTICAL, 12, 0, 24),
            (Gravity.CENTER_HORIZONTAL | Gravity.TOP, 0, 16, 20),
            (Gravity.LEFT | Gravity.BOTTOM, 26, 60, 22),
            (Gravity.RIGHT | Gravity.BOTTOM, 26, 60, 22),
            (Gravity.CENTER_HORIZONTAL | Gravity.BOTTOM, 0, 24, 18),
        )
        for gravity, mx, my, size in positions:
            try:
                dp_size = AndroidUtilities.dp(size)
                view = self._pattern_view(ctx, pattern, dp_size, color)
                if view is None:
                    return
                try:
                    view.setAlpha(alpha)
                except Exception:
                    pass
                lp = FrameLayout.LayoutParams(dp_size, dp_size, gravity)
                lp.leftMargin = lp.rightMargin = AndroidUtilities.dp(mx)
                lp.topMargin = lp.bottomMargin = AndroidUtilities.dp(my)
                wrap.addView(view, lp)
            except Exception:
                continue

    def _fill_backdrop_rect(self, wrap, backdrop, radius=10):
        try:
            gd = GradientDrawable()
            gd.setCornerRadius(AndroidUtilities.dp(radius))
            center, edge, _ = self._bd_colors(backdrop)
            if center is not None and edge is not None and jarray is not None:
                gd.setGradientType(GradientDrawable.RADIAL_GRADIENT)
                gd.setGradientRadius(AndroidUtilities.dp(46))
                gd.setColors(jarray(jint)([center, edge]))
            else:
                gd.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
            wrap.setBackground(gd)
        except Exception:
            pass

    def _add_doc(self, ctx, wrap, doc, size):
        try:
            if doc is None or BackupImageView is None or ImageLocation is None:
                return
            image = BackupImageView(ctx)
            location = ImageLocation.getForDocument(doc)
            if location is not None:
                image.setImage(location, "%d_%d" % (size, size), None, 0, doc)
            try:
                image.startAnimation()
            except Exception:
                pass
            wrap.addView(image, FrameLayout.LayoutParams(size, size, Gravity.CENTER))
        except Exception:
            pass

    # ==================================================================
    # предпросмотр как в профиле
    # ==================================================================

    def _open_preview(self):
        if BottomSheet is None:
            self._toast("UI недоступен")
            return
        if not self._selection():
            self._toast("Сначала собери NFT в конструкторе")
            return
        self._load_attrs(self._show_preview)

    def _show_preview(self, models, patterns, backdrops):
        ctx = self._context()
        if ctx is None:
            return
        model = self._restore(models, "model")
        pattern = self._restore(patterns, "pattern")
        backdrop = self._restore(backdrops, "backdrop")
        try:
            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            pad = AndroidUtilities.dp(16)
            col.setPadding(pad, pad, pad, AndroidUtilities.dp(24))

            card = FrameLayout(ctx)
            center, edge, pattern_color = self._bd_colors(backdrop)
            gd = GradientDrawable()
            gd.setCornerRadius(AndroidUtilities.dp(16))
            if center is not None and edge is not None and jarray is not None:
                gd.setGradientType(GradientDrawable.RADIAL_GRADIENT)
                gd.setGradientRadius(AndroidUtilities.dp(120))
                gd.setColors(jarray(jint)([center, edge]))
            else:
                gd.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
            card.setBackground(gd)
            self._scatter_pattern(ctx, card, pattern, pattern_color, alpha=0.45)
            self._add_doc(ctx, card, self._document_of(model), AndroidUtilities.dp(110))
            clp = LinearLayout.LayoutParams(AndroidUtilities.dp(200), AndroidUtilities.dp(200))
            clp.gravity = Gravity.CENTER_HORIZONTAL
            col.addView(card, clp)

            title = TextView(ctx)
            title.setGravity(Gravity.CENTER)
            title.setText("%s #%s" % (self._title(), self._num()))
            title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
            title.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
            try:
                title.setTypeface(AndroidUtilities.bold())
            except Exception:
                pass
            tlp = LinearLayout.LayoutParams(-1, -2)
            tlp.topMargin = AndroidUtilities.dp(12)
            col.addView(title, tlp)

            for kind, obj in (("model", model), ("backdrop", backdrop), ("pattern", pattern)):
                row = TextView(ctx)
                row.setGravity(Gravity.CENTER)
                row.setText("%s: %s" % (KIND_RU[kind].capitalize(),
                                        self._display_name(kind, obj, self._selection().get(kind))))
                row.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
                row.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
                col.addView(row, LinearLayout.LayoutParams(-1, -2))

            add = self._pill(ctx, "Добавить в профиль",
                             Theme.getColor(Theme.key_featuredStickers_addButton),
                             lambda v: self._add_with_attrs(models, patterns, backdrops))
            alp = LinearLayout.LayoutParams(-1, AndroidUtilities.dp(46))
            alp.topMargin = AndroidUtilities.dp(18)
            col.addView(add, alp)

            builder = BottomSheet.Builder(ctx)
            builder.setCustomView(col)
            self._sheet = builder.create()
            self._show_sheet_animated(self._sheet, col)
        except Exception as error:
            self._toast("превью: " + repr(error)[:140])

    # ==================================================================
    # сохранение выбора
    # ==================================================================

    def _save_selection_only(self, state):
        self._store_state(state)
        self._toast("Выбор сохранён")

    def _save_and_add(self, state):
        self._store_state(state)
        self._close_sheet()
        self._open_preview_to_add()

    def _store_state(self, state):
        # дополняем прошлый выбор, а не затираем его — сюда приходят и частичные правки
        selection = dict(self._selection())
        for kind in ("model", "pattern", "backdrop"):
            obj = state.get(kind)
            if obj is None:
                continue
            if kind == "backdrop":
                # из нативной сетки свой фон приходит клоном TL-атрибута —
                # возвращаем его в свой вид, иначе в пуле его потом не найти
                obj = self._match_custom_backdrop(obj) or obj
            elif kind == "pattern":
                obj = self._match_custom_pattern(obj) or obj
            if isinstance(obj, dict):
                entry = dict(obj)
                entry.pop("placeholder", None)
            else:
                entry = {"id": self._attr_id(obj), "name": self._raw_name(obj),
                         "rarity": self._rarity_of(obj)}
                if kind == "backdrop":
                    for key, field in (("center", "center_color"), ("edge", "edge_color"),
                                       ("pattern_color", "pattern_color")):
                        entry[key] = self._read_color(obj, field)
            selection[kind] = entry
        self._save_selection(selection)

    def _restore(self, pool, kind):
        """Ранее выбранный вариант: свой (dict) или TL-атрибут по id / имени."""
        stored = self._selection().get(kind)
        if not stored:
            return None
        if stored.get("custom"):
            # сохранённый в списке фон берём из списка (мог быть переименован),
            # применённый без сохранения — как есть
            for item in self._custom_backdrops():
                if str(item.get("id") or "") and str(item.get("id")) == str(stored.get("id") or ""):
                    option = dict(item)
                    option["custom"] = stored.get("custom")
                    return option
            return dict(stored)
        wanted_id = stored.get("id")
        for attr in (pool or []):
            try:
                if wanted_id and self._attr_id(attr) == wanted_id:
                    return attr
            except Exception:
                continue
        wanted_name = stored.get("name")
        for attr in (pool or []):
            if wanted_name and self._raw_name(attr) == wanted_name:
                return attr
        if kind == "backdrop" and (stored.get("center") or stored.get("edge")):
            # выбранного фона в пуле нет (другой базовый подарок, свой клон) —
            # рисуем по сохранённым цветам, иначе карточка останется пустой
            fallback = dict(stored)
            fallback["custom"] = "backdrop"
            return fallback
        return None

    def _edit_title(self, state):
        self._input_dialog("Название NFT", self._title(), lambda text: (
            self.set_setting("nft_title", text.strip() or DEFAULT_TITLE, reload_settings=True),
            self._refresh_state(state)))

    def _edit_num(self, state):
        self._input_dialog("Номер экземпляра", str(self._num()), lambda text: (
            self.set_setting("nft_num", str(self._to_int(text, 1)), reload_settings=True),
            self._refresh_state(state)), numeric=True)

    def _refresh_state(self, state):
        refresh = state.get("refresh") if isinstance(state, dict) else None
        if refresh:
            try:
                run_on_ui_thread(refresh)
            except Exception:
                refresh()

    # ==================================================================
    # сборка TL_starGiftUnique + TL_savedStarGift
    # ==================================================================

    def _my_uid(self):
        try:
            from org.telegram.messenger import UserConfig
            return int(UserConfig.getInstance(UserConfig.selectedAccount).getClientUserId())
        except Exception:
            return 0

    def _jfield(self, obj, name):
        """Чтение поля с обходом иерархии классов (приватные тоже)."""
        if obj is None:
            return None
        try:
            value = getattr(obj, name, None)
            if value is not None:
                return value
        except Exception:
            pass
        try:
            cls = obj.getClass()
            while cls is not None:
                try:
                    field = cls.getDeclaredField(name)
                    field.setAccessible(True)
                    return field.get(obj)
                except Exception:
                    cls = cls.getSuperclass()
        except Exception:
            pass
        return None

    def _jset(self, obj, name, value):
        if obj is None:
            return False
        try:
            obj.__setattr__(name, value)
            return True
        except Exception:
            pass
        try:
            cls = obj.getClass()
            while cls is not None:
                try:
                    field = cls.getDeclaredField(name)
                    field.setAccessible(True)
                    field.set(obj, value)
                    return True
                except Exception:
                    cls = cls.getSuperclass()
        except Exception:
            pass
        return False

    def _clone_attr(self, attr, custom_name=""):
        """Копия TL-атрибута со своим именем — живой объект не трогаем."""
        if attr is None or isinstance(attr, dict):
            return None
        clone = None
        try:
            clone = attr.getClass().newInstance()
            cls = attr.getClass()
            while cls is not None:
                for field in cls.getDeclaredFields():
                    try:
                        modifiers = field.getModifiers()
                        if modifiers & 0x8 or modifiers & 0x10:   # static / final
                            continue
                        field.setAccessible(True)
                        field.set(clone, field.get(attr))
                    except Exception:
                        continue
                cls = cls.getSuperclass()
        except Exception:
            clone = None
        target = clone if clone is not None else attr
        if custom_name:
            self._jset(target, "name", str(custom_name))
        return target

    def _preset_for(self, name):
        """Разным фонам — разные запасные градиенты, иначе всё станет одинаковым."""
        seed = sum(ord(ch) for ch in str(name or "")) if name else 0
        return GRADIENT_PRESETS[seed % len(GRADIENT_PRESETS)]

    def _read_color(self, attr, name):
        """Цвет атрибута: сначала обычным доступом, потом рефлексией."""
        for getter in (lambda: getattr(attr, name, 0), lambda: self._jfield(attr, name)):
            try:
                value = int(getter() or 0)
            except Exception:
                value = 0
            if value & 0xFFFFFF:
                return value
        return 0

    def _fix_backdrop_colors(self, attr):
        """Нулевой цвет = прозрачный = чёрная карточка. Добиваем альфу, а нули
        заменяем пресетом, выбранным по имени фона."""
        if attr is None:
            return attr
        preset = self._preset_for(self._raw_name(attr))
        defaults = {"center_color": preset[1], "edge_color": preset[2],
                    "pattern_color": preset[3], "text_color": 0xFFFFFF}
        for name, fallback in defaults.items():
            value = self._read_color(attr, name)
            if value & 0xFFFFFF == 0:
                value = fallback
            self._jset(attr, name, self._col(0xFF000000 | (value & 0xFFFFFF)))
        return attr

    def _find_base_gift(self, gift_id):
        try:
            gift_id = int(gift_id or 0)
        except Exception:
            return None
        if gift_id <= 0:
            return None
        for gift in self._catalog_list():
            try:
                if int(getattr(gift, "id", 0) or 0) == gift_id:
                    return gift
            except Exception:
                continue
        return None

    def _copy_availability(self, gift, base_gift, num):
        """Без этих полей клиент считает подарок «пустым» и не рисует карточку."""
        def _read(obj, names):
            for name in names:
                try:
                    value = int(getattr(obj, name, 0) or 0)
                    if value > 0:
                        return value
                except Exception:
                    continue
            return 0

        total = issued = 0
        if base_gift is not None:
            total = _read(base_gift, ["availability_total", "total", "limited_count"])
            issued = _read(base_gift, ["availability_issued", "issued"])
        if total <= 0:
            total = 10000
        if issued <= 0:
            issued = min(int(num or 1), int(total))
        for name in ("availability_total", "total"):
            if self._jset(gift, name, int(total)):
                break
        for name in ("availability_issued", "issued"):
            if self._jset(gift, name, int(issued)):
                break
        self._jset(gift, "availability_remains", max(int(total) - int(issued), 0))
        self._jset(gift, "limited", True)

    def _backdrop_attr(self, backdrop, pool):
        """Свой градиент → клон настоящего backdrop-атрибута с моими цветами."""
        if backdrop is None:
            return None
        if not isinstance(backdrop, dict):
            return self._fix_backdrop_colors(
                self._clone_attr(backdrop, self._custom_name("backdrop")))
        donor = pool[0] if pool else None
        clone = self._clone_attr(donor, "")
        if clone is None:
            return None
        name = self._custom_name("backdrop") or str(backdrop.get("name") or "Свой градиент")
        self._jset(clone, "name", name)
        self._jset(clone, "center_color", int(backdrop.get("center") or 0))
        self._jset(clone, "edge_color", int(backdrop.get("edge") or 0))
        self._jset(clone, "pattern_color", int(backdrop.get("pattern_color") or 0xFFFFFF))
        self._jset(clone, "text_color", int(backdrop.get("pattern_color") or 0xFFFFFF))
        return clone

    def _pattern_attr(self, pattern, pool):
        """Свой узор → клон настоящего pattern-атрибута с моим документом.
        У стикера и эмодзи document есть, у файла с диска — нет, поэтому в
        профиль уезжает только первый."""
        if pattern is None:
            return None
        if not isinstance(pattern, dict):
            return self._clone_attr(pattern, self._custom_name("pattern"))
        document = self._document_of(pattern)
        if document is None:
            return None
        donor = None
        for attr in (pool or []):
            if self._kind_of(attr) == "pattern":
                donor = attr
                break
        clone = self._clone_attr(donor, "")
        if clone is None:
            return None
        self._jset(clone, "name", self._custom_name("pattern")
                   or str(pattern.get("name") or "Свой узор"))
        self._jset(clone, "document", document)
        doc_id = self._to_int(pattern.get("doc_id"), 0) or self._doc_id_of(document)
        if doc_id:
            for field in ("document_id", "documentId"):
                if self._jset(clone, field, int(doc_id)):
                    break
        return clone

    def _build_saved_gift(self, model_a, pattern_a, backdrop_a, backdrop_pool=None,
                          pattern_pool=None):
        try:
            ArrayList = jclass("java.util.ArrayList")
            Unique = jclass("org.telegram.tgnet.tl.TL_stars$TL_starGiftUnique")
            gift = Unique()

            uid = random.randint(100000000, 999999999)
            title = self._title()
            num = self._num()

            base_id = self._to_int(self.get_setting("base_gift_id", 0), 0)
            base_gift = self._find_base_gift(base_id)

            self._jset(gift, "id", uid)
            self._jset(gift, "num", num)
            self._jset(gift, "title", title)
            self._jset(gift, "slug", title.replace(" ", "") + "-" + str(num))
            if base_id > 0:
                self._jset(gift, "gift_id", base_id)
            if self.get_setting("set_owner", False):
                self._jset(gift, "owner_id", self._my_uid())

            model = self._clone_attr(model_a, self._custom_name("model"))
            pattern = self._pattern_attr(pattern_a, pattern_pool or [])
            backdrop = self._backdrop_attr(backdrop_a, backdrop_pool or [])

            if pattern is None and isinstance(pattern_a, dict):
                self._toast("Фото узора в профиль не попадёт — выбери стикер или эмодзи")

            # порядок как у сервера: модель, узор, фон
            attributes = ArrayList()
            for attr in (model, pattern, backdrop):
                if attr is not None:
                    attributes.add(attr)
            self._jset(gift, "attributes", attributes)

            document = self._document_of(model)
            if document is None and base_gift is not None:
                document = getattr(base_gift, "sticker", None) or getattr(base_gift, "document", None)
            if document is not None:
                self._jset(gift, "document", document)
                self._jset(gift, "sticker", document)

            self._copy_availability(gift, base_gift, num)

            Saved = jclass("org.telegram.tgnet.tl.TL_stars$TL_savedStarGift")
            saved = Saved()
            self._jset(saved, "gift", gift)
            self._jset(saved, "saved_id", int(uid))
            self._jset(saved, "date", int(time.time()))
            self._jset(saved, "unsaved", False)
            self._jset(saved, "name_hidden", False)
            self._jset(saved, "pinned_to_top", bool(self.get_setting("pin_to_top", False)))

            b64 = self._serialize(saved)
            if not b64:
                return None, "", 0
            self._saved_cache[uid] = saved
            self._check_roundtrip(b64)
            return saved, b64, uid
        except Exception as error:
            self.log("build: " + repr(error))
            self._toast("сборка не удалась: " + repr(error)[:110])
            return None, "", 0

    def _describe_gift(self, saved):
        """Строки-описания атрибутов подарка — для диагностики отрисовки."""
        lines = []
        try:
            gift = getattr(saved, "gift", None)
            if gift is None:
                return ["gift: нет"]
            lines.append("title: %s #%s" % (getattr(gift, "title", "?"), getattr(gift, "num", "?")))
            lines.append("issued/total: %s/%s" % (getattr(gift, "availability_issued", "?"),
                                                  getattr(gift, "availability_total", "?")))
            attrs = getattr(gift, "attributes", None)
            count = int(attrs.size()) if attrs is not None else 0
            lines.append("attributes: %d" % count)
            for index in range(count):
                attr = attrs.get(index)
                kind = str(attr.getClass().getSimpleName())
                name = self._raw_name(attr)
                if "ackdrop" in kind:
                    lines.append("· %s «%s» center=#%06X edge=#%06X pattern=#%06X" % (
                        kind, name,
                        int(getattr(attr, "center_color", 0) or 0) & 0xFFFFFF,
                        int(getattr(attr, "edge_color", 0) or 0) & 0xFFFFFF,
                        int(getattr(attr, "pattern_color", 0) or 0) & 0xFFFFFF))
                else:
                    has_doc = getattr(attr, "document", None) is not None
                    lines.append("· %s «%s» document=%s" % (kind, name, "есть" if has_doc else "НЕТ"))
        except Exception as error:
            lines.append("ошибка разбора: " + repr(error)[:90])
        return lines

    def _check_roundtrip(self, b64):
        """Проверяем, что после сериализации фон и узор не потерялись."""
        try:
            restored = self._deserialize(b64)
            if restored is None:
                self._toast("Подарок не читается обратно — покажи «Диагностику»")
                return
            gift = getattr(restored, "gift", None)
            attrs = getattr(gift, "attributes", None) if gift is not None else None
            count = int(attrs.size()) if attrs is not None else 0
            kinds = set()
            for index in range(count):
                kinds.add(str(attrs.get(index).getClass().getSimpleName()).lower())
            missing = []
            if not any("backdrop" in k for k in kinds):
                missing.append("фон")
            if not any(("pattern" in k or "symbol" in k) for k in kinds):
                missing.append("узор")
            if missing:
                self._toast("После сериализации потерялось: " + ", ".join(missing))
            self.log("roundtrip attrs=%d kinds=%s" % (count, ",".join(sorted(kinds))))
        except Exception as error:
            self.log("roundtrip: " + repr(error))

    def _show_diagnostics(self):
        """Что реально лежит в последнем добавленном NFT."""
        entries = self._entries()
        if not entries:
            self._toast("Сначала добавь NFT в профиль")
            return
        entry = entries[-1]
        saved = self._deserialize(entry.get("b64"), entry.get("uid"))
        lines = ["uid: %s" % entry.get("uid")] + self._describe_gift(saved)
        text = "\n".join(lines)
        self.log("diagnostics:\n" + text)
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            self._toast(text[:180])
            return
        try:
            builder = AlertDialogBuilder(ctx)
            builder.set_title("Диагностика NFT")
            builder.set_message(text)
            builder.set_positive_button("OK", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception:
            self._toast(text[:180])

    def _serialize(self, saved):
        try:
            SerializedData = jclass("org.telegram.tgnet.SerializedData")
            try:
                size = int(saved.getObjectSize())
            except Exception:
                size = 8192
            stream = SerializedData(max(size, 256))
            saved.serializeToStream(stream)
            raw = bytes((int(b) & 0xFF) for b in stream.toByteArray())
            return base64.b64encode(raw).decode("ascii")
        except Exception as error:
            self.log("serialize: " + repr(error))
            return ""

    def _deserialize(self, b64, uid=0):
        try:
            uid = int(uid or 0)
        except Exception:
            uid = 0
        if uid and uid in self._saved_cache:
            return self._saved_cache[uid]
        try:
            SerializedData = jclass("org.telegram.tgnet.SerializedData")
            Saved = jclass("org.telegram.tgnet.tl.TL_stars$TL_savedStarGift")
            raw = base64.b64decode(b64)

            def _stream():
                try:
                    return SerializedData(raw)
                except Exception:
                    return SerializedData(jarray(jbyte)(raw))

            stream = _stream()
            try:
                constructor = stream.readInt32(False)
            except Exception:
                constructor = 0
            obj = None
            try:
                obj = Saved.TLdeserialize(stream, constructor, False)
            except Exception:
                obj = None
            if obj is None:
                stream = _stream()
                try:
                    stream.readInt32(False)
                except Exception:
                    pass
                obj = Saved()
                obj.readParams(stream, False)
            if obj is not None and uid:
                self._saved_cache[uid] = obj
            return obj
        except Exception as error:
            self.log("deserialize: " + repr(error))
            return None

    # ==================================================================
    # добавление в профиль
    # ==================================================================

    def _add_to_profile(self):
        if jclass is None:
            self._toast("Java недоступна")
            return
        if not self._selection():
            self._toast("Сначала собери NFT в конструкторе")
            return
        self._load_attrs(self._add_with_attrs)

    def _add_with_attrs(self, models, patterns, backdrops):
        model = self._restore(models, "model")
        pattern = self._restore(patterns, "pattern")
        backdrop = self._restore(backdrops, "backdrop")
        if model is None and backdrop is None:
            self._toast("Не нашёл сохранённые характеристики")
            return

        saved, b64, uid = self._build_saved_gift(model, pattern, backdrop, backdrops, patterns)
        if not b64:
            return

        entries = self._entries()
        entries.append({
            "uid": uid,
            "b64": b64,
            "title": self._title(),
            "num": self._num(),
            "model_name": self._display_name("model", model),
            "backdrop_name": self._display_name("backdrop", backdrop),
            "pattern_name": self._display_name("pattern", pattern),
        })
        self._save_entries(entries)

        injected = self._inject_live(saved)
        self._notify_profile()
        self._toast("NFT добавлен в профиль" + (" ✓" if injected else " — открой профиль заново"))

    # ==================================================================
    # подстановка в ответ getSavedStarGifts
    # ==================================================================

    def pre_request_hook(self, request_name, account, request):
        try:
            if "savedstargifts" in str(request_name or "").lower():
                self._last_request_self = self._request_is_self(request)
        except Exception:
            self._last_request_self = True
        return HookResult()

    def _request_is_self(self, request):
        peer = getattr(request, "peer", None)
        if peer is None:
            return True
        try:
            if "self" in str(peer.getClass().getSimpleName()).lower():
                return True
        except Exception:
            pass
        try:
            user_id = int(getattr(peer, "user_id", 0) or 0)
            my_uid = self._my_uid()
            if user_id and my_uid:
                return user_id == my_uid
        except Exception:
            pass
        return False

    def post_request_hook(self, request_name, account, response, error):
        try:
            if error is not None or response is None:
                return HookResult()
            if "savedstargifts" not in str(request_name or "").lower():
                return HookResult()
            if not self.get_setting("show_in_profile", True):
                return HookResult()
            if self.get_setting("only_self", True) and not getattr(self, "_last_request_self", True):
                return HookResult()
            self._inject_into_response(response)
        except Exception as hook_error:
            self.log("post_request_hook: " + repr(hook_error))
        return HookResult()

    def _inject_into_response(self, response):
        entries = self._entries()
        if not entries:
            return
        gifts = self._response_gifts(response)
        if gifts is None:
            return

        existing = set()
        try:
            for i in range(int(gifts.size())):
                inner = getattr(gifts.get(i), "gift", None)
                if inner is not None:
                    existing.add(int(getattr(inner, "id", 0) or 0))
        except Exception:
            pass

        added = 0
        for entry in entries:
            try:
                uid = int(entry.get("uid") or 0)
                if uid and uid in existing:
                    continue
                saved = self._deserialize(entry.get("b64"), uid)
                if saved is None:
                    continue
                gifts.add(0, saved)
                added += 1
            except Exception:
                continue

        if added:
            self._bump_count(response, added)

    def _response_gifts(self, response):
        try:
            gifts = getattr(response, "gifts", None)
            if gifts is not None and hasattr(gifts, "size"):
                return gifts
        except Exception:
            pass
        try:
            cls = response.getClass()
            while cls is not None:
                for field in cls.getDeclaredFields():
                    try:
                        field.setAccessible(True)
                        value = field.get(response)
                        if value is None:
                            continue
                        if "ArrayList" in str(value.getClass().getName()):
                            return value
                    except Exception:
                        continue
                cls = cls.getSuperclass()
        except Exception:
            pass
        return None

    def _bump_count(self, response, added):
        for name in ("count", "total_count", "totalCount"):
            try:
                current = int(getattr(response, name, 0) or 0)
            except Exception:
                continue
            if current >= 0 and self._jset(response, name, current + added):
                return

    # ==================================================================
    # живой кэш StarsController
    # ==================================================================

    def _gift_lists(self):
        found = []
        controller = self._stars_controller()
        if controller is None:
            return found
        try:
            for field in controller.getClass().getDeclaredFields():
                try:
                    field.setAccessible(True)
                    value = field.get(controller)
                except Exception:
                    continue
                if value is None:
                    continue
                name = str(value.getClass().getName())
                if "GiftsList" in name:
                    found.append(value)
                    continue
                if "Map" in name:
                    try:
                        for key in value.keySet().toArray():
                            item = value.get(key)
                            if item is not None and "GiftsList" in str(item.getClass().getName()):
                                found.append(item)
                    except Exception:
                        continue
        except Exception:
            pass
        return found

    def _list_gifts_field(self, gift_list):
        try:
            gifts = getattr(gift_list, "gifts", None)
            if gifts is not None and hasattr(gifts, "size"):
                return gifts
        except Exception:
            pass
        try:
            cls = gift_list.getClass()
            while cls is not None:
                for field in cls.getDeclaredFields():
                    try:
                        field.setAccessible(True)
                        value = field.get(gift_list)
                        if value is not None and "ArrayList" in str(value.getClass().getName()):
                            return value
                    except Exception:
                        continue
                cls = cls.getSuperclass()
        except Exception:
            pass
        return None

    def _inject_live(self, saved):
        if saved is None:
            return False
        injected = False
        for gift_list in self._gift_lists():
            gifts = self._list_gifts_field(gift_list)
            if gifts is None:
                continue
            try:
                gifts.add(0, saved)
                injected = True
            except Exception:
                continue
            for name in ("totalCount", "total_count", "count"):
                try:
                    current = int(getattr(gift_list, name, 0) or 0)
                except Exception:
                    continue
                if self._jset(gift_list, name, current + 1):
                    break
        return injected

    def _remove_live(self, uid):
        if not uid:
            return
        for gift_list in self._gift_lists():
            gifts = self._list_gifts_field(gift_list)
            if gifts is None:
                continue
            try:
                for index in range(int(gifts.size()) - 1, -1, -1):
                    inner = getattr(gifts.get(index), "gift", None)
                    if inner is not None and int(getattr(inner, "id", 0) or 0) == int(uid):
                        gifts.remove(index)
            except Exception:
                continue

    def _notify_profile(self):
        try:
            from org.telegram.messenger import NotificationCenter, UserConfig
            center = NotificationCenter.getInstance(UserConfig.selectedAccount)
            uid = self._my_uid()
            for name in ("starUserGiftsLoaded", "starGiftsLoaded", "userInfoDidLoad"):
                event = getattr(NotificationCenter, name, None)
                if event is None:
                    continue
                try:
                    run_on_ui_thread(lambda e=event: center.postNotificationName(
                        e, *([uid] if uid else [])))
                except Exception:
                    continue
        except Exception as error:
            self.log("notify: " + repr(error))

    # ==================================================================
    # утилиты
    # ==================================================================

    def _num(self):
        return self._to_int(self.get_setting("nft_num", "1"), 1)

    def _to_int(self, value, default=0):
        try:
            return int(str(value).strip())
        except Exception:
            return default

    def _kind_of(self, obj):
        if isinstance(obj, dict):
            custom = obj.get("custom")
            return "backdrop" if custom == "backdrop" else ("pattern" if custom == "pattern" else None)
        try:
            cls = str(obj.getClass().getSimpleName()).lower()
        except Exception:
            return None
        if "model" in cls:
            return "model"
        if "backdrop" in cls:
            return "backdrop"
        if "pattern" in cls or "symbol" in cls:
            return "pattern"
        if "stargift" in cls:          # базовый подарок из каталога
            return "gift"
        return None

    def _same_option(self, a, b):
        if a is None or b is None:
            return False
        if isinstance(a, dict) or isinstance(b, dict):
            if not (isinstance(a, dict) and isinstance(b, dict)):
                return False
            if a.get("create") or b.get("create"):
                return False           # кнопка «Создать» никогда не выглядит выбранной
            if a.get("id") or b.get("id"):
                return a.get("id") == b.get("id")
            return a.get("custom") == b.get("custom")
        return a is b

    def _raw_name(self, obj):
        if obj is None:
            return ""
        if isinstance(obj, dict):
            return str(obj.get("name") or "")
        # getattr на приватном поле отдаёт пусто — тогда идём рефлексией,
        # иначе все фоны становятся безымянными и получают один запасной пресет
        for getter in (lambda: getattr(obj, "name", ""), lambda: self._jfield(obj, "name")):
            try:
                name = str(getter() or "")
            except Exception:
                name = ""
            if name:
                return name
        return ""

    def _rarity_of(self, obj):
        if obj is None:
            return 0.0
        if isinstance(obj, dict):
            try:
                return float(obj.get("rarity") or 0.0)
            except Exception:
                return 0.0
        # у части сборок поле приватное — читаем и рефлексией
        for name in ("rarity_permille", "rarityPermille"):
            for getter in (lambda n=name: getattr(obj, n, 0), lambda n=name: self._jfield(obj, n)):
                try:
                    value = int(getter() or 0)
                except Exception:
                    value = 0
                if value:
                    return value / 10.0
        return 0.0

    def _rarity_text(self, obj):
        rarity = self._rarity_of(obj)
        return ("%.1f%%" % rarity) if rarity else "—"

    def _total_rarity(self, state):
        total = 0.0
        for kind in ("model", "backdrop", "pattern"):
            total += self._rarity_of(state.get(kind))
        return total

    def _attr_id(self, attr):
        if isinstance(attr, dict):
            return "custom:%s:%s" % (attr.get("custom") or "", attr.get("id") or "")
        # только рефлексией: на приватных полях getattr отдаёт 0, и тогда все
        # атрибуты получают один и тот же id — восстановление возвращает первый
        for field in ("document_id", "documentId", "backdrop_id", "backdropId", "id"):
            value = self._to_int(self._jfield(attr, field), 0)
            if value:
                return value
        name = self._raw_name(attr)
        return ("n:" + name) if name else 0

    def _col(self, argb):
        argb &= 0xFFFFFFFF
        return argb - 0x100000000 if argb >= 0x80000000 else argb

    def _argb_signed(self, color):
        value = 0xFF000000 | (int(color) & 0xFFFFFF)
        if value >= 0x80000000:
            value -= 0x100000000
        return int(value)

    def _cell_bg_color(self, selected):
        if selected:
            base = Theme.getColor(Theme.key_featuredStickers_addButton) & 0xFFFFFF
            return self._col(0x55000000 | base)
        return Theme.getColor(Theme.key_windowBackgroundGray)

    def _context(self):
        try:
            fragment = get_last_fragment()
            return fragment.getParentActivity() if fragment else None
        except Exception:
            return None

    def _ripple_bg(self, content, color=None):
        try:
            RippleDrawable = jclass("android.graphics.drawable.RippleDrawable")
            ColorStateList = jclass("android.content.res.ColorStateList")
            ripple = int(color if color is not None
                         else Theme.getColor(Theme.key_featuredStickers_addButton))
            ripple = self._col(0x33000000 | (ripple & 0x00FFFFFF))
            return RippleDrawable(ColorStateList.valueOf(ripple), content, None)
        except Exception:
            return content

    def _pill(self, ctx, text, color, on_click):
        view = TextView(ctx)
        view.setText(text)
        view.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
        view.setTextColor(color)
        view.setGravity(Gravity.CENTER)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(22))
        try:
            background.setColor(self._col(0x22000000 | (color & 0xFFFFFF)))
        except Exception:
            background.setColor(Theme.getColor(Theme.key_windowBackgroundGray))
        view.setBackground(self._ripple_bg(background, color))
        view.setOnClickListener(self._click(on_click))
        return view

    def _glass_pill(self, ctx, text, on_click):
        view = TextView(ctx)
        view.setText(text)
        view.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14)
        view.setTextColor(self._argb_signed(0xFFFFFF))
        view.setGravity(Gravity.CENTER)
        view.setPadding(AndroidUtilities.dp(14), 0, AndroidUtilities.dp(14), 0)
        background = GradientDrawable()
        background.setCornerRadius(AndroidUtilities.dp(17))
        background.setColor(self._col(0x40FFFFFF))
        view.setBackground(self._ripple_bg(background, self._argb_signed(0xFFFFFF)))
        view.setOnClickListener(self._click(on_click))
        return view

    def _round_button(self, ctx, glyph, on_click):
        view = TextView(ctx)
        view.setText(glyph)
        view.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 17)
        view.setTextColor(self._argb_signed(0xFFFFFF))
        view.setGravity(Gravity.CENTER)
        background = GradientDrawable()
        background.setShape(GradientDrawable.OVAL)
        background.setColor(self._col(0x40FFFFFF))
        view.setBackground(self._ripple_bg(background, self._argb_signed(0xFFFFFF)))
        view.setOnClickListener(self._click(on_click))
        return view

    def _click(self, fn, feedback=True):
        plugin = self

        def _handler(view):
            try:
                if feedback:
                    plugin._tap_feedback(view)
                fn(view)
            except Exception as error:
                plugin._toast("click: " + repr(error)[:120])
                plugin.log("click: " + repr(error))

        if OnClickListener is not None:
            return OnClickListener(_handler)

        class _Listener(dynamic_proxy(View.OnClickListener)):
            def onClick(self2, view):
                _handler(view)

        return _Listener()

    def _tap_feedback(self, view):
        if view is None:
            return
        try:
            view.animate().cancel()
            view.animate().alpha(0.68).setDuration(55).start()
            run_on_ui_thread(lambda: view.animate().alpha(1.0).setDuration(130).start(), 60)
        except Exception:
            pass

    def _smooth_interp(self):
        try:
            return jclass("android.view.animation.PathInterpolator")(0.4, 0.0, 0.2, 1.0)
        except Exception:
            pass
        try:
            return jclass("android.view.animation.DecelerateInterpolator")(1.6)
        except Exception:
            return None

    def _animate_in(self, view, delay=0, dy_dp=12, duration=250, start_scale=0.975):
        if view is None:
            return
        try:
            view.animate().cancel()
            view.setAlpha(0.0)
            view.setTranslationY(float(AndroidUtilities.dp(dy_dp)))
            view.setScaleX(float(start_scale))
            view.setScaleY(float(start_scale))
            anim = view.animate().alpha(1.0).translationY(0.0).scaleX(1.0).scaleY(1.0) \
                .setStartDelay(int(delay)).setDuration(int(duration))
            interp = self._smooth_interp()
            if interp is not None:
                anim.setInterpolator(interp)
            anim.start()
        except Exception:
            try:
                view.setAlpha(1.0)
                view.setTranslationY(0.0)
            except Exception:
                pass

    def _stagger_children(self, container, base_delay=35, step=42, dy_dp=10):
        if container is None:
            return
        try:
            count = min(int(container.getChildCount() or 0), 18)
        except Exception:
            count = 0
        for index in range(count):
            try:
                self._animate_in(container.getChildAt(index), base_delay + index * step, dy_dp)
            except Exception:
                continue

    def _show_sheet_animated(self, sheet, root=None):
        def _show():
            try:
                if root is not None:
                    root.setAlpha(0.0)
                    root.setTranslationY(float(AndroidUtilities.dp(18)))
                sheet.show()
                if root is not None:
                    anim = root.animate().alpha(1.0).translationY(0.0).setDuration(280)
                    interp = self._smooth_interp()
                    if interp is not None:
                        anim.setInterpolator(interp)
                    anim.start()
            except Exception:
                try:
                    sheet.show()
                except Exception:
                    pass

        try:
            run_on_ui_thread(_show)
        except Exception:
            _show()

    def _input_dialog(self, title, prefill, on_submit, numeric=False):
        ctx = self._context()
        if ctx is None or AlertDialogBuilder is None:
            return
        try:
            container = FrameLayout(ctx)
            edit = EditText(ctx)
            edit.setText(str(prefill or ""))
            try:
                edit.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
                edit.setHintTextColor(Theme.getColor(Theme.key_dialogTextHint))
            except Exception:
                pass
            if numeric:
                edit.setInputType(2)
            params = FrameLayout.LayoutParams(-1, -2)
            margin = AndroidUtilities.dp(20)
            params.leftMargin = params.rightMargin = margin
            edit.setLayoutParams(params)
            container.addView(edit)

            def _ok(dialog, which):
                try:
                    on_submit(str(edit.getText()))
                except Exception as error:
                    self._toast("ввод: " + repr(error)[:110])
                try:
                    dialog.dismiss()
                except Exception:
                    pass

            builder = AlertDialogBuilder(ctx)
            builder.set_title(title)
            builder.set_view(container)
            builder.set_positive_button("Сохранить", _ok)
            builder.set_negative_button("Отмена", lambda d, w: d.dismiss())
            run_on_ui_thread(builder.show)
        except Exception as error:
            self._toast("диалог: " + repr(error)[:110])

    def _close_sheet(self):
        try:
            if getattr(self, "_sheet", None) is not None:
                self._sheet.dismiss()
        except Exception:
            pass
        self._sheet = None

    def _close_catalog(self):
        try:
            if getattr(self, "_catalog_sheet", None) is not None:
                self._catalog_sheet.dismiss()
        except Exception:
            pass
        self._catalog_sheet = None

    def _toast(self, message):
        try:
            if BulletinHelper is not None:
                BulletinHelper.show_info(str(message))
            else:
                self.log(str(message))
        except Exception:
            try:
                self.log(str(message))
            except Exception:
                pass
