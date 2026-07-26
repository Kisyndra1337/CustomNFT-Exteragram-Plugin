# exteraGram Python Plugin SDK — конспект (по plugins.exteragram.app)

SDK 1.4.3.10 · Python 3.11 (Chaquopy v16) · приложение >= 12.8.1
Модули: `base_plugin`, `android_utils`, `client_utils`, `file_utils`, `hook_utils`,
`extera_utils.classes`, `extera_utils.text_formatting`, `ui.settings`, `ui.alert`, `ui.bulletin`

---

## 1. Структура плагина

Файл: `<__id__>.py`, кладётся в `/data/user/0/com.exteragram.messenger/files/plugins/`.
DevServer: порт `42690`, debugpy: `5678`.

Метаданные читаются статически через AST → только литералы, никаких f-строк и вычислений.

```python
__id__ = "hello_world"          # обязателен, 2-32 симв., начинается с буквы, [A-Za-z0-9_-]
__name__ = "Hello World"        # обязателен
__description__ = "..."
__author__ = "@nick"
__version__ = "1.0.0"
__icon__ = "exteraPlugins/1"    # <стикерпак>/<индекс>
__app_version__ = ">=12.8.1"
__sdk_version__ = ">=1.4.3.10"
__requirements__ = ["mpmath", "tinydb"]   # только pure-python wheels
```

## 2. BasePlugin — жизненный цикл

```python
from base_plugin import BasePlugin, AppEvent

class MyPlugin(BasePlugin):
    def on_plugin_load(self):    # регистрация хуков, меню, фоновых задач
        ...
    def on_plugin_unload(self):  # ручная очистка
        ...
    def on_app_event(self, event_type: AppEvent):
        # AppEvent.START / STOP / PAUSE / RESUME
        ...
```

Хранилище: `self.get_setting(key, default)`, `self.set_setting(key, value, reload_settings=False)`,
`self.export_settings()`, `self.import_settings(dict, reload_settings=True)`, `self.log(...)`.

## 3. Хуки Telegram

Регистрация в `on_plugin_load()`:
- `self.add_hook("TL_messages_setTyping")` — для pre/post request
- `self.add_on_send_message_hook()`

```python
def pre_request_hook(self, request_name, account, request) -> HookResult
def post_request_hook(self, request_name, account, response, error) -> HookResult
def on_update_hook(self, update_name, account, update) -> HookResult
def on_updates_hook(self, container_name, account, updates) -> HookResult
def on_send_message_hook(self, account, params) -> HookResult
```

`HookStrategy`: `DEFAULT`, `CANCEL`, `MODIFY`, `MODIFY_FINAL`.
Возврат: `HookResult()` / `HookResult(strategy=HookStrategy.MODIFY, params=params)` /
`HookResult(strategy=HookStrategy.MODIFY, request=request)` / `HookResult(strategy=HookStrategy.CANCEL)`.

Важно: `params.message` может отсутствовать (медиа) — всегда проверять
`isinstance(getattr(params, "message", None), str)`.

## 4. Пункты меню

```python
from base_plugin import MenuItemData, MenuItemType

self.item_id = self.add_menu_item(MenuItemData(
    menu_type=MenuItemType.MESSAGE_CONTEXT_MENU,   # DRAWER_MENU, CHAT_ACTION_MENU, PROFILE_ACTION_MENU
    text="Log Message Info",
    on_click=self.handler,      # handler(context: dict)
    icon="msg_info",
    subtext="Debug helper",
    priority=10,
))
```
Контекст содержит `message` (MessageObject), `user` и т.п. в зависимости от типа меню.

## 5. Настройки (`ui.settings`)

`create_settings(self) -> List[Any]` возвращает список компонентов:

| Компонент | Параметры |
|---|---|
| `Header` | `text` |
| `Divider` | `text?` |
| `Switch` | `key, text, default, subtext, icon, on_change, on_long_click, link_alias` |
| `Selector` | `key, text, default(int), items[list[str]], icon, on_change, ...` |
| `Input` | `key, text, default, subtext, icon, on_change, ...` |
| `EditText` | `key, hint, default, multiline, max_length, mask, on_change` |
| `Text` | `text, subtext, icon, accent, red, on_click, on_long_click, create_sub_fragment, link_alias` |
| `Custom` | `item(UItem) | view(View) | factory(+factory_args), on_click, create_sub_fragment` |
| `SimpleSettingFactory` | `create_view, bind_view, is_clickable, is_shadow, create_item, on_click, on_long_click, attached_view, equals, content_equals` |

`create_sub_fragment=callable` → вложенная страница настроек.

## 6. client_utils

```python
run_on_queue(callable, queue=PLUGINS_QUEUE, delay_ms=0)
get_queue_by_name(name)
# очереди: STAGE_QUEUE, GLOBAL_QUEUE, CACHE_CLEAR_QUEUE, SEARCH_QUEUE,
#          PHONE_BOOK_QUEUE, THEME_QUEUE, EXTERNAL_NETWORK_QUEUE, PLUGINS_QUEUE

send_request(tl_request, callback(response, error))
send_text(peer_id, text, replyToMsg=None, parse_mode=None)   # 'HTML' | 'Markdown'
send_photo(peer_id, path, caption=None, high_quality=False, parse_mode=None)
send_document / send_video / send_audio (peer_id, path, caption=None, parse_mode=None)
send_message({"peer":.., "message":.., "scheduleDate":.., "notify":..})
edit_message(msg_obj, text=None, file_path=None, with_spoiler=False, parse_mode=None)

get_last_fragment(), get_account_instance(), get_messages_controller(),
get_contacts_controller(), get_media_data_controller(), get_connections_manager(),
get_location_controller(), get_notifications_controller(), get_messages_storage(),
get_send_messages_helper(), get_file_loader(), get_secret_chat_helper(),
get_download_controller(), get_notifications_settings(), get_notification_center(),
get_media_controller(), get_user_config()

class MyDelegate(NotificationCenterDelegate):
    def didReceivedNotification(self, id, account, args): ...
get_notification_center().addObserver(delegate, NotificationCenter.didUpdateConnectionState)
```

## 7. android_utils

```python
R(fn)                      # Runnable
OnClickListener(fn)        # fn(view)
OnLongClickListener(fn)    # fn(view) -> bool
run_on_ui_thread(fn, delay=0)
log(data)
copy_to_clipboard(text)
```
Правило: сеть/тяжёлое → `run_on_queue`; UI → `run_on_ui_thread`.

## 8. ui.bulletin — BulletinHelper

`show_info`, `show_error`, `show_success` (message, fragment=None);
`show_simple(text, icon_res_id, fragment)`; `show_two_line(title, subtitle, icon, fragment)`;
`show_with_button(text, icon, button_text, on_click, fragment, duration)`;
`show_undo(text, on_undo, on_action=None, subtitle=None, fragment=None)`;
`show_copied_to_clipboard`, `show_link_copied`, `show_file_saved_to_gallery`,
`show_file_saved_to_downloads(file_type_enum_name, amount, fragment)`.
Длительности: `DURATION_SHORT=1500`, `DURATION_LONG=2750`, `DURATION_PROLONG=5000`.

## 9. ui.alert — AlertDialogBuilder

```python
builder = AlertDialogBuilder(activity, AlertDialogBuilder.ALERT_TYPE_MESSAGE)
# ALERT_TYPE_MESSAGE | ALERT_TYPE_LOADING | ALERT_TYPE_SPINNER
builder.set_title(...); builder.set_message(...)
builder.set_items(["A","B"], lambda bld, which: ...)
builder.set_positive_button("OK", lambda bld, which: bld.dismiss())
builder.set_negative_button(...); builder.set_neutral_button(...)
builder.make_button_red(AlertDialogBuilder.BUTTON_NEGATIVE)
builder.set_view(view, height=-2); builder.set_progress(0..100)
builder.create(); builder.set_cancelable(True); builder.show(); builder.dismiss()
```
Activity: `get_last_fragment().getParentActivity()` (проверять на None).

## 10. hook_utils (рефлексия)

```python
find_class("org.telegram.ui.ActionBar.ActionBar")
get_private_field(obj, "field"); set_private_field(obj, "field", value)
get_static_private_field(clazz, "FIELD"); set_static_private_field(clazz, "FIELD", value)
```

## 11. Xposed-хуки методов

```python
from base_plugin import MethodHook, MethodReplacement, HookFilter, hook_filters

class MyHook(MethodHook):
    def before_hooked_method(self, param):  # param.args[i], param.setResult(x) — пропустить оригинал
        ...
    def after_hooked_method(self, param):   # param.getResult(), param.setResult(x)
        ...

class MyReplace(MethodReplacement):
    def replace_hooked_method(self, param): return None

unhook = self.hook_method(method, MyHook(), priority=10)
self.hook_method(method, before=lambda p: ..., after=lambda p: ...)
unhooks = self.hook_all_methods(clazz, "onMeasure", MyHook())
unhooks = self.hook_all_constructors(clazz, MyHook())
self.unhook_method(unhook)
```
Фильтры: `HookFilter.ArgumentIsNull(i)/ArgumentNotNull(i)/ArgumentIsTrue(i)/ArgumentIsFalse(i)/
ArgumentIsInstanceOf(i, cls)/ArgumentEqual(i, v)/ArgumentNotEqual(i, v)`,
`RESULT_IS_NULL/RESULT_NOT_NULL/RESULT_IS_TRUE/RESULT_IS_FALSE`,
`ResultIsInstanceOf(cls)/ResultEqual(v)/ResultNotEqual(v)`, `Condition("MVEL", object=...)`, `Or(*filters)`.
Передаются через `before_filters=[...]` / декоратор `@hook_filters(...)`.

Типы примитивов для `getDeclaredMethod`: `from java import jint`; `from java.lang import Boolean, Long, String` → `Long.TYPE`, `Boolean.TYPE`.

## 12. Class Proxy (`extera_utils.classes`)

```python
from extera_utils.classes import (Base, java_subclass, joverride, joverload, jmethod,
    jfield, jgetmethod, jsetmethod, jconstructor, jpreconstructor,
    jMVELmethod, jMVELoverride, jclassbuilder, PyObj)

@java_subclass(FrameLayout, SomeInterface, custom_name="MyCell")
class MyCell(Base):
    counter = jfield("int", default=0)

    def on_post_init(self, context): ...      # после создания Java-объекта
    @jpreconstructor(["int"])                 # правка аргументов до Java-конструктора
    def norm(cls, capacity): return [max(0, capacity)]
    @jconstructor(["int"])                    # после Java-конструктора
    def init(self, capacity): ...
    @joverride()
    def onMeasure(self, w, h): return super().onMeasure(w, h)
    @joverload("add", ["java.lang.Object"])
    def add_item(self, v): return super().add_item(v)
    @jmethod("debugLabel", "java.lang.String", ["int"])
    def label(self, v): return f"..."
```
Классовые методы: `.new_instance(*args, init_args=None)`, `.new_java_instance(*args)`,
`.from_java(obj)`, `.java_class()`, `.bind(JavaClass)`; у экземпляра — `.java` / `.this`.

Модификаторы доступа (цепочки): `JA`/`JNA` (private-доступ), `JGS`/`JNGS` (getter/setter),
`JIR`/`JNIR` (игнор результата, chaining), `JS`/`JNS` (безопасная цепочка, сентинел `JNone`).

## 13. file_utils

`get_plugins_dir/get_cache_dir/get_files_dir/get_images_dir/get_videos_dir/get_audios_dir/get_documents_dir()`,
`ensure_dir_exists(path)`, `list_dir(path, recursive=False, include_files=True, include_dirs=False, extensions=None)`,
`write_file(path, content)`, `read_file(path)`, `delete_file(path)`.

## 14. Форматирование текста

```python
from extera_utils.text_formatting import parse_text
parsed = parse_text(text, parse_mode='HTML', is_caption=False)  # -> {'message':..., 'entities':[...]}
```
HTML: `b/strong, i/em, u, s/del/strike, a href, code, pre language, spoiler/tg-spoiler, blockquote, emoji id`.
Markdown: `*bold*, _italic_, __underline__, ~strike~, [t](url), \`code\`, \`\`\`lang, ||spoiler||, > quote`.

## 15. Зависимости (PIP)

Только pure-Python (`-none-any.whl`). Нельзя: numpy, pandas, scipy, cryptography, opencv.
Предустановлено: `beautifulsoup4, debugpy, lxml, packaging, pillow, requests, PyYAML`.
Общая директория `libs` на все плагины → конфликты версий ломают установку.

## 16. Полезные Java-классы

`org.telegram.ui.LaunchActivity`, `ProfileActivity`, `ChatActivity`,
`org.telegram.messenger.MessageObject`, `AndroidUtilities`, `MessagesController`,
`MessagesStorage`, `SendMessagesHelper`, `org.telegram.ui.Cells.ChatMessageCell`,
`org.telegram.ui.Components.BulletinFactory`, `org.telegram.ui.ActionBar.AlertDialog`,
`org.telegram.tgnet.TLRPC`.

## 17. Частые ошибки

1. Забыли зарегистрировать хук в `on_plugin_load()`.
2. Динамические метаданные (AST их не увидит).
3. Не проверили наличие `params.message`.
4. Блокирующие операции в UI-потоке вместо `run_on_queue`.
5. Имя файла не совпадает с `__id__`.
