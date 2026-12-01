# -*- coding: utf-8 -*-
"""--extra 钩子的反例：想覆盖内置的断言类型。验证器应当拒绝，内置的 inside 照常工作。"""
CHECKS = {"inside": lambda A, bbox_b, a, ctx: None}
