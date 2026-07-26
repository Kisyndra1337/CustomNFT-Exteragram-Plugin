"""Тесты подстановки NFT в профиль: хук ответа, дедуп, счётчик, живой кэш, удаление."""
import sys, types, importlib.util, os

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins", "custom_nft.py")

def stub(name, **attrs):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod

class _BasePlugin:
    def __init__(self): self._s = {}
    def log(self, m): pass
    def add_hook(self, name): raise Exception("no java")
    def get_setting(self, k, d=None): return self._s.get(k, d)
    def set_setting(self, k, v, reload_settings=False): self._s[k] = v

class _HookResult:
    def __init__(self, strategy=0, **kw): self.strategy = strategy

class _Any:
    def __init__(self, *a, **k): pass
    def __getattr__(self, i): return lambda *a, **k: None

stub("base_plugin", BasePlugin=_BasePlugin, HookResult=_HookResult)
stub("ui")
stub("ui.settings", **{n: _Any for n in ["Divider", "Header", "Input", "Text", "Switch"]})

spec = importlib.util.spec_from_file_location("cn", PLUGIN)
cn = importlib.util.module_from_spec(spec); spec.loader.exec_module(cn)

# ---- фейковые Java-объекты -------------------------------------------------
class JavaList:
    """Имитация java.util.ArrayList (size/get/add(index,obj)/remove(index))."""
    def __init__(self, items=None): self._items = list(items or [])
    def size(self): return len(self._items)
    def get(self, i): return self._items[i]
    def add(self, a, b=None):
        if b is None: self._items.append(a)
        else: self._items.insert(a, b)
    def remove(self, i): self._items.pop(i)
    def getClass(self): return FakeClass("java.util.ArrayList")

class FakeClass:
    def __init__(self, name): self._n = name
    def getName(self): return self._n
    def getSimpleName(self): return self._n.split(".")[-1]
    def getDeclaredFields(self): return []
    def getSuperclass(self): return None

class Gift:
    def __init__(self, gid): self.id = gid

class Saved:
    def __init__(self, gid): self.gift = Gift(gid)
    def getClass(self): return FakeClass("TL_savedStarGift")

class Response:
    def __init__(self, gifts, count):
        self.gifts = JavaList(gifts); self.count = count
    def getClass(self): return FakeClass("TL_savedStarGifts")

p = cn.CustomNFTPlugin()
p.on_plugin_load()   # add_hook падает -> плагин должен пережить
print("1. on_plugin_load без Java: OK")

p._save_entries([{"uid": 111, "b64": "AAA", "title": "Мой NFT", "num": 1},
                 {"uid": 222, "b64": "BBB", "title": "Второй", "num": 7}], reload_settings=False)
p._deserialize = lambda b64, uid=0: Saved(uid)     # подменяем парсинг TL

# --- обычный ответ профиля ---
resp = Response([Saved(999)], 1)
p.post_request_hook("getSavedStarGifts", 0, resp, None)
ids = [resp.gifts.get(i).gift.id for i in range(resp.gifts.size())]
print("2. после хука в ответе:", ids, "count =", resp.count)
assert ids == [222, 111, 999] and resp.count == 3

# --- повторный вызов не должен дублировать ---
p.post_request_hook("getSavedStarGifts", 0, resp, None)
assert resp.gifts.size() == 3, "дубликаты!"
print("3. повторный ответ — дублей нет:", resp.gifts.size(), "шт.")

# --- фильтры ---
other = Response([], 0)
p.post_request_hook("TL_messages_sendMessage", 0, other, None)
assert other.gifts.size() == 0
p.set_setting("show_in_profile", False)
p.post_request_hook("getSavedStarGifts", 0, other, None)
assert other.gifts.size() == 0
p.set_setting("show_in_profile", True)
err = Response([], 0)
p.post_request_hook("getSavedStarGifts", 0, err, object())   # error != None
assert err.gifts.size() == 0
print("4. чужой запрос / выключено / ошибка — не трогаем ответ")

# --- имя запроса в другой сборке клиента ---
alt = Response([], 0)
p.post_request_hook("TL_stars$getSavedStarGifts", 0, alt, None)
assert alt.gifts.size() == 2
print("5. альтернативное имя запроса тоже ловится:", alt.gifts.size(), "шт.")

# --- ответ без поля gifts: ищем любой ArrayList рефлексией ---
class OddResponse:
    def __init__(self): self.items = JavaList([]); self.count = 0
    def getClass(self):
        c = FakeClass("TL_odd")
        class F:
            def setAccessible(self, v): pass
            def get(self, o): return o.items
        c.getDeclaredFields = lambda: [F()]
        return c
odd = OddResponse()
p._inject_into_response(odd)
assert odd.items.size() == 2, "не нашёл список подарков рефлексией"
print("6. ответ без поля gifts — список найден рефлексией:", odd.items.size(), "шт.")

# --- чужой профиль ---
class Peer:
    def __init__(self, name, uid=0):
        self._n, self.user_id = name, uid
    def getClass(self):
        return FakeClass(self._n)
class Req:
    def __init__(self, peer): self.peer = peer

p._my_uid = lambda: 555
p.pre_request_hook("getSavedStarGifts", 0, Req(Peer("TL_inputPeerUser", 777)))
foreign = Response([], 0)
p.post_request_hook("getSavedStarGifts", 0, foreign, None)
assert foreign.gifts.size() == 0, "подставили NFT в ЧУЖОЙ профиль"
p.pre_request_hook("getSavedStarGifts", 0, Req(Peer("TL_inputPeerSelf")))
mine = Response([], 0)
p.post_request_hook("getSavedStarGifts", 0, mine, None)
assert mine.gifts.size() == 2
p.set_setting("only_self", False)
p.pre_request_hook("getSavedStarGifts", 0, Req(Peer("TL_inputPeerUser", 777)))
anyone = Response([], 0)
p.post_request_hook("getSavedStarGifts", 0, anyone, None)
assert anyone.gifts.size() == 2
print("6b. чужой профиль: только мой -> пропуск, выключено -> подставляем")

# --- живой кэш StarsController ---
class GiftsList:
    def __init__(self): self.gifts = JavaList([]); self.totalCount = 0
    def getClass(self): return FakeClass("org.telegram.ui.Stars.StarsController$GiftsList")
live = GiftsList()
p._gift_lists = lambda: [live]
assert p._inject_live(Saved(333)) is True
print("7. живой список профиля:", live.gifts.size(), "шт., totalCount =", live.totalCount)
assert live.gifts.size() == 1 and live.totalCount == 1

# --- удаление ---
p._notify_profile = lambda: None
p._confirm_remove(333)          # нет в entries, но есть в живом списке
assert live.gifts.size() == 0
p._confirm_remove(111)
assert [e["uid"] for e in p._entries()] == [222]
print("8. удаление: из живого списка и из хранилища — OK")

p._remove_all()
assert p._entries() == []
print("9. удалить все: OK")

# --- вкладки настроек строятся ---
print("10. вкладка Custom NFT:", len(p._custom_nft_tab()), "элем.; «Мои NFT»:", len(p._my_nfts_tab()), "элем.")

print("\nВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
