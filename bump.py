#!/usr/bin/env python3
"""Ставит новую версию страницы: index.html (BUILD) и version.txt. Запускать перед коммитом правок сайта."""
import re, time
v = time.strftime("%Y%m%d%H%M%S")
s = open("index.html", encoding="utf-8").read()
s = re.sub(r'const BUILD = "[^"]*";', f'const BUILD = "{v}";', s, count=1)
open("index.html", "w", encoding="utf-8").write(s)
open("version.txt", "w").write(v + "\n")
print("версия", v)
