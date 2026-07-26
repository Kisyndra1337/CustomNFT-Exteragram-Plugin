#!/usr/bin/env bash
# Оффлайн-проверки: Java и телефон не нужны, весь SDK подменён заглушками.
set -e
cd "$(dirname "$0")"

python3 -m py_compile plugins/custom_nft.py
echo "py_compile: OK"

python3 test_custom_nft.py
python3 test_custom_nft_profile.py
python3 test_custom_nft_compat.py
