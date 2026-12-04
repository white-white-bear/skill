# -*- coding: utf-8 -*-
"""PDF 排版：引擎在 base，形态在 book / single，可编辑文案在 content。

`WordRow` 是给外部文档用的：不需要整本书的骨架，只要一行行间注。
"""
from .base import Renderer
from .book import build_book
from .single import build_single
from .wordrow import WordRow

__all__ = ["Renderer", "build_book", "build_single", "WordRow"]
