"""Оффлайн-проверка custom_nft.py: метаданные, свои материалы, выбор, каталог."""
import sys, types, importlib.util, ast, re, os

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

class _Any:
    def __init__(self, *a, **k): self.kw = k
    def __getattr__(self, i): return lambda *a, **k: None

stub("base_plugin", BasePlugin=_BasePlugin, HookResult=_HookResult)
stub("ui")
stub("ui.settings", **{n: _Any for n in ["Divider", "Header", "Input", "Text", "Switch", "Selector"]})
# имитируем «Java недоступна» — все опциональные импорты падают
for name in ["android_utils", "client_utils", "ui.bulletin", "ui.alert", "file_utils",
             "android.widget", "android.graphics", "android.graphics.drawable",
             "android.view", "android.util", "org.telegram.messenger",
             "org.telegram.ui.ActionBar", "org.telegram.ui.Components",
             "org.telegram.tgnet", "java"]:
    sys.modules.pop(name, None)

spec = importlib.util.spec_from_file_location("cn", PLUGIN)
cn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cn)
print("1. импорт без Java-модулей: OK")

tree = ast.parse(open(PLUGIN, encoding="utf-8").read())
meta = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        n = node.targets[0].id
        if n.startswith("__") and n.endswith("__"):
            meta[n] = ast.literal_eval(node.value)
assert re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,31}", meta["__id__"])
print("2. метаданные:", {k: meta[k] for k in ("__id__", "__name__", "__version__")})

p = cn.CustomNFTPlugin()
p.on_plugin_load()

class FakeClass:
    def __init__(self, n): self._n = n
    def getSimpleName(self): return self._n
    def getName(self): return "org.telegram.tgnet.tl.TL_stars$" + self._n

class Attr:
    def __init__(self, cls, name, rarity, doc_id=0, **kw):
        self._cls, self.name, self.rarity_permille, self.document_id = FakeClass(cls), name, rarity, doc_id
        self.document = object()
        for k, v in kw.items(): setattr(self, k, v)
    def getClass(self): return self._cls

models = [Attr("TL_starGiftAttributeModel", "Plush Pepe", 15, 111),
          Attr("TL_starGiftAttributeModel", "Golden Cub", 4, 222)]
patterns = [Attr("TL_starGiftAttributePattern", "Wagasa", 2, 333)]
backdrops = [Attr("TL_starGiftAttributeBackdrop", "Electric Indigo", 10,
                  center_color=0x7B5CFF, edge_color=0x2A1A66, pattern_color=0xFFFFFF)]

# --- определение типа опции ---
assert p._kind_of(models[0]) == "model"
assert p._kind_of(backdrops[0]) == "backdrop"
assert p._kind_of(patterns[0]) == "pattern"
assert p._kind_of({"custom": "backdrop"}) == "backdrop"
print("3. тип опции определяется и для TL, и для своих:", p._kind_of(models[0]), p._kind_of({"custom": "pattern"}))

# --- сохранение состояния конструктора ---
state = {"model": models[1], "pattern": patterns[0], "backdrop": backdrops[0]}
p._store_state(state)
sel = p._selection()
assert sel["model"]["id"] == 222 and sel["backdrop"]["center"] == 0x7B5CFF
print("4. выбор сохранён:", {k: v.get("name") for k, v in sel.items()})

assert p._restore(models, "model") is models[1]
assert p._restore([Attr("TL_starGiftAttributeModel", "Golden Cub", 4, 999)], "model") is not None
print("5. восстановление по id и по имени: OK")

# --- свои фоны: список, миграция, кнопка «Создать свой фон» ---
print("6. фоны до настройки:", p._custom_backdrop_summary())
extra = p._backdrop_extra_options()
assert len(extra) == 1 and extra[0].get("create") is True and extra[0]["name"] == "Создать свой фон"
print("6a. первая ячейка Backgrounds — кнопка:", extra[0]["name"])

# миграция одиночного фона из старой версии
p.set_setting("custom_backdrop_json", '{"custom":"backdrop","name":"Ночь","center":8018175,"edge":2758246,"pattern_color":16777215,"rarity":0.0}')
migrated = p._custom_backdrops()
assert len(migrated) == 1 and migrated[0]["name"] == "Ночь" and migrated[0]["id"] == "cb_legacy"
print("6b. старый одиночный фон мигрировал в список:", migrated[0]["name"], migrated[0]["id"])

option = p._custom_backdrop_option()
assert option["custom"] == "backdrop" and not option.get("create")
c, e, pc = p._bd_colors(option)
assert all(-2**31 <= v <= 2**31 - 1 for v in (c, e, pc))
print("7. свой градиент:", p._custom_backdrop_summary(), "-> signed:", c, e, pc)

# выбор своего градиента сохраняется как dict и восстанавливается без пула
state["backdrop"] = option
p._store_state(state)
restored = p._restore(backdrops, "backdrop")
assert isinstance(restored, dict) and restored.get("custom") == "backdrop"
print("8. свой градиент переживает сохранение/восстановление:", restored["name"])

# --- парсер цвета ---
assert p._parse_color("#7B5CFF") == 0x7B5CFF
assert p._parse_color("7b5cff") == 0x7B5CFF
assert p._parse_color("#f0a") == 0xFF00AA
assert p._parse_color("мусор", 0x123456) == 0x123456
print("9. парсер цвета: #RRGGBB, без решётки, #RGB, мусор -> запасной")

# --- свой узор ---
print("10. узор до настройки:", p._custom_pattern_summary())
p.set_setting("custom_pattern_json", '{"custom":"pattern","name":"my","path":"/sdcard/Pictures/my.png","rarity":0.0}')
opt = p._custom_pattern_option()
assert opt.get("path") and not opt.get("placeholder")
assert p._document_of(opt) is None, "у своего узора нет TL-документа"
print("11. свой узор:", p._custom_pattern_summary())

# --- несколько фонов в списке ---
p.set_setting("custom_backdrops_json", '[{"id":"cb_1","custom":"backdrop","name":"Ночь","center":8018175,"edge":2758246,"pattern_color":16777215},{"id":"cb_2","custom":"backdrop","name":"Море","center":4114175,"edge":757852,"pattern_color":15132390}]')
assert len(p._custom_backdrops()) == 2
extra = p._backdrop_extra_options()
assert len(extra) == 3 and extra[0]["create"] and [e["name"] for e in extra[1:]] == ["Ночь", "Море"]
print("12. вкладка Backgrounds:", [e["name"] for e in extra])
assert p._new_backdrop_id() == "cb_3"
print("12a. следующий id для нового фона:", p._new_backdrop_id())

# два разных фона не считаются одним и тем же
a, b = extra[1], extra[2]
assert p._same_option(a, dict(a)) is True and p._same_option(a, b) is False
assert p._same_option(extra[0], extra[0]) is False, "кнопка «Создать» не должна подсвечиваться"
print("12b. выбранный фон определяется по id, кнопка не подсвечивается")

# фон, применённый БЕЗ сохранения, переживает store/restore
p._store_state({"backdrop": {"custom": "backdrop", "id": "cb_tmp", "name": "Разовый",
                             "center": 0x112233, "edge": 0x445566, "pattern_color": 0xFFFFFF}})
restored_tmp = p._restore(backdrops, "backdrop")
assert restored_tmp["name"] == "Разовый" and restored_tmp["id"] == "cb_tmp"
print("12c. фон без сохранения тоже применяется:", restored_tmp["name"])

# сохранённый фон подтягивается из списка (после переименования)
p._store_state({"backdrop": dict(extra[1])})
renamed = p._custom_backdrops()
renamed[0]["name"] = "Полночь"
p._save_custom_backdrops(renamed, reload_settings=False)
assert p._restore(backdrops, "backdrop")["name"] == "Полночь"
print("12d. сохранённый фон берётся из списка после переименования: Полночь")

p2 = cn.CustomNFTPlugin(); p2.on_plugin_load()
assert p2._custom_pattern_option().get("placeholder") is True
assert p2._custom_backdrop_option() is None
print("12e. без своих фонов список пуст, узор — плейсхолдер")

# --- имена и редкость ---
p.set_setting("name_model", "Кот Босса")
assert p._display_name("model", models[1]) == "Кот Босса"
p.set_setting("name_model", "  ")
assert p._display_name("model", models[1]) == "Golden Cub"
assert p._rarity_of(models[0]) == 1.5 and p._rarity_text(models[0]) == "1.5%"
assert p._rarity_of({"rarity": 0.0}) == 0.0 and p._rarity_text({"rarity": 0}) == "—"
assert round(p._total_rarity({"model": models[1], "backdrop": backdrops[0], "pattern": patterns[0]}), 1) == 1.6
print("13. имена и редкость:", p._rarity_text(models[0]), p._rarity_text(patterns[0]))

# --- выбранность ячейки ---
assert p._same_option(models[1], models[1]) is True
assert p._same_option(models[0], models[1]) is False
assert p._same_option({"custom": "backdrop"}, {"custom": "backdrop"}) is True
assert p._same_option({"custom": "backdrop"}, {"custom": "pattern"}) is False
print("14. подсветка выбранной ячейки: TL по объекту, свои по типу")

# --- номер экземпляра ---
p.set_setting("nft_num", "7"); assert p._num() == 7
p.set_setting("nft_num", "ерунда"); assert p._num() == 1
print("15. номер экземпляра: 7 и запасная 1 из мусора")

# --- страницы настроек ---
print("16. вкладка Custom NFT:", len(p._custom_nft_tab()), "элем.; корень:", len(p.create_settings()), "элем.")
print("17. сводка:", p._summary())

# --- свой градиент -> настоящий TL-атрибут для профиля ---
class DonorClass:
    def __init__(self, holder): self.holder = holder
    def newInstance(self): return Donor()
    def getDeclaredFields(self): return []
    def getSuperclass(self): return None

class Donor:
    def __init__(self):
        self.name = "Electric Indigo"; self.center_color = 1; self.edge_color = 2
        self.pattern_color = 3; self.text_color = 4
    def getClass(self): return DonorClass(self)

donor_pool = [Donor()]
p.set_setting("name_backdrop", "")
custom = {"custom": "backdrop", "name": "Ночь", "center": 0x7B5CFF,
          "edge": 0x2A1A66, "pattern_color": 0xFFFFFF}
attr = p._backdrop_attr(custom, donor_pool)
assert attr is not None and attr is not donor_pool[0], "донор нельзя мутировать"
assert attr.center_color == 0x7B5CFF and attr.edge_color == 0x2A1A66
assert attr.name == "Ночь"
print("18. свой градиент -> TL-атрибут для профиля:", attr.name,
      hex(attr.center_color), hex(attr.edge_color), "(донор не тронут:",
      donor_pool[0].center_color == 1, ")")

# своё имя фона перебивает имя градиента
p.set_setting("name_backdrop", "Полночь")
assert p._backdrop_attr(custom, donor_pool).name == "Полночь"
print("19. своё название фона перебивает имя градиента: Полночь")

# TL-фон клонируется, оригинал не мутируется
p.set_setting("name_backdrop", "Мой фон")
clone = p._backdrop_attr(donor_pool[0], donor_pool)
assert clone.name == "Мой фон" and donor_pool[0].name == "Electric Indigo"
print("20. TL-фон клонируется, живой объект не переименован")



# ---------------------------------------------------------------- v1.4
# --- определение характеристики по строке нативного шита ---
class FakeView:
    def __init__(self, text=None, children=None):
        self._text, self._children = text, list(children or [])
        self.parent = None
        self.clickable = False
        self.listener = None
        for c in self._children:
            c.parent = self
    def getText(self): return self._text
    def getChildCount(self): return len(self._children)
    def getChildAt(self, i): return self._children[i]
    def getParent(self): return self.parent
    def setClickable(self, v): self.clickable = v
    def setOnClickListener(self, l): self.listener = l

row_model = FakeView(children=[FakeView("Model"), FakeView("qsd"), FakeView("1%")])
row_symbol = FakeView(children=[FakeView("Symbol"), FakeView("67"), FakeView("0.2%")])
row_backdrop = FakeView(children=[FakeView("Backdrop"), FakeView("burmalda"), FakeView("1.5%")])
table = FakeView(children=[row_model, row_symbol, row_backdrop])

found = []
p._collect_percent_views(table, found)
kinds = [k for _, k in found]
texts = [v.getText() for v, _ in found]
assert texts == ["1%", "0.2%", "1.5%"], texts
assert kinds == ["model", "pattern", "backdrop"], kinds
print("21. проценты в шите найдены и сопоставлены:", list(zip(texts, kinds)))

# русские подписи тоже
ru = FakeView(children=[FakeView(children=[FakeView("Фон"), FakeView("2.5%")])])
found_ru = []
p._collect_percent_views(ru, found_ru)
assert found_ru and found_ru[0][1] == "backdrop"
print("22. русские подписи распознаются:", found_ru[0][1])

# тап по проценту выставляет стартовую вкладку
p._open_constructor = lambda: None
p._open_from_percent("backdrop")
assert p._start_tab == "backdrop"
print("23. тап по проценту открывает нужную вкладку:", p._start_tab)

# --- цвета фона: нули превращаются в видимый градиент с альфой ---
class Bd:
    def __init__(self, c=0, e=0, pc=0):
        self.center_color, self.edge_color, self.pattern_color, self.text_color = c, e, pc, 0
    def getClass(self): return DonorClass(self)
zero = p._fix_backdrop_colors(Bd())
assert zero.center_color != 0 and (zero.center_color >> 24) & 0xFF == 0xFF
assert -2**31 <= zero.center_color <= 2**31 - 1
print("24. нулевой фон -> видимый градиент с альфой:", hex(zero.center_color & 0xFFFFFFFF))

real = p._fix_backdrop_colors(Bd(0x7B5CFF, 0x2A1A66, 0x88AACC))
assert real.center_color & 0xFFFFFF == 0x7B5CFF and (real.center_color >> 24) & 0xFF == 0xFF
print("25. цвет сервера сохранён, добавлена альфа:", hex(real.center_color & 0xFFFFFFFF))

# --- availability ---
class Gift: pass
g = Gift()
p._copy_availability(g, None, 3)
assert g.availability_total == 10000 and g.availability_issued == 3 and g.limited is True
print("26. availability без базового подарка:", g.availability_issued, "/", g.availability_total,
      "remains", g.availability_remains, "limited", g.limited)

class Base:
    availability_total = 5000
    availability_issued = 4211
g2 = Gift()
p._copy_availability(g2, Base(), 1)
assert g2.availability_total == 5000 and g2.availability_issued == 4211
print("27. availability берётся у базового подарка:", g2.availability_issued, "/", g2.availability_total)



# ---------------------------------------------------------------- v1.5
# --- разные фоны -> разные запасные градиенты (баг «только 1 пресет») ---
names = ["burmalda", "Electric Indigo", "Midnight", "Coral", "Ocean Wave", "Zzz"]
presets = [p._preset_for(n)[0] for n in names]
assert len(set(presets)) > 1, presets
assert p._preset_for("burmalda")[0] == p._preset_for("burmalda")[0]   # детерминированность
print("28. запасные градиенты различаются по имени фона:", dict(zip(names, presets)))

class Bd2:
    def __init__(self, name):
        self.name, self.center_color, self.edge_color = name, 0, 0
        self.pattern_color = self.text_color = 0
    def getClass(self): return DonorClass(self)

a, b = p._fix_backdrop_colors(Bd2("burmalda")), p._fix_backdrop_colors(Bd2("Ocean Wave"))
assert a.center_color != b.center_color, "у разных фонов одинаковый цвет"
print("29. два пустых фона -> разные цвета:", hex(a.center_color & 0xFFFFFF), hex(b.center_color & 0xFFFFFF))

# реальные цвета не перетираются пресетом
real2 = Bd2("burmalda"); real2.center_color, real2.edge_color = 0x123456, 0x654321
fixed = p._fix_backdrop_colors(real2)
assert fixed.center_color & 0xFFFFFF == 0x123456 and fixed.edge_color & 0xFFFFFF == 0x654321
print("30. серверные цвета не перетираются пресетом:", hex(fixed.center_color & 0xFFFFFF))

# цвет читается и через рефлексию, если обычный доступ дал 0
class Hidden:
    class _F:
        def setAccessible(self, v): pass
        def get(self, o): return 0x00FF88
    def getClass(self):
        class C:
            def getDeclaredField(self, n): return Hidden._F() if n == "center_color" else (_ for _ in ()).throw(Exception())
            def getSuperclass(self): return None
        return C()
assert p._read_color(Hidden(), "center_color") == 0x00FF88
print("31. цвет достаётся рефлексией, когда обычный доступ вернул 0")

# --- пресеты градиента ---
assert len(cn.GRADIENT_PRESETS) >= 8
assert all(len(x) == 4 for x in cn.GRADIENT_PRESETS)
print("32. пресетов градиента:", len(cn.GRADIENT_PRESETS), "->", [x[0] for x in cn.GRADIENT_PRESETS])
assert [k for k, _ in cn.COLOR_SLOTS] == ["center", "edge", "pattern_color"]
print("33. слоты редактора цвета:", [l for _, l in cn.COLOR_SLOTS])



# ---------------------------------------------------------------- v1.7
# --- каталог: только подарки, три вкладки в конструкторе ---
assert [t[0] for t in cn.TABS] == ["model", "backdrop", "pattern"], cn.TABS
print("34. вкладки конструктора:", [t[1] for t in cn.TABS])

class GiftObj:
    def __init__(self, gid, title, stars, limited=True, total=7000):
        self.id, self.title, self.stars = gid, title, stars
        self.limited, self.availability_total = limited, total
        self.upgrade_stars = 100
        self.sticker = object()
    def getClass(self):
        class C:
            def getSimpleName(self): return "TL_starGift"
            def getName(self): return "org.telegram.tgnet.tl.TL_stars$TL_starGift"
        return C()

gift = GiftObj(555, "Plush Pepe", 2000)
assert p._kind_of(gift) == "gift"
assert p._is_upgradable(gift) is True
print("35. подарок каталога распознан:", p._kind_of(gift), "| upgradable:", p._is_upgradable(gift))

# выбор подарка из каталога уводит в конструктор
route = {}
p._close_catalog = lambda: route.__setitem__("closed", True)
p._load_attrs = lambda cb, gid=0: route.update({"cb": cb.__name__, "gid": gid})
p._pick_base_gift(gift)
assert route.get("closed") and route["gid"] == 555 and route["cb"] == "_open_constructor_with"
assert p._to_int(p.get_setting("base_gift_id", 0), 0) == 555
print("36. тап в каталоге -> закрыть каталог + конструктор подарка", route["gid"])

# название подарка подставляется, если своё пустое
p.set_setting("nft_title", "")
p._pick_base_gift(GiftObj(777, "Toy Bear", 500))
assert p.get_setting("nft_title") == "Toy Bear"
print("37. пустое название заполняется из подарка:", p.get_setting("nft_title"))

# --- редкость читается и рефлексией ---
class HiddenRarity:
    class _F:
        def setAccessible(self, v): pass
        def get(self, o): return 15
    def getClass(self):
        class C:
            def getDeclaredField(self, n):
                if n == "rarity_permille": return HiddenRarity._F()
                raise Exception("no field")
            def getSuperclass(self): return None
            def getSimpleName(self): return "TL_starGiftAttributeModel"
        return C()
assert p._rarity_of(HiddenRarity()) == 1.5
print("38. редкость достаётся рефлексией:", p._rarity_text(HiddenRarity()))



# ---------------------------------------------------------------- v1.8
# --- «Создать свой фон» доступна из обоих конструкторов ---
p.set_setting("custom_backdrops_json", "")
p.set_setting("custom_backdrop_json", "")     # чтобы не сработала миграция старого фона
p.set_setting("selection_json", "")
p._store_state({"model": models[1], "pattern": patterns[0], "backdrop": backdrops[0]})

# частичная правка не затирает остальной выбор
p._store_state({"backdrop": {"custom": "backdrop", "id": "cb_9", "name": "Свежий",
                             "center": 0x101010, "edge": 0x202020, "pattern_color": 0xFFFFFF}})
sel_after = p._selection()
assert sel_after["model"]["id"] == 222 and sel_after["pattern"]["name"] == "Wagasa"
assert sel_after["backdrop"]["name"] == "Свежий"
print("39. частичное сохранение фона не стирает модель и узор:",
      sel_after["model"]["name"], "/", sel_after["backdrop"]["name"])

# в нативном режиме фон подставляется при сохранении NFT
p.set_setting("force_custom_backdrop", True)
stored = p._selection().get("backdrop")
option = dict(stored) if stored.get("custom") else p._custom_backdrop_option()
assert option and option["name"] == "Свежий"
print("40. нативный конструктор возьмёт свой фон при сохранении:", option["name"])

# фон без сохранения в список всё равно доступен как выбранный
assert p._custom_backdrops() == []
assert p._restore(backdrops, "backdrop")["name"] == "Свежий"
print("41. разовый фон работает, список при этом пуст:", len(p._custom_backdrops()), "шт.")



# ---------------------------------------------------------------- v1.9
# --- свои фоны и кнопка становятся настоящими TL-атрибутами в нативной сетке ---
class BdDonorClass:
    def newInstance(self): return BdDonor()
    def getDeclaredFields(self): return []
    def getSuperclass(self): return None
    def getSimpleName(self): return "TL_starGiftAttributeBackdrop"

class BdDonor:
    def __init__(self):
        self.name = "Indigo Dye"; self.center_color = 0x3A6EA5; self.edge_color = 0x123456
        self.pattern_color = 0xFFFFFF; self.text_color = 0xFFFFFF; self.rarity_permille = 10
    def getClass(self): return BdDonorClass()

class ModelDonor:
    def __init__(self): self.name = "Cube"; self.rarity_permille = 40
    def getClass(self):
        class C:
            def getSimpleName(self): return "TL_starGiftAttributeModel"
        return C()

donor = BdDonor()
attr = p._make_backdrop_attr(donor, "Мой фон", 0xAABBCC, 0x112233, 0xFF00FF)
assert attr.name == "Мой фон"
assert attr.center_color & 0xFFFFFF == 0xAABBCC and (attr.center_color >> 24) & 0xFF == 0xFF
assert donor.name == "Indigo Dye", "донор не должен меняться"
print("42. свой фон превращается в TL-атрибут:", attr.name, hex(attr.center_color & 0xFFFFFF))

class JList:
    def __init__(self, items=None): self._i = list(items or [])
    def size(self): return len(self._i)
    def get(self, i): return self._i[i]
    def add(self, a, b=None):
        self._i.append(a) if b is None else self._i.insert(a, b)

cn.jclass = lambda name: (JList if name == "java.util.ArrayList" else None)
p.set_setting("custom_backdrops_json", '[{"id":"cb_1","name":"Ночь","center":1,"edge":2,"pattern_color":16777215},{"id":"cb_2","name":"Море","center":3,"edge":4,"pattern_color":16777215}]')
raw = JList([ModelDonor(), BdDonor(), BdDonor()])
merged = p._augment_attrs(raw, [donor])
names = [merged.get(i).name for i in range(merged.size())]
assert names[0] == "Cube", names
assert names[1] == cn.CREATE_BG_NAME and names[2:4] == ["Ночь", "Море"], names
assert merged.size() == raw.size() + 3
print("43. в сетку добавлены кнопка и свои фоны:", names)

# кнопка стоит первой среди фонов, а не в конце списка
assert names.index(cn.CREATE_BG_NAME) == 1, "кнопка должна быть первой среди фонов"
print("44. кнопка «Создать свой фон» — первый квадрат в Backdrops")

# кнопка помечена нулевой редкостью, свои фоны — 1%
create_attr = merged.get(1)
assert create_attr.rarity_permille == 0 and merged.get(2).rarity_permille == 10
print("45. редкость: кнопка", create_attr.rarity_permille, "· свой фон", merged.get(2).rarity_permille)

# без фонов-доноров список не ломается
assert p._augment_attrs(raw, []) is raw
print("46. без доноров список атрибутов возвращается как есть")


# ---------------------------------------------------------------- v1.10
# --- фон читается у приватных полей, а не превращается в чёрный квадрат ---
class PrivateBackdrop:
    """Поля отдаёт только рефлексия — как в сборках, где они приватные."""
    def __init__(self, name, center=0, edge=0, pattern=0, backdrop_id=0):
        self._data = {"name": name, "center_color": center,
                      "edge_color": edge, "pattern_color": pattern}
        if backdrop_id:
            self._data["backdrop_id"] = backdrop_id

    def getClass(self):
        data = self._data

        class F:
            def __init__(self, value): self._v = value
            def setAccessible(self, flag): pass
            def get(self, obj): return self._v

        class C:
            def getSimpleName(self): return "TL_starGiftAttributeBackdrop"
            def getName(self): return "org.telegram.tgnet.tl.TL_stars$TL_starGiftAttributeBackdrop"
            def getDeclaredField(self, n):
                if n in data:
                    return F(data[n])
                raise Exception("no field " + n)
            def getSuperclass(self): return None

        return C()

hidden = PrivateBackdrop("Deep Space", 0x112233, 0x445566, 0xAABBCC)
assert p._raw_name(hidden) == "Deep Space"
print("47. имя фона достаётся рефлексией:", p._raw_name(hidden))

assert p._bd_colors(hidden) == (p._argb_signed(0x112233), p._argb_signed(0x445566),
                                p._argb_signed(0xAABBCC))
print("48. цвета фона читаются у приватных полей, карточка не чёрная")

# нулевые цвета -> запасной пресет по имени, а не один и тот же на всех
blank_a, blank_b = PrivateBackdrop("Aurora"), PrivateBackdrop("Nebula")
black = p._argb_signed(0)
assert p._bd_colors(blank_a)[0] != black and p._bd_colors(blank_b)[0] != black
assert p._bd_colors(blank_a) != p._bd_colors(blank_b)
print("49. пустые цвета -> разные пресеты:", hex(p._bd_colors(blank_a)[0] & 0xFFFFFF),
      hex(p._bd_colors(blank_b)[0] & 0xFFFFFF))

# свой фон отдаёт ровно те цвета, что выбрал пользователь
assert p._bd_colors({"center": 0x010203, "edge": 0x040506, "pattern_color": 0x070809}) == (
    p._argb_signed(0x010203), p._argb_signed(0x040506), p._argb_signed(0x070809))
assert p._bd_colors(None) == (None, None, None)
print("50. свой фон отдаёт выбранные цвета, пустой — (None, None, None)")

# --- узор из проводника кладётся в настройки и в состояние конструктора ---
picked = {}
p._toast = lambda m: picked.setdefault("toast", m)
st = {"refresh": lambda: picked.setdefault("refreshed", True)}
p._use_pattern_file("/data/user/0/app/files/custom_nft_patterns/pattern_1.png", st)
stored = p._custom_pattern()
assert stored and stored["path"].endswith("pattern_1.png") and stored["custom"] == "pattern"
assert st["pattern"]["name"] == "pattern_1" and picked.get("refreshed") is True
print("51. фото из проводника сохранено и подставлено в конструктор:", stored["name"])

# --- ячейка каталога: лента «продан» снимается ---
class SoldGift:
    def __init__(self):
        self.sold_out, self.availability_total, self.availability_remains = True, 500, 0

p._unsell(sold := SoldGift())
assert sold.sold_out is False and sold.availability_remains == 500
print("52. с ячейки каталога снята лента «продан», остаток:", sold.availability_remains)

# --- без MethodHook нативный каталог не поднимается и не мешает старому ---
assert cn.MethodHook is None and cn._CatalogFillHook is None
assert p._install_catalog_hooks() is False
assert p._open_native_catalog() is False
print("53. без MethodHook каталог падает на свой BottomSheet")

# --- выбор восстанавливается тот же, что делали ---
priv_a = PrivateBackdrop("Aurora", 0x111111, 0x222222, 0xFFFFFF, backdrop_id=41)
priv_b = PrivateBackdrop("Nebula", 0x333333, 0x444444, 0xFFFFFF, backdrop_id=42)
assert p._attr_id(priv_a) == 41 and p._attr_id(priv_b) == 42, "id читается рефлексией"
print("54. id атрибута берётся из приватного поля:", p._attr_id(priv_a), p._attr_id(priv_b))

p._store_state({"backdrop": priv_b})
assert p._selection()["backdrop"]["center"] == 0x333333, p._selection()["backdrop"]
assert p._restore([priv_a, priv_b], "backdrop") is priv_b, "вернулся не тот фон"
print("55. восстанавливается выбранный фон, а не первый из списка")

# --- клоны своих фонов различимы: у каждого свой backdrop_id ---
ids = [merged.get(i).backdrop_id for i in (1, 2, 3)]
assert len(set(ids)) == 3, ids
assert ids[1] == p._custom_backdrop_id("cb_1") and ids[2] == p._custom_backdrop_id("cb_2")
print("56. у кнопки и каждого своего фона свой backdrop_id:", ids)

# --- свой фон, выбранный в нативной сетке, не теряется ---
back = p._match_custom_backdrop(merged.get(2))
assert back and back["id"] == "cb_1" and back["custom"] == "backdrop", back
p._store_state({"backdrop": merged.get(3)})
saved_bd = p._selection()["backdrop"]
assert saved_bd["custom"] == "backdrop" and saved_bd["id"] == "cb_2", saved_bd
assert p._restore([priv_a, priv_b], "backdrop")["name"] == "Море"
print("57. свой фон из нативной сетки сохраняется своим:", saved_bd["name"])

# --- фона нет в пуле, но цвета известны: рисуем по ним, а не пусто ---
p._save_selection({"backdrop": {"id": 777, "name": "Ушедший", "center": 0xABCDEF,
                                "edge": 0x123456, "pattern_color": 0xFFFFFF}})
lost = p._restore([priv_a], "backdrop")
assert lost and lost["center"] == 0xABCDEF and lost["custom"] == "backdrop", lost
assert p._bd_colors(lost)[0] == p._argb_signed(0xABCDEF)
print("58. фон не из пула рисуется по сохранённым цветам:", lost["name"])


# ---------------------------------------------------------------- v1.11
# --- лишние тумблеры убраны из настроек ---
titles = [getattr(x, "kw", {}).get("text", "") for x in p._custom_nft_tab()]
for gone in ("Нативный каталог", "Каталог по тапу на процент", "Записывать владельца"):
    assert gone not in titles, gone
assert "Нативный конструктор" in titles
print("59. в настройках остался только нужный тумблер конструктора")

# --- выбранное фото становится текущим узором, а не просто лежит в настройках ---
p._save_selection({})
p._use_pattern_file("/data/user/0/app/files/custom_nft_patterns/pattern_7.webp")
assert p._selection()["pattern"]["path"].endswith("pattern_7.webp"), p._selection()
assert p._restore([], "pattern")["custom"] == "pattern"
print("60. фото сразу становится выбранным узором:", p._selection()["pattern"]["name"])

# --- ответ проводника обрабатывается один раз, даже если каналов два ---
imported = []
p._import_picked_image = lambda uri: (imported.append(uri) or
                                      "/data/user/0/app/files/custom_nft_patterns/pic_9.png")

class FakeIntent:
    def getData(self): return "content://pick/9"

p._image_done, p._image_state = 0, None
p._on_image_result([31337, -1, FakeIntent()])                 # чужой код запроса
assert not imported, "чужой ответ не наш"
p._on_image_result([cn.PICK_IMAGE_REQUEST, -1, FakeIntent()])
p._on_image_result([cn.PICK_IMAGE_REQUEST, -1, FakeIntent()])  # второй канал
assert len(imported) == 1, imported
assert p._custom_pattern()["path"].endswith("pic_9.png")
print("61. фото из проводника импортируется ровно один раз:", len(imported))

p._image_done = 0
p._on_image_result([cn.PICK_IMAGE_REQUEST, 0, None])           # пользователь вышел
assert len(imported) == 1
print("62. отмена в проводнике ничего не меняет")

# --- выбор в нативном шите записывается сразу, а не только при добавлении ---
p._save_selection({})
p._native_marks = {}
p._store_native_selection(models[0], None, priv_a)
assert p._selection()["model"]["name"] == "Plush Pepe"
assert p._selection()["backdrop"]["name"] == "Aurora", p._selection()["backdrop"]
before = p.get_setting("selection_json")
p._store_native_selection(models[0], None, priv_a)      # ничего не поменялось
assert p.get_setting("selection_json") == before
p._store_native_selection(models[1], None, priv_b)
assert p._selection()["backdrop"]["name"] == "Nebula"
print("63. выбор из нативного шита сохраняется на лету:", p._selection()["backdrop"]["name"])

# свой фон из сетки нативного шита тоже записывается своим, а не TL-атрибутом
p._native_marks = {}
p._store_native_selection(None, None, merged.get(2))
assert p._selection()["backdrop"]["custom"] == "backdrop"
assert p._selection()["backdrop"]["id"] == "cb_1"
print("64. свой фон из нативной сетки записан своим:", p._selection()["backdrop"]["name"])


# ---------------------------------------------------------------- v1.12
# --- узор из стикера/эмодзи: у него есть document, значит он уедет в профиль ---
class PatDonorClass:
    def newInstance(self): return PatDonor()
    def getDeclaredFields(self): return []
    def getSuperclass(self): return None
    def getSimpleName(self): return "TL_starGiftAttributePattern"

class PatDonor:
    def __init__(self):
        self.name = "Wagasa"; self.document = None; self.document_id = 333
        self.rarity_permille = 2
    def getClass(self): return PatDonorClass()

class FakeDoc:
    def __init__(self, did): self.id = did

doc = FakeDoc(555)
p.set_setting("name_pattern", "")
p.set_setting("custom_pattern_json",
              '{"custom":"pattern","kind":"document","doc_id":555,"name":"Пак"}')
p._doc_cache = {555: doc}

sticker = p._custom_pattern()
assert sticker["doc_id"] == 555 and p._document_of(sticker) is doc
print("65. узор-стикер хранится по doc_id и находит документ:", sticker["name"])

pat_attr = p._pattern_attr(sticker, [PatDonor()])
assert pat_attr.document is doc and pat_attr.document_id == 555
assert pat_attr.name == "Пак" and PatDonor().document is None, "донор не тронут"
print("66. узор-стикер превращается в TL-атрибут с документом:", pat_attr.name)

assert p._pattern_attr({"custom": "pattern", "path": "/x/y.png"}, [PatDonor()]) is None
print("67. фото узора в TL-атрибут не превращается — нужен документ")

back_pat = p._match_custom_pattern(pat_attr)
assert back_pat and back_pat["doc_id"] == 555 and back_pat["custom"] == "pattern"
p._native_marks = {}
p._store_native_selection(None, pat_attr, None)
assert p._selection()["pattern"]["custom"] == "pattern"
print("68. узор-стикер из сетки записывается своим, а не TL-атрибутом")

raw2 = JList([ModelDonor(), PatDonor(), BdDonor()])
merged2 = p._augment_attrs(raw2, [donor])
kinds = [p._kind_of(merged2.get(i)) for i in range(merged2.size())]
names2 = [getattr(merged2.get(i), "name", "") for i in range(merged2.size())]
assert "Пак" in names2, names2
assert names2.index("Пак") < names2.index("Wagasa"), names2
print("69. узор-стикер встал в нативную сетку перед обычными:", names2)

# --- кнопка добавления только сохраняет конфиг, добавляет предпросмотр ---
opened = []
p._close_sheet = lambda: None
p._open_preview = lambda: opened.append(True)
before_entries = len(p._entries())
p._save_and_add({"model": models[0]})
assert len(p._entries()) == before_entries, "добавлять должен предпросмотр"
assert opened, "предпросмотр не открылся"
assert p._selection()["model"]["name"] == "Plush Pepe"
print("70. «➤» сохраняет конфиг и уводит в предпросмотр, а не добавляет сам")

print("\nВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
