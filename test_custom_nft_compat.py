"""Совместимость с SDK 1.4.3.3: нет Input/Switch, нет вложенных страниц, нет file_utils."""
import sys, types, importlib.util, ast, os

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins", "custom_nft.py")

def stub(name, **attrs):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod

class _BasePlugin:
    def __init__(self): self._s = {}
    def log(self, m): pass
    def add_hook(self, n): raise Exception("no java")
    def get_setting(self, k, d=None): return self._s.get(k, d)
    def set_setting(self, k, v, reload_settings=False): self._s[k] = v

class _HookResult:
    def __init__(self, strategy=0, **kw): self.strategy = strategy

# --- «старый» ui.settings: только Header/Text/Divider, Text без sub-страниц и без accent/red
class OldText:
    def __init__(self, text, subtext=None, icon=None, on_click=None):
        self.text, self.subtext, self.icon, self.on_click = text, subtext, icon, on_click

class OldHeader:
    def __init__(self, text): self.text = text

class OldDivider:
    def __init__(self, text=None): self.text = text

stub("base_plugin", BasePlugin=_BasePlugin, HookResult=_HookResult)
stub("ui")
stub("ui.settings", Header=OldHeader, Text=OldText, Divider=OldDivider)   # ни Input, ни Switch
for name in ["android_utils", "client_utils", "ui.bulletin", "ui.alert", "file_utils",
             "android.widget", "android.graphics", "android.graphics.drawable",
             "android.view", "android.util", "org.telegram.messenger",
             "org.telegram.ui.ActionBar", "org.telegram.ui.Components",
             "org.telegram.tgnet", "java"]:
    sys.modules.pop(name, None)

spec = importlib.util.spec_from_file_location("cn", PLUGIN)
cn = importlib.util.module_from_spec(spec); spec.loader.exec_module(cn)
print("1. импорт при урезанном ui.settings: OK")

src = open(PLUGIN, encoding="utf-8").read()
meta = {}
for node in ast.parse(src).body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        n = node.targets[0].id
        if n.startswith("__"):
            meta[n] = ast.literal_eval(node.value)
assert meta["__app_version__"] == ">=12.5.1" and meta["__sdk_version__"] == ">=1.4.3.3"
print("2. метаданные:", meta["__version__"], "| app", meta["__app_version__"], "| sdk", meta["__sdk_version__"])

assert cn.Input is None and cn.Switch is None
p = cn.CustomNFTPlugin(); p.on_plugin_load()

assert p._supports_sub_pages() is False
print("3. вложенные страницы недоступны -> плоский режим")

root = p.create_settings()
assert all(item is not None for item in root)
assert len(root) > 10, "в плоском режиме корень должен содержать всю вкладку"
print("4. корневые настройки:", len(root), "элем. (всё одной страницей)")

kinds = {}
for item in root:
    kinds[type(item).__name__] = kinds.get(type(item).__name__, 0) + 1
print("5. состав:", kinds)
assert "OldText" in kinds and "OldHeader" in kinds

# поля ввода превратились в кликабельные строки
titles = [i.text for i in root if isinstance(i, OldText)]
assert any("Название NFT" in t for t in titles), titles
print("6. Input отсутствует -> строка «Название NFT» с диалогом:", [t for t in titles if "Название" in t])

# переключатели показывают состояние в тексте и переключаются
toggles = [i for i in root if isinstance(i, OldText) and i.text.startswith("Показывать в профиле")]
assert toggles and toggles[0].text.endswith("вкл"), toggles[0].text if toggles else None
toggles[0].on_click(None)
assert p.get_setting("show_in_profile", True) is False
root2 = p.create_settings()
toggles2 = [i for i in root2 if isinstance(i, OldText) and i.text.startswith("Показывать в профиле")]
assert toggles2[0].text.endswith("выкл")
print("7. Switch отсутствует -> строка-переключатель:", toggles[0].text, "->", toggles2[0].text)

# «Мои NFT» без sub-страниц становится диалогом
my = [i for i in root if isinstance(i, OldText) and i.text.startswith("Мои NFT")]
assert my and my[0].on_click is not None
my[0].on_click(None)          # пусто -> тост, без падения
print("8. «Мои NFT» -> диалог со списком, вызов без записей не падает")

# кнопки действий на месте
actions = [t for t in titles if t in ("Каталог NFT", "Конструктор", "Предпросмотр NFT",
                                      "Добавить в профиль", "Сбросить выбор",
                                      "Создать свой фон", "Свой узор из фото")]
assert len(actions) == 7, actions
print("9. все действия доступны:", actions)

# _ui отбрасывает неподдерживаемые параметры по одному
probe = p._ui(OldText, text="x", subtext="y", icon="i", accent=True, red=True,
              create_sub_fragment=lambda: [], on_click=lambda v: None)
assert isinstance(probe, OldText) and probe.subtext == "y"
print("10. _ui отбросил accent/red/create_sub_fragment и собрал элемент")

# поиск картинок без file_utils не падает
assert isinstance(p._image_files(), list)
print("11. поиск картинок без file_utils:", len(p._image_files()), "шт.")

# запасной run_on_ui_thread выполняет функцию сразу
box = []
cn.run_on_ui_thread(lambda: box.append(1))
assert box == [1]
print("12. запасной run_on_ui_thread работает без android_utils")

# хуки профиля работают и здесь
class L:
    def __init__(self): self._i = []
    def size(self): return len(self._i)
    def get(self, i): return self._i[i]
    def add(self, a, b=None): self._i.insert(a, b) if b is not None else self._i.append(a)
class R:
    def __init__(self): self.gifts = L(); self.count = 0
p.set_setting("show_in_profile", True)   # тест 7 его выключил
p._save_entries([{"uid": 5, "b64": "x", "title": "T", "num": 1}], reload_settings=False)
p._deserialize = lambda b64, uid=0: types.SimpleNamespace(gift=types.SimpleNamespace(id=uid))
r = R(); p.post_request_hook("getSavedStarGifts", 0, r, None)
assert r.gifts.size() == 1 and r.count == 1
print("13. подстановка в профиль работает и на старом SDK")

print("\nВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
