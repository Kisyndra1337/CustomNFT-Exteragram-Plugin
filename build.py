#!/usr/bin/env python3
"""Сборка поставки: plugins/custom_nft.py -> dist/custom_nft.plugin.

Тот же самый Python-файл, просто расширение, которое понимает exteraGram —
иначе клиент не предложит установку.
"""
import ast, os, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "plugins", "custom_nft.py")
DIST = os.path.join(ROOT, "dist")


def meta(path):
    out = {}
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith("__") and name.endswith("__"):
                out[name] = ast.literal_eval(node.value)
    return out


def main():
    m = meta(SRC)
    os.makedirs(DIST, exist_ok=True)
    # имя поставки — customnft_v.<версия>, чтобы версии не путались между собой
    dst = os.path.join(DIST, "customnft_v.{}.plugin".format(m["__version__"]))
    shutil.copyfile(SRC, dst)
    print("{} v{} -> {}".format(m["__name__"], m["__version__"], dst))


if __name__ == "__main__":
    main()
