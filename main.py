import os
import sys
import json
import math
import random
import array
import threading
import colorsys
from collections import deque

import pygame


SW, SH = 1280, 720
FPS = 60
TILE = 64
GAME_TITLE = "MY TYPICAL SCHOOL DAY"
GAME_SUBTITLE = "Мой обычный день в школе"
CLOCK_START = 23 * 60 + 40# 23:40
CLOCK_SPEED = 7.5# игровых секунд за 1 реальную
NOTES_NEEDED = 3

BG_COLOR = (12, 14, 22)
GOLD = (255, 205, 100)
WHITE = (240, 240, 245)
SOLID_CHARS = "#BCXHTMOFYGEZKUANJR" # стены, парты, колонны, выход, мебель
VISION_CHARS = "#CXME"        # что закрывает обзор учителям
ZONE_CHARS = "SQW"            # места, где можно спрятаться (куртки, кулисы, кабинки)
FONT_NAMES = "segoeui,arial,helvetica,dejavusans,liberationsans,notosans,freesans"



# Утилиты
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def shade(c, f):
    return (clamp(int(c[0] * f), 0, 255), clamp(int(c[1] * f), 0, 255), clamp(int(c[2] * f), 0, 255))


def mix(c1, c2, t):
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))

#разница углов
def angle_diff(a, b):
    return (a - b + math.pi) % (2 * math.pi) - math.pi


def ipts(points):
    return [(int(round(x)), int(round(y))) for x, y in points]


def tile_of(v):
    return int(v // TILE)


def wrap_text(font, text, max_w):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = (cur + " " + word) if cur else word
            if cur and font.size(t)[0] > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = t
        lines.append(cur)
    return lines


def blit_text(surf, font, text, color, pos, anchor="topleft", shadow=(0, 0, 0), alpha=255):
    img = font.render(text, True, color)
    rect = img.get_rect(**{anchor: pos})
    if shadow is not None:
        sh = font.render(text, True, shadow)
        if alpha < 255:
            sh.set_alpha(alpha)
        surf.blit(sh, (rect.x + 2, rect.y + 2))
    if alpha < 255:
        img.set_alpha(alpha)
    surf.blit(img, rect)
    return rect


def panel(surf, rect, color=(10, 14, 28, 190), border=(255, 255, 255, 40), radius=12):
    s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
    pygame.draw.rect(s, color, (0, 0, rect[2], rect[3]), border_radius=radius)
    if border:
        pygame.draw.rect(s, border, (0, 0, rect[2], rect[3]), 2, border_radius=radius)
    surf.blit(s, (rect[0], rect[1]))



# Символы карты:
#  #--стена  .--пол  B--парта  C--колонна
#  D--дверь  L--запертая дверь (нужен ключ)
#  S--укрытие (куртки/тень)  k--ключ  n--страница журнала
#  P--старт игрока ^--лестница вверх v--лестница вниз X--главный выход
class MapBuilder:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.g = [["#"] * w for _ in range(h)]

    def room(self, x0, y0, x1, y1):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.g[y][x] = "."

    def put(self, x, y, ch):
        self.g[y][x] = ch

    def many(self, pts, ch):
        for x, y in pts:
            self.g[y][x] = ch

    def rows(self):
        return ["".join(r) for r in self.g]


def floor3():
    b = MapBuilder(30, 16)
    b.room(1, 1, 9, 5)
    b.room(11, 1, 19, 5)
    b.room(21, 1, 28, 5)
    b.room(1, 7, 28, 9)
    b.room(1, 11, 9, 14)
    b.room(11, 11, 19, 14)
    b.room(21, 11, 28, 14)
    b.many([(5, 6), (25, 6), (5, 10), (15, 10), (25, 10)], "D")
    b.put(15, 6, "L")
    b.many([(2, 3), (4, 3), (6, 3), (8, 3), (3, 5), (7, 5)], "B")
    b.many([(13, 3), (17, 3), (13, 4), (17, 4)], "B")
    b.many([(22, 3), (24, 3), (26, 3), (22, 5), (27, 5)], "B")
    b.many([(3, 12), (7, 12), (3, 14), (7, 14)], "B")
    b.many([(13, 12), (17, 12), (13, 14), (17, 14)], "B")
    b.many([(22, 12), (24, 12), (26, 12)], "B")
    b.many([(9, 1), (28, 1), (3, 7), (13, 9), (23, 7), (28, 9), (9, 14), (11, 14), (21, 14)], "S")
    b.put(2, 1, "P")
    b.put(15, 1, "n")
    b.put(2, 13, "k")
    b.put(27, 13, "v")
    return dict(
        rows=b.rows(), theme=0,
        name="3 этаж", subtitle="Кабинеты",
        labels=[(1, 1, "Каб. физики"), (11, 1, "Учительская"), (21, 1, "Биология"),
                (1, 11, "Каб. 13"), (11, 11, "Литература"), (21, 11, "Лестница")],
        teachers=[dict(kind="himichka",
                       patrol=[(2, 8), (13, 8), (15, 12), (15, 8), (26, 8), (25, 12), (25, 8)])],
        note=dict(title="Страница 1 из 3",
                  text="ВЕДОМОСТЬ ВЫПУСКНОГО ЭКЗАМЕНА\n\nНапротив каждой фамилии — сумма. "
                       "«Пятёрка — 5000». Внизу печать: «Билеты проданы».\n\n"
                       "Кто-то продаёт экзамен прямо из школы…"),
        obj_find="Найди ключ (кабинет 13) и открой учительскую — там страница журнала.",
        obj_done="Страница у тебя. Спускайся по лестнице в правом нижнем кабинете.",
    )


def floor2():
    """2 этаж: столовая, склад, раздевалка, библиотека, туалеты, совет старшеклассников, медпункт, класс."""
    b = MapBuilder(43, 22)
    # ---- помещения -------------------------------------------------------
    b.room(1, 10, 2, 12)        # площадка лестницы (сверху)
    b.room(3, 10, 32, 12)       # главный коридор
    b.room(1, 2, 11, 8)         # столовая
    b.room(13, 2, 17, 8)        # склад
    b.room(19, 2, 25, 8)        # раздевалка спортзала
    b.room(27, 2, 32, 8)        # библиотека
    b.room(1, 14, 4, 18)        # туалет (муж.)
    b.room(6, 14, 9, 18)        # туалет (жен.)
    b.room(11, 14, 19, 20)      # совет старшеклассников
    b.room(21, 14, 26, 20)      # медпункт
    b.room(28, 14, 32, 20)      # кабинет 21
    b.room(33, 11, 33, 11)      # проход к лестничному холлу
    b.room(34, 9, 41, 18)       # лестничный холл
    # ---- двери -----------------------------------------------------------
    b.many([(6, 9), (15, 9), (22, 9), (29, 9), (12, 5), (18, 5),
            (2, 13), (7, 13), (15, 13), (23, 13), (30, 13)], "D")
    b.put(33, 11, "L")
    # ---- коридор ---------------------------------------------------------
    b.many([(9, 10), (19, 10), (26, 10), (32, 10)], "F")
    b.many([(13, 12), (14, 12), (24, 12), (25, 12)], "G")
    b.many([(4, 12), (11, 10), (18, 12), (28, 12)], "S")
    # ---- столовая: кухня, раздача, столы ---------------------------------
    b.many([(2, 2), (3, 2), (4, 2), (5, 2), (6, 2), (7, 2), (8, 2), (9, 2), (10, 2)], "K")
    b.many([(2, 3), (3, 3), (4, 3), (5, 3), (6, 3), (7, 3), (8, 3), (9, 3)], "T")
    b.many([(3, 4), (4, 4), (5, 4), (8, 4), (9, 4), (10, 4), (3, 6), (4, 6), (5, 6), (8, 6), (9, 6), (10, 6)], "G")
    b.many([(3, 5), (4, 5), (5, 5), (8, 5), (9, 5), (10, 5), (3, 8), (4, 8), (5, 8), (8, 8), (9, 8), (10, 8)], "T")
    b.many([(1, 8), (11, 8)], "S")
    b.put(2, 7, "k")                        # ключ
    # ---- склад -----------------------------------------------------------
    b.many([(13, 2), (14, 2), (16, 2), (17, 2)], "M")
    b.many([(13, 3), (13, 4), (14, 4), (17, 3), (17, 4), (13, 7), (13, 8), (14, 8), (17, 7), (17, 8), (16, 7)], "U")
    b.put(15, 2, "S")
    # ---- раздевалка спортзала --------------------------------------------
    b.many([(19, 2), (20, 2), (21, 2), (22, 2), (23, 2), (24, 2), (25, 2)], "E")
    b.many([(21, 4), (22, 4), (23, 4), (20, 7), (21, 7)], "G")
    b.many([(24, 7), (25, 7), (19, 8)], "A")
    b.put(25, 3, "S")
    b.put(25, 5, "n")                       # страница журнала
    # ---- библиотека ------------------------------------------------------
    b.many([(27, 2), (28, 2), (29, 2), (30, 2), (31, 2), (32, 2),
            (27, 3), (27, 4), (27, 5), (27, 6), (32, 3), (32, 4), (32, 5), (32, 6)], "M")
    b.many([(29, 4), (30, 4), (29, 5), (30, 5)], "T")
    b.many([(28, 4), (28, 5), (31, 4), (31, 5)], "H")
    b.many([(31, 8), (32, 8)], "O")
    b.put(27, 8, "F")
    # ---- туалеты ---------------------------------------------------------
    b.many([(4, 14), (4, 15), (4, 16)], "Z")
    b.many([(1, 15), (1, 16), (1, 17), (1, 18)], "W")
    b.many([(6, 14), (6, 15), (6, 16)], "Z")
    b.many([(9, 15), (9, 16), (9, 17), (9, 18)], "W")
    # ---- совет старшеклассников ------------------------------------------
    b.many([(14, 17), (15, 17), (16, 17), (14, 18), (15, 18), (16, 18)], "T")
    b.many([(14, 16), (16, 16), (13, 17), (13, 18), (17, 17), (17, 18), (14, 19), (15, 19), (16, 19)], "H")
    b.many([(11, 15), (11, 16)], "O")
    b.many([(12, 20), (13, 20), (17, 20), (18, 20)], "J")
    b.many([(11, 14), (19, 14)], "F")
    b.many([(11, 19), (19, 19)], "S")
    # ---- медпункт --------------------------------------------------------
    b.many([(21, 15), (21, 17), (21, 19), (26, 16), (26, 18)], "N")
    b.many([(24, 19), (25, 19)], "T")
    b.many([(23, 20), (24, 20), (25, 20)], "M")
    b.many([(21, 20), (26, 14)], "Z")
    b.put(26, 20, "F")
    # ---- кабинет 21 ------------------------------------------------------
    b.many([(28, 16), (29, 16), (31, 16), (32, 16), (28, 18), (29, 18), (31, 18), (32, 18)], "B")
    b.many([(31, 20), (32, 20)], "T")
    b.put(28, 20, "S")
    # ---- лестничный холл -------------------------------------------------
    b.many([(40, 16), (41, 16), (40, 17), (41, 17), (40, 18), (41, 18)], "v")
    b.many([(1, 10), (2, 10), (1, 11), (2, 11), (1, 12), (2, 12)], "^")
    b.many([(36, 9), (37, 9)], "J")
    b.many([(34, 9), (41, 9)], "F")
    b.many([(34, 14), (34, 15)], "G")
    b.many([(34, 17), (34, 18)], "S")
    return dict(
        rows=b.rows(), theme=1,
        name="2 этаж", subtitle="Столовая и спортзал",
        zones=[
            (1, 2, 11, 8, "canteen"), (13, 2, 17, 8, "storage"), (19, 2, 25, 8, "sport"),
            (27, 2, 32, 8, "library"), (1, 14, 4, 18, "wc"), (6, 14, 9, 18, "wc"),
            (11, 14, 19, 20, "council"), (21, 14, 26, 20, "med"), (28, 14, 32, 20, "class"),
            (34, 9, 41, 18, "stone"), (1, 10, 2, 12, "stone"),
        ],
        decor=[
            ("rug", 28, 3, 32, 8, (126, 44, 52)), ("rug", 12, 15, 19, 20, (84, 62, 140)),
            ("board", 6, 1, 8), ("board", 28, 13, 29),
            ("cork", 12, 13, 13), ("cork", 17, 13, 18),
            ("poster", 4, 1, "yellow"), ("poster", 10, 1, "red"), ("poster", 15, 1, "gold"),
            ("poster", 20, 1, "blue"), ("poster", 24, 1, "green"), ("poster", 30, 1, "purple"),
            ("poster", 9, 9, "red"), ("poster", 18, 9, "blue"), ("poster", 26, 9, "gold"),
            ("poster", 31, 9, "green"), ("poster", 5, 13, "purple"), ("poster", 21, 13, "green"),
            ("poster", 25, 13, "red"), ("poster", 32, 13, "yellow"), ("board", 36, 8, 38),
        ],
        labels=[(1, 2, "Столовая"), (2, 3, "Раздача"), (13, 2, "Склад"), (19, 2, "Раздевалка"),
                (27, 2, "Библиотека"), (1, 14, "Туалет М"), (6, 14, "Туалет Ж"),
                (11, 14, "Совет старшеклассников"), (21, 14, "Медпункт"), (28, 14, "Кабинет 21"),
                (3, 10, "Коридор"), (34, 10, "Лестница вниз")],
        teachers=[dict(kind="physruk",
                       patrol=[(22, 11), (29, 11), (29, 6), (29, 11), (15, 11), (15, 6), (21, 5), (15, 6),
                               (15, 11), (6, 11), (6, 6), (6, 11)]),
                  dict(kind="guard",
                       patrol=[(31, 11), (20, 11), (12, 11), (6, 11), (6, 7), (7, 5), (6, 11), (4, 11),
                               (12, 11), (24, 11)]),
                  dict(kind="guard",
                       patrol=[(23, 16), (23, 11), (30, 11), (30, 16), (30, 11), (15, 11), (15, 16),
                               (15, 11), (7, 11), (7, 15), (7, 11)])],
        note=dict(title="Страница 2 из 3",
                  text="РАСПИСКА\n\n«Ответы к билетам получил. Передавать через "
                       "физкультуру — прятать в мячи. Деньги — по четвергам».\n\n"
                       "Подпись: Б. С."),
        obj_find="Найди ключ в столовой и страницу в раздевалке спортзала.",
        obj_done="Страница у тебя. Отпирай дверь в конце коридора и спускайся по лестнице.",
    )


def floor1():
    """1 этаж по макету: физзал, раздевалки, актовый зал, кабинеты, холл, младшие классы, туалеты."""
    b = MapBuilder(51, 52)
    # ---- помещения -------------------------------------------------------
    b.room(5, 1, 13, 12)        # физкультурный зал
    b.room(12, 13, 13, 21)      # узкий коридор от зала
    b.room(6, 17, 10, 18)       # муж. раздевалка
    b.room(6, 20, 10, 21)       # жен. раздевалка
    b.room(12, 22, 13, 22)      # проём в большой коридор
    b.room(11, 23, 14, 36)      # левый коридор
    b.room(15, 23, 41, 25)      # главный коридор
    b.room(11, 37, 13, 37)      # проём в актовый зал
    b.room(1, 38, 14, 50)       # актовый зал
    b.room(16, 27, 18, 32)      # лестница №2 (вместо кабинета технологии)
    b.room(20, 27, 22, 32)      # кабинет технологии (мужской)
    b.room(24, 27, 25, 32)      # учительская
    b.room(27, 27, 30, 32)      # кабинет зам. директоров
    b.room(32, 27, 35, 32)      # приёмная - кабинет директора
    b.room(37, 27, 41, 32)      # гардероб
    b.room(40, 26, 40, 26)      # проём в гардероб (без двери)
    b.room(43, 23, 48, 32)      # холл - вестибюль
    b.room(38, 4, 43, 17)       # длинный коридор
    b.room(38, 18, 41, 22)      # короткий коридор
    b.room(43, 19, 48, 21)      # лестница
    b.room(42, 20, 42, 20)      # проём к лестнице (без двери)
    b.room(45, 4, 49, 5)        # кабинет для младших классов №1
    b.room(45, 7, 49, 9)        # кабинет для младших классов №2
    b.room(45, 11, 49, 15)      # кабинет для младших классов №3
    b.room(38, 1, 39, 2)        # туалет (муж.)
    b.room(41, 1, 42, 2)        # туалет (жен.)
    # ---- двери (красные на макете) --------------------------------------
    b.many([(11, 17), (11, 20), (16, 26), (20, 26), (24, 26), (35, 26), (42, 23),
            (44, 4), (44, 9), (44, 14), (38, 3), (41, 3)], "D")
    b.put(29, 26, "L")                      # кабинет зам. директоров заперт
    b.many([(49, 29), (49, 30)], "X")       # выход на улицу
    # ---- физкультурный зал ----------------------------------------------
    b.many([(9, 1), (9, 12)], "Y")          # баскетбольные кольца
    b.many([(5, 5), (5, 6), (5, 8), (5, 9), (13, 5), (13, 6), (13, 8), (13, 9)], "G")
    b.many([(5, 2), (5, 3), (5, 11), (13, 2)], "S")
    # ---- раздевалки ------------------------------------------------------
    b.many([(6, 17), (7, 17), (8, 17), (9, 17), (6, 20), (7, 20), (8, 20), (9, 20)], "E")
    b.many([(6, 18), (6, 21)], "S")
    # ---- коридоры --------------------------------------------------------
    b.many([(11, 29), (14, 34), (11, 26), (43, 16), (38, 5)], "F")
    b.many([(38, 9), (38, 10)], "S")
    b.many([(43, 11), (43, 12)], "G")
    # ---- актовый зал: стулья, сцена, кулисы ------------------------------
    for y in range(43, 46):
        for x in (2, 3, 4, 5, 9, 10, 11, 12):
            b.put(x, y, "H")
    b.many([(2, 50), (3, 50), (4, 50), (11, 50), (12, 50), (13, 50)], "Q")
    b.many([(1, 38), (14, 38)], "F")
    b.many([(x, 40) for x in (2, 4, 6, 8, 10, 12)] + [(x, 42) for x in (3, 5, 7, 9, 11, 13)], "R")   # пары учителей
    # ---- лестничная клетка (бывш. каб. технологии) -----------------------
    b.many([(17, 31), (18, 31), (17, 32), (18, 32)], "^")
    b.many([(16, 32), (16, 28)], "F")
    b.put(16, 30, "G")
    # ---- кабинет технологии (мужской) ------------------------------------
    b.many([(20, 29), (21, 29), (21, 31), (22, 31)], "T")
    b.many([(20, 32), (21, 32), (22, 32)], "M")
    # ---- учительская -----------------------------------------------------
    b.many([(25, 29), (25, 30)], "T")
    b.many([(24, 32), (25, 32)], "M")
    b.put(25, 27, "F")
    # ---- кабинет зам. директоров -----------------------------------------
    b.many([(28, 30), (29, 30)], "T")
    b.put(30, 31, "n")                      # страница журнала
    b.many([(27, 32), (28, 32), (29, 32), (30, 32)], "M")
    b.many([(27, 28), (27, 29)], "O")
    b.put(30, 27, "F")
    # ---- приёмная и кабинет директора ------------------------------------
    b.many([(32, 27), (33, 27)], "O")
    b.many([(32, 29), (33, 29)], "T")
    b.put(34, 28, "F")
    b.many([(33, 31), (34, 31)], "T")
    b.many([(32, 30), (32, 31), (32, 32)], "M")
    b.put(34, 32, "k")                      # ключ лежит у директора за столом
    # ---- гардероб --------------------------------------------------------
    for y in (28, 30):
        for x in (37, 38, 39):
            b.put(x, y, "S")
    b.put(41, 29, "G")
    b.many([(49, 13), (49, 9), (46, 5)], "r")   # петарды в младших классах
    # ---- холл-вестибюль --------------------------------------------------
    b.many([(44, 26), (47, 26), (44, 29), (47, 29)], "C")
    b.many([(48, 24), (48, 25)], "T")
    b.many([(43, 32), (48, 32)], "F")
    b.many([(43, 30), (43, 31)], "G")
    b.many([(43, 28)], "S")
    # ---- лестница наверх -------------------------------------------------
    b.many([(47, 19), (48, 19), (47, 20), (48, 20), (47, 21), (48, 21)], "^")
    b.many([(43, 19), (43, 21)], "F")
    # ---- кабинеты для младших классов ------------------------------------
    b.many([(47, 5), (48, 5)], "B")
    b.put(49, 4, "T")
    b.many([(46, 8), (47, 8), (48, 8)], "B")
    b.put(49, 7, "T")
    b.many([(46, 12), (47, 12), (48, 12), (46, 14), (47, 14), (48, 14)], "B")
    b.put(49, 11, "T")
    b.many([(45, 9), (45, 15)], "S")
    b.put(49, 15, "F")
    # ---- туалеты ---------------------------------------------------------
    b.put(38, 1, "W")
    b.put(39, 1, "Z")
    b.put(42, 1, "W")
    b.put(41, 1, "Z")
    return dict(
        rows=b.rows(), theme=2,
        name="1 этаж", subtitle="Холл и главный выход",
        zones=[
            (5, 1, 13, 12, "gym"), (12, 13, 13, 21, "corridor"),
            (6, 17, 10, 18, "locker"), (6, 20, 10, 21, "locker"),
            (12, 22, 13, 22, "corridor"), (11, 23, 14, 36, "corridor"),
            (15, 23, 41, 25, "corridor"), (11, 37, 13, 37, "corridor"),
            (1, 38, 14, 50, "theater"), (2, 47, 13, 50, "stage"), (1, 39, 14, 42, "dance"),
            (16, 27, 18, 32, "stone"), (20, 27, 22, 32, "tech"),
            (24, 27, 25, 32, "wood_warm"), (27, 27, 30, 32, "carpet_blue"),
            (32, 27, 35, 29, "carpet_blue"), (32, 30, 35, 32, "carpet_red"),
            (37, 27, 41, 32, "cloak"), (40, 26, 40, 26, "cloak"),
            (45, 23, 46, 32, "carpet_red"),
            (38, 4, 43, 17, "corridor"), (38, 18, 41, 22, "corridor"),
            (42, 20, 42, 20, "corridor"), (43, 19, 48, 21, "stone"),
            (45, 4, 49, 5, "class"), (45, 7, 49, 9, "class"), (45, 11, 49, 15, "class"),
            (38, 1, 39, 2, "wc"), (41, 1, 42, 2, "wc"),
        ],
        decor=[
            ("court", 6, 2, 13, 12), ("stage_rim", 2, 47, 14),
            ("board", 46, 3, 48), ("board", 46, 6, 48), ("board", 46, 10, 48), ("board", 20, 33, 22),
            ("poster", 18, 22, "red"), ("poster", 23, 22, "blue"), ("poster", 28, 22, "green"),
            ("poster", 33, 22, "yellow"), ("poster", 37, 8, "blue"), ("poster", 37, 13, "red"),
            ("poster", 44, 22, "gold"), ("poster", 47, 22, "blue"), ("poster", 4, 4, "red"),
            ("poster", 4, 9, "green"), ("poster", 36, 33, "purple"), ("poster", 8, 51, "gold"),
        ],
        labels=[(5, 1, "Физкультурный зал"), (6, 17, "Муж. раздевалка"), (6, 20, "Жен. раздевалка"),
                (11, 23, "Коридор"), (16, 23, "Коридор"), (38, 5, "Коридор"), (1, 38, "Актовый зал"),
                (16, 27, "Лестница"), (20, 27, "Технологии"), (24, 27, "Учит."),
                (27, 27, "Зам. директоров"), (32, 27, "Приёмная"), (33, 30, "Директор"),
                (37, 27, "Гардероб"), (43, 23, "Холл-вестибюль"), (43, 19, "Лестница"),
                (45, 4, "Мл. классы"), (45, 7, "Мл. классы"), (45, 11, "Мл. классы"),
                (38, 1, "Туалет М"), (41, 1, "Туалет Ж")],
        teachers=[
            dict(kind="physruk",
                 patrol=[(7, 4), (11, 9), (12, 14), (8, 18), (12, 19), (8, 21), (13, 21), (12, 30), (12, 24)]),
            dict(kind="guard",
                 patrol=[(12, 26), (13, 35), (12, 39), (3, 39), (7, 43), (7, 46), (13, 46), (13, 40)]),
            dict(kind="zavuch",
                 patrol=[(15, 24), (21, 24), (21, 28), (21, 24), (24, 24), (24, 30), (24, 24), (29, 24),
                         (34, 24), (29, 24), (40, 24), (40, 29), (40, 24), (45, 24), (46, 31), (44, 27),
                         (41, 24)]),
            dict(kind="guard",
                 patrol=[(40, 6), (39, 2), (40, 6), (46, 4), (40, 8), (47, 7), (40, 13), (47, 13),
                         (40, 17), (39, 20), (40, 17)]),
            dict(kind="director", patrol=[(34, 30)], angle=-1.33),   # сидит у себя в кабинете
        ],
        bang=[(38, 2), (42, 2)],
        music_zone=(1, 38, 14, 50),
        disco=dict(rect=(1, 39, 14, 42), ball=(8.0, 41.0)),
        note=dict(title="Страница 3 из 3",
                  text="НАКЛАДНАЯ СТОРОЖКИ\n\n«Михалыч: ночью выдал ключи от кабинетов. "
                       "Доля сторожа — 30%. Остальное — Борису Сергеевичу».\n\n"
                       "Теперь всё сходится. Осталось выбраться отсюда."),
        obj_find="Ключ лежит в кабинете директора. Найди петарду в младших классах и выведи директора из кабинета.",
        obj_steps=dict(
            petard="Взорви петарду в туалете (E): директор пойдёт проверять и оставит кабинет.",
            lured="Директор ушла проверять туалет! Беги в её кабинет и возьми ключ.",
            key="Ключ у тебя! Отопри кабинет зам. директоров — там последняя страница."),
        obj_done="Все страницы собраны! Беги к главному выходу в холле!",
    )


def floor_arena():
    b = MapBuilder(19, 10)
    b.room(1, 1, 17, 8)
    b.many([(4, 3), (5, 3), (12, 3), (13, 3), (4, 6), (5, 6), (12, 6), (13, 6)], "B")
    b.many([(8, 9), (9, 9)], "X")
    b.put(9, 7, "P")
    return dict(
        rows=b.rows(), theme=3,
        name="ФИНАЛ", subtitle="Столовая · тётя Света",
        labels=[(1, 1, "Столовая")],
        teachers=[], boss=(9, 2),
        obj_find="Подбирай петарды (E) и бросай в повариху: левая кнопка мыши или F. Уворачивайся от еды!",
        obj_done="Повариха повержена! Беги к выходу!",
    )


FLOORS = [floor3, floor2, floor1, floor_arena]
ARENA_IDX = 3

TEACHER_TYPES = {
    "zavuch": dict(name="Зам. Директора - Владлена Леонидовна", speed=92, chase=190, fov=62, radius=300, reaction=0.65,
                   wait=0.9, quote="— Ваня?! Ты что тут делаешь ночью?! Мне монопинисуально почему ты здесь, беги кабанчиком ко мне в кабинет!"),
    "director": dict(name="Директор школы - Маргарита Павловна", speed=88, chase=186, fov=66, radius=310, reaction=0.7,
                     wait=1.0, quote="— Вот ты где! Ночью, в моём кабинете, да ещё и с петардами?! Завтра с родителями ко мне!"),
    "himichka": dict(name="Химичка - Тамара Ивановна", speed=92, chase=190, fov=62, radius=300, reaction=0.65,
                     wait=0.9, quote="— Попался, голубчик! Ты мне ещё за лабораторную должен!"),
    "physruk": dict(name="Физрук", speed=108, chase=212, fov=70, radius=270, reaction=0.55,
                    wait=0.5, quote="— Попался! Двадцать отжиманий и объяснительная!"),
    "guard": dict(name="Сторож", speed=80, chase=185, fov=48, radius=360, reaction=0.8,
                  wait=1.4, quote="— Стоять! А ну свети сюда… Ах, ты чё тут забыл!"),
}

INTRO_SLIDES = [
    ("22:00", "Школа №27. Новогодний бал закончился, свет в актовом зале погас, "
              "все разошлись по домам.\n\nВсе — кроме тебя."),
    ("ЗАБЫТЫЙ", "Ты, Иван, задержался в кабинете физики: искал свою контрольную, "
                "которую накануне «случайно» забрал кто-то из учителей. "
                "Присел за последнюю парту… и уснул."),
    ("23:40", "Тебя будит щелчок замка. Темно, двери заперты, а по коридорам "
              "кто-то ходит с фонарём. Это точно не уборщица."),
    ("ЗАПИСКА", "На парте лежит листок:\n«Не доверяй никому. Выпускной экзамен продан. "
                "Найди три страницы журнала — они всё докажут. Выберись до рассвета. — Друг»."),
    ("ПЛАН", "Двигайся тихо (Shift), прячься среди курток, закрывай за собой двери "
             "и не попадайся в свет фонарей.\n\nТри страницы. Один выход."),
]

BOSS_INTRO_SLIDES = [
    ("СТОЛОВАЯ", "Главный выход — через столовую. Ты осторожно толкаешь дверь… "
                 "и под потолком вспыхивает свет."),
    ("ТЁТЯ СВЕТА", "Посреди зала стоит повариха тётя Света — размером с холодильник, "
                  "с половником наперевес.\n\n— Я всё слышала, Ванёк. Ответы к билетам "
                  "передавали в моих пирожках. Три страницы останутся здесь — вместе с тобой!"),
    ("ПЕТАРДЫ", "На полу — забытые после бала петарды. Подбирай их (E) и бросай в повариху: "
                "левая кнопка мыши или F. Уворачивайся от котлет, каши, макарон и компота!"),
]

ENDING_SLIDES = [
    ("ТИШИНА", "Последняя петарда хлопает — и тётя Света садится прямо в кастрюлю с компотом.\n\n"
               "— Ладно, ладно… сдаюсь, — бурчит она. — Иди уже. Путь свободен."),
    ("РАССВЕТ", "Ты наваливаешься на тяжёлую дверь главного входа. Холодный воздух, "
                "снег, первые лучи солнца. Три страницы журнала жгут карман."),
    ("НА КРЫЛЬЦЕ", "У ступенек стоит Ирина Петровна — завуч. Та самая, от которой ты "
                   "прятался всю ночь. В руке термос, на лице — довольная улыбка."),
    ("ПРАВДА", "— Молодец, Ваня. Записку оставила я. Кто-то продаёт экзамены, а я не "
               "знала, кому верить. Мне был нужен свидетель, которого никто не заметит. "
               "Я ходила с фонарём, чтобы виновные думали, что школа пуста."),
    ("ФИНАЛ", "Страницы ведут к физруку Борису Сергеевичу, сторожу Михалычу, который "
              "«не умеет читать», зато отлично считает деньги, и поварихе тёте Свете.\n\nЭкзамен отменён, "
              "а тебе поставили «отлично» по физике — за ночную практику по скрытности."),
]



# Звук
class Sfx:
    def __init__(self):
        self.enabled = False
        self.muted = False
        self.sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            fmt = pygame.mixer.get_init()
            if fmt and fmt[1] == -16:
                self.rate = fmt[0]
                self.channels = fmt[2]
                self.enabled = True
                self._build()
        except Exception:
            self.enabled = False

    def _tone(self, segments, vol=0.35):
        data = array.array("h")
        rnd = random.Random(7)
        phase = 0.0
        total = sum(s[2] for s in segments)
        n_total = max(1, int(total * self.rate))
        idx = 0
        for f0, f1, dur, wave in segments:
            n = max(1, int(dur * self.rate))
            for i in range(n):
                k = i / n
                f = f0 + (f1 - f0) * k
                phase += 2 * math.pi * f / self.rate
                if wave == "sine":
                    v = math.sin(phase)
                elif wave == "square":
                    v = 1.0 if math.sin(phase) >= 0 else -1.0
                elif wave == "saw":
                    v = ((phase / (2 * math.pi)) % 1.0) * 2 - 1
                else:
                    v = rnd.uniform(-1, 1)
                env = min(1.0, i / 120.0) * (1.0 - idx / n_total) ** 1.3
                s = int(clamp(v * env * vol, -1, 1) * 32000)
                for _ in range(self.channels):
                    data.append(s)
                idx += 1
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _build(self):
        self.sounds["pick"] = self._tone([(660, 660, 0.08, "sine"), (990, 990, 0.14, "sine")], 0.4)
        self.sounds["note"] = self._tone([(523, 523, 0.1, "sine"), (659, 659, 0.1, "sine"),
                                          (784, 784, 0.2, "sine")], 0.4)
        self.sounds["door"] = self._tone([(170, 110, 0.18, "saw"), (60, 60, 0.05, "noise")], 0.25)
        self.sounds["unlock"] = self._tone([(900, 900, 0.04, "square"), (1300, 1300, 0.06, "square")], 0.2)
        self.sounds["locked"] = self._tone([(200, 200, 0.07, "square"), (150, 150, 0.1, "square")], 0.2)
        self.sounds["alert"] = self._tone([(880, 880, 0.1, "square"), (1175, 1175, 0.16, "square")], 0.25)
        self.sounds["ping"] = self._tone([(520, 480, 0.12, "sine")], 0.3)
        self.sounds["stun"] = self._tone([(140, 45, 0.22, "sine"), (100, 100, 0.06, "noise")], 0.5)
        self.sounds["stairs"] = self._tone([(300, 500, 0.25, "sine")], 0.3)
        self.sounds["caught"] = self._tone([(600, 120, 0.5, "saw")], 0.35)
        self.sounds["menu"] = self._tone([(740, 740, 0.05, "sine")], 0.25)
        self.sounds["throw"] = self._tone([(420, 900, 0.1, "sine")], 0.25)
        self.sounds["boom"] = self._tone([(160, 40, 0.4, "noise"), (90, 40, 0.2, "sine")], 0.5)
        self.sounds["hurt"] = self._tone([(320, 90, 0.22, "saw")], 0.35)
        self.sounds["splat"] = self._tone([(220, 110, 0.08, "noise")], 0.18)
        self.sounds["win"] = self._tone([(523, 523, 0.15, "sine"), (659, 659, 0.15, "sine"),
                                         (784, 784, 0.15, "sine"), (1047, 1047, 0.4, "sine")], 0.4)

    def play(self, name):
        if self.enabled and not self.muted and name in self.sounds:
            try:
                self.sounds[name].play()
            except Exception:
                pass



# Текстуры
THEMES = [
    {"kind": "parquet", "a": (138, 98, 62), "wall": (74, 80, 108)},
    {"kind": "lino", "a": (96, 128, 116), "b": (82, 112, 102), "wall": (84, 100, 96)},
    {"kind": "marble", "a": (190, 184, 168), "b": (134, 130, 124), "wall": (108, 90, 86)},
    {"kind": "lino", "a": (206, 214, 220), "b": (180, 194, 206), "wall": (98, 108, 122)},
]


def floor_parquet(base, rng):
    s = pygame.Surface((TILE, TILE))
    s.fill(base)
    ph = 16
    for i in range(4):
        y = i * ph
        c = shade(base, rng.uniform(0.9, 1.08))
        pygame.draw.rect(s, c, (0, y, TILE, ph))
        seam = rng.randint(10, 54)
        pygame.draw.line(s, shade(base, 0.7), (seam, y), (seam, y + ph - 1), 1)
        pygame.draw.line(s, shade(base, 0.68), (0, y), (TILE, y), 1)
        pygame.draw.line(s, shade(base, 1.14), (0, y + 1), (TILE, y + 1), 1)
        for _ in range(3):
            gx = rng.randint(0, TILE - 16)
            gy = y + rng.randint(4, ph - 4)
            pygame.draw.line(s, shade(c, 0.88), (gx, gy), (gx + rng.randint(6, 14), gy), 1)
    return s


def floor_lino(a, b, rng):
    s = pygame.Surface((TILE, TILE))
    half = TILE // 2
    for i in range(2):
        for j in range(2):
            c = a if (i + j) % 2 == 0 else b
            pygame.draw.rect(s, c, (i * half, j * half, half, half))
    for _ in range(45):
        x, y = rng.randint(0, TILE - 1), rng.randint(0, TILE - 1)
        c = s.get_at((x, y))
        f = rng.choice((0.86, 1.12))
        s.set_at((x, y), shade((c[0], c[1], c[2]), f))
    pygame.draw.rect(s, shade(a, 0.78), (0, 0, TILE, TILE), 1)
    return s


def floor_marble(a, b, rng, parity):
    base = a if parity == 0 else b
    s = pygame.Surface((TILE, TILE))
    s.fill(base)
    for _ in range(3):
        x, y = rng.randint(0, TILE - 1), rng.randint(0, TILE - 1)
        pts = [(x, y)]
        for _k in range(4):
            x = clamp(x + rng.randint(-14, 14), 0, TILE - 1)
            y = clamp(y + rng.randint(-14, 14), 0, TILE - 1)
            pts.append((x, y))
        for k in range(len(pts) - 1):
            pygame.draw.line(s, shade(base, 1.12 if parity == 0 else 1.22), pts[k], pts[k + 1], 1)
    pygame.draw.rect(s, shade(base, 0.82), (0, 0, TILE, TILE), 1)
    pygame.draw.line(s, shade(base, 1.15), (1, 1), (TILE - 2, 1), 1)
    return s


def make_wall(base, rng):
    s = pygame.Surface((TILE, TILE))
    s.fill(shade(base, 0.62))
    for r in range(4):
        off = 0 if r % 2 == 0 else 16
        for x in range(-off, TILE, 32):
            c = shade(base, rng.uniform(0.88, 1.12))
            pygame.draw.rect(s, c, (x + 1, r * 16 + 1, 30, 14))
            pygame.draw.line(s, shade(c, 1.2), (x + 1, r * 16 + 1), (x + 30, r * 16 + 1), 1)
    pygame.draw.line(s, shade(base, 1.45), (0, 0), (TILE - 1, 0), 2)
    pygame.draw.line(s, shade(base, 0.4), (0, TILE - 1), (TILE - 1, TILE - 1), 3)
    return s


def make_desk(rng):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 80), (8, 14, 52, 42), border_radius=7)
    chair = rng.choice([(70, 100, 160), (160, 80, 70), (80, 130, 90)])
    pygame.draw.rect(s, chair, (20, 40, 24, 16), border_radius=5)
    pygame.draw.rect(s, shade(chair, 0.6), (20, 40, 24, 16), 2, border_radius=5)
    pygame.draw.rect(s, (156, 112, 66), (6, 8, 52, 34), border_radius=5)
    pygame.draw.rect(s, (96, 64, 36), (6, 8, 52, 34), 2, border_radius=5)
    pygame.draw.line(s, (178, 134, 84), (10, 12), (52, 12), 1)
    book = rng.choice([(220, 220, 230), (90, 140, 210), (210, 90, 90)])
    pygame.draw.rect(s, book, (12, 16, 18, 13))
    pygame.draw.rect(s, shade(book, 0.6), (12, 16, 18, 13), 1)
    pygame.draw.line(s, (60, 60, 70), (36, 20), (50, 20), 2)
    return s


def make_pillar():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.circle(s, (0, 0, 0, 90), (34, 36), 27)
    pygame.draw.circle(s, (170, 164, 150), (32, 32), 25)
    pygame.draw.circle(s, (210, 204, 188), (30, 30), 18)
    pygame.draw.circle(s, (120, 114, 104), (32, 32), 25, 3)
    return s


def make_coats(rng, variant):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (0, 0, TILE, TILE))
    pygame.draw.rect(s, (60, 42, 28), (2, 28, 60, 7), border_radius=3)
    palette = [(200, 70, 70), (70, 110, 200), (230, 180, 60), (90, 170, 110),
               (170, 90, 190), (60, 60, 70), (210, 120, 60)]
    for i in range(4):
        x = 9 + i * 15
        c = palette[(variant * 3 + i * 2) % len(palette)]
        pygame.draw.ellipse(s, shade(c, 0.55), (x - 7, 14, 15, 34))
        pygame.draw.ellipse(s, c, (x - 7, 12, 15, 34))
        pygame.draw.circle(s, shade(c, 1.2), (x, 18), 5)
        pygame.draw.line(s, shade(c, 0.6), (x, 20), (x, 42), 1)
    return s


def make_stairs(up, font):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (46, 40, 36), (0, 0, TILE, TILE))
    steps = 6
    for i in range(steps):
        k = i if up else steps - 1 - i
        c = shade((176, 150, 110), 0.55 + 0.1 * k)
        y = i * (TILE // steps)
        pygame.draw.rect(s, c, (6, y, TILE - 12, TILE // steps - 1))
        pygame.draw.line(s, shade(c, 1.3), (6, y), (TILE - 7, y), 1)
    pygame.draw.rect(s, (90, 96, 110), (0, 0, 6, TILE))
    pygame.draw.rect(s, (90, 96, 110), (TILE - 6, 0, 6, TILE))
    pygame.draw.rect(s, (200, 205, 220), (0, 0, 6, TILE), 1)
    pygame.draw.rect(s, (200, 205, 220), (TILE - 6, 0, 6, TILE), 1)
    cx, cy = TILE // 2, TILE // 2
    if up:
        pts = [(cx, cy - 13), (cx + 12, cy + 8), (cx - 12, cy + 8)]
    else:
        pts = [(cx, cy + 13), (cx + 12, cy - 8), (cx - 12, cy - 8)]
    pygame.draw.polygon(s, (255, 235, 150), pts)
    pygame.draw.polygon(s, (120, 90, 30), pts, 2)
    return s


def make_exit(left, font):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (60, 70, 82), (0, 0, TILE, TILE))
    pygame.draw.rect(s, (110, 126, 146), (2, 2, TILE - 4, TILE - 4), border_radius=3)
    pygame.draw.rect(s, (80, 94, 112), (8, 8, TILE - 16, TILE - 16), border_radius=3)
    pygame.draw.rect(s, (150, 190, 220), (12, 12, TILE - 24, 18), border_radius=2)   # стекло
    hx = TILE - 9 if left else 9
    pygame.draw.rect(s, (230, 200, 90), (hx - 3, 34, 6, 18), border_radius=2)
    pygame.draw.line(s, (40, 46, 56), (TILE - 1 if left else 0, 0), (TILE - 1 if left else 0, TILE), 2)
    return s


def make_key_icon():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.circle(s, (255, 220, 90, 55), (32, 32), 28)
    pygame.draw.circle(s, (255, 220, 90, 40), (32, 32), 22)
    gold, dark = (255, 214, 80), (140, 100, 20)
    pygame.draw.circle(s, gold, (23, 32), 9)
    pygame.draw.circle(s, (40, 30, 10), (23, 32), 4)
    pygame.draw.circle(s, dark, (23, 32), 9, 2)
    pygame.draw.rect(s, gold, (30, 29, 22, 6))
    pygame.draw.rect(s, gold, (42, 35, 5, 8))
    pygame.draw.rect(s, gold, (49, 35, 5, 6))
    pygame.draw.rect(s, dark, (30, 29, 22, 6), 1)
    return s


def make_note_icon():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.circle(s, (120, 220, 255, 50), (32, 32), 28)
    pygame.draw.circle(s, (120, 220, 255, 35), (32, 32), 22)
    pygame.draw.rect(s, (0, 0, 0, 70), (17, 14, 32, 40), border_radius=3)
    pygame.draw.rect(s, (246, 242, 224), (15, 11, 32, 40), border_radius=3)
    pygame.draw.rect(s, (150, 140, 110), (15, 11, 32, 40), 2, border_radius=3)
    for i in range(5):
        pygame.draw.line(s, (110, 110, 140), (20, 19 + i * 6), (42, 19 + i * 6), 1)
    pygame.draw.polygon(s, (200, 190, 160), [(47, 11), (47, 21), (37, 11)])
    return s


def make_glow(color, radius):
    s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(radius, 0, -3):
        a = int(70 * (1 - r / radius) ** 1.6)
        pygame.draw.circle(s, (color[0], color[1], color[2], a), (radius, radius), r)
    return s


# танцующие учителя
DANCE_F = ("dance_f1", "dance_f2", "dance_f3", "dance_f4")
DANCE_M = ("dance_m1", "dance_m2", "dance_m3", "dance_m4")
DANCER_SPECS = {
    "dance_f1": dict(body=(40, 150, 160), hair=(60, 36, 28), shoe=(40, 30, 40)),
    "dance_f2": dict(body=(214, 90, 150), hair=(30, 24, 26), shoe=(120, 30, 70)),
    "dance_f3": dict(body=(120, 78, 190), hair=(170, 70, 40), shoe=(50, 30, 70)),
    "dance_f4": dict(body=(70, 160, 96), hair=(226, 196, 120), shoe=(40, 60, 44)),
    "dance_m1": dict(body=(40, 52, 96), hair=(44, 34, 28), shoe=(24, 24, 30)),
    "dance_m2": dict(body=(110, 70, 44), hair=(150, 150, 156), shoe=(40, 28, 20)),
    "dance_m3": dict(body=(90, 94, 104), hair=(236, 206, 176), shoe=(24, 24, 30)),
    "dance_m4": dict(body=(120, 30, 46), hair=(20, 20, 24), shoe=(30, 20, 20)),
}


def hsv(h, sat=1.0, val=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, sat, val)
    return (int(r * 255), int(g * 255), int(b * 255))


def make_disco_light(color, radius):
    s = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -1):
        k = (1.0 - r / float(radius)) ** 1.4
        pygame.draw.circle(s, (int(color[0] * k), int(color[1] * k), int(color[2] * k)), (radius, radius), r)
    return s


def make_character(style, step):
    S = 56
    c = S // 2
    s = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, 70), (c - 20, c - 17, 40, 36))
    specs = {
        "player": dict(body=(50, 190, 120), hair=(84, 52, 30), shoe=(235, 235, 240)),
        "zavuch": dict(body=(214, 28, 52), hair=(238, 208, 112), shoe=(150, 14, 38)),
        "physruk": dict(body=(48, 100, 205), hair=(32, 30, 30), shoe=(235, 235, 240)),
        "guard": dict(body=(104, 116, 92), hair=(160, 160, 160), shoe=(36, 36, 30)),
        "director": dict(body=(38, 56, 108), hair=(196, 196, 208), shoe=(30, 26, 34)),
        "himichka": dict(body=(232, 238, 244), hair=(150, 92, 52), shoe=(70, 70, 84)),
    }
    specs.update(DANCER_SPECS)
    sp = specs[style]
    dress = style == "zavuch" or style in DANCE_F
    skin = (240, 200, 170)
    fwd = 7 if step == 0 else -7
    for side, off in ((-1, fwd), (1, -fwd)):
        if dress:
            # туфли на каблуках: острый носок и тонкий каблук
            fx, fy = c + off, c + side * 9
            toe = [(fx - 4, fy - 3), (fx + 3, fy - 3), (fx + 10, fy), (fx + 3, fy + 3), (fx - 4, fy + 3)]
            pygame.draw.polygon(s, sp["shoe"], toe)
            pygame.draw.polygon(s, (70, 6, 20), toe, 1)
            pygame.draw.circle(s, (30, 8, 14), (fx - 5, fy), 2)
        else:
            pygame.draw.ellipse(s, sp["shoe"], (c + off - 6, c + side * 9 - 4, 12, 8))
            pygame.draw.ellipse(s, shade(sp["shoe"], 0.5), (c + off - 6, c + side * 9 - 4, 12, 8), 1)
    if style == "player":
        pygame.draw.rect(s, (205, 95, 40), (c - 20, c - 11, 12, 22), border_radius=4)
        pygame.draw.rect(s, (120, 50, 20), (c - 20, c - 11, 12, 22), 2, border_radius=4)
    if dress:
        # юбка платья расходится колоколом
        pygame.draw.ellipse(s, (232, 46, 70), (c - 17, c - 21, 28, 42))
        pygame.draw.ellipse(s, (120, 10, 30), (c - 17, c - 21, 28, 42), 2)
        pygame.draw.line(s, (170, 16, 40), (c - 12, c - 14), (c - 4, c - 4), 1)
        pygame.draw.line(s, (170, 16, 40), (c - 12, c + 14), (c - 4, c + 4), 1)
    pygame.draw.ellipse(s, sp["body"], (c - 10, c - 18, 22, 36))
    pygame.draw.ellipse(s, shade(sp["body"], 0.55), (c - 10, c - 18, 22, 36), 2)
    if dress:
        # открытые плечи, платье без рукавов
        for side in (-1, 1):
            pygame.draw.circle(s, skin, (c + 8, c + side * 16), 5)
            pygame.draw.circle(s, (210, 160, 134), (c + 8, c + side * 16), 5, 1)
            pygame.draw.circle(s, skin, (c + 12, c + side * 16), 3)
        pygame.draw.ellipse(s, skin, (c + 6, c - 8, 7, 16))
    elif style == "director":
        for side in (-1, 1):
            pygame.draw.circle(s, sp["body"], (c + 8, c + side * 16), 5)
            pygame.draw.circle(s, shade(sp["body"], 0.55), (c + 8, c + side * 16), 5, 1)
            pygame.draw.circle(s, skin, (c + 12, c + side * 16), 3)
        pygame.draw.line(s, (220, 220, 232), (c + 6, c - 8), (c + 6, c + 8), 2)
        pygame.draw.circle(s, (230, 200, 90), (c + 4, c - 12), 2)
    else:
        for side in (-1, 1):
            pygame.draw.circle(s, sp["body"], (c + 8, c + side * 16), 5)
            pygame.draw.circle(s, shade(sp["body"], 0.55), (c + 8, c + side * 16), 5, 1)
            pygame.draw.circle(s, skin, (c + 12, c + side * 16), 3)
    if style == "guard":
        pygame.draw.rect(s, (60, 60, 60), (c + 12, c + 13, 14, 7), border_radius=2)
        pygame.draw.rect(s, (255, 240, 150), (c + 24, c + 13, 4, 7))
    if dress:
        # длинные волосы, ложатся на спину
        pygame.draw.ellipse(s, sp["hair"], (c - 22, c - 13, 24, 26))
        pygame.draw.ellipse(s, shade(sp["hair"], 0.6), (c - 22, c - 13, 24, 26), 1)
        pygame.draw.ellipse(s, sp["hair"], (c - 15, c - 17, 14, 12))
        pygame.draw.ellipse(s, sp["hair"], (c - 15, c + 5, 14, 12))
    if style == "director":
        pygame.draw.circle(s, shade(sp["hair"], 0.8), (c - 12, c), 6)
        pygame.draw.circle(s, shade(sp["hair"], 0.5), (c - 12, c), 6, 1)
    if style == "himichka":
        pygame.draw.circle(s, shade(sp["hair"], 0.85), (c - 11, c), 6)
    pygame.draw.circle(s, sp["hair"], (c, c), 11)
    pygame.draw.ellipse(s, skin, (c + 1, c - 8, 11, 16))
    if dress:
        pygame.draw.ellipse(s, sp["hair"], (c - 1, c - 10, 8, 20))   # чёлка и пряди у лица
        pygame.draw.ellipse(s, skin, (c + 3, c - 8, 9, 16))
        for side in (-1, 1):
            pygame.draw.circle(s, (20, 20, 30), (c + 8, c + side * 3), 2)           # обычные глаза
            pygame.draw.circle(s, (255, 214, 90), (c - 1, c + side * 11), 2)       # серьги
    elif style == "director":
        for side in (-1, 1):
            pygame.draw.circle(s, (20, 20, 30), (c + 9, c + side * 4), 2)
            pygame.draw.circle(s, (60, 60, 80), (c + 9, c + side * 4), 4, 1)       # очки
        pygame.draw.line(s, (60, 60, 80), (c + 9, c - 1), (c + 9, c + 1), 1)
        pygame.draw.ellipse(s, (170, 60, 80), (c + 10, c - 2, 3, 4))
    elif style == "himichka":
        for side in (-1, 1):
            pygame.draw.circle(s, (20, 20, 30), (c + 9, c + side * 4), 2)
            pygame.draw.circle(s, (80, 170, 150), (c + 9, c + side * 4), 4, 1)     # защитные очки
        pygame.draw.line(s, (80, 170, 150), (c + 9, c - 1), (c + 9, c + 1), 1)
        pygame.draw.line(s, (180, 190, 200), (c - 2, c - 16), (c - 2, c + 16), 1)  # халат застёгнут
    elif style == "physruk":
        pygame.draw.ellipse(s, (210, 50, 50), (c - 8, c - 11, 20, 22))
        pygame.draw.rect(s, (210, 50, 50), (c + 8, c - 8, 7, 16))
        pygame.draw.circle(s, (255, 255, 255), (c + 6, c + 15), 2)
    elif style == "guard":
        pygame.draw.ellipse(s, (60, 70, 56), (c - 9, c - 11, 18, 22))
        pygame.draw.circle(s, (20, 20, 20), (c + 8, c - 3), 2)
        pygame.draw.circle(s, (20, 20, 20), (c + 8, c + 3), 2)
    else:
        pygame.draw.circle(s, (20, 20, 30), (c + 8, c - 3), 2)
        pygame.draw.circle(s, (20, 20, 30), (c + 8, c + 3), 2)
    return s


def make_boss_sprite():
    S = 132
    c = S // 2
    s = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, 80), (c - 54, c - 50, 108, 104))
    for side in (-1, 1):
        pygame.draw.circle(s, (238, 238, 244), (c + 14, c + side * 40), 16)
        pygame.draw.circle(s, (180, 180, 196), (c + 14, c + side * 40), 16, 2)
        pygame.draw.circle(s, (232, 172, 150), (c + 30, c + side * 43), 9)
    pygame.draw.line(s, (130, 130, 144), (c + 32, c + 43), (c + 60, c + 43), 5)
    pygame.draw.circle(s, (176, 176, 190), (c + 64, c + 43), 10)
    pygame.draw.circle(s, (110, 110, 124), (c + 64, c + 43), 10, 2)
    pygame.draw.ellipse(s, (214, 88, 120), (c - 38, c - 50, 78, 100))
    pygame.draw.ellipse(s, (120, 36, 62), (c - 38, c - 50, 78, 100), 3)
    pygame.draw.ellipse(s, (246, 246, 250), (c - 16, c - 38, 46, 76))
    pygame.draw.ellipse(s, (196, 196, 210), (c - 16, c - 38, 46, 76), 2)
    pygame.draw.line(s, (200, 200, 214), (c + 4, c - 32), (c + 4, c + 32), 1)
    pygame.draw.circle(s, (236, 182, 162), (c + 18, c), 21)
    for side in (-1, 1):
        pygame.draw.circle(s, (240, 120, 124), (c + 30, c + side * 10), 5)
        pygame.draw.circle(s, (30, 24, 24), (c + 31, c + side * 6), 2)
    pygame.draw.line(s, (150, 40, 50), (c + 36, c - 4), (c + 36, c + 4), 2)
    for k in range(8):
        a = k * math.pi / 4.0
        pygame.draw.circle(s, (252, 252, 255), (int(c + 2 + math.cos(a) * 20), int(c + math.sin(a) * 20)), 8)
        pygame.draw.circle(s, (214, 214, 226), (int(c + 2 + math.cos(a) * 20), int(c + math.sin(a) * 20)), 8, 1)
    pygame.draw.circle(s, (252, 252, 255), (c + 2, c), 20)
    pygame.draw.circle(s, (214, 214, 226), (c + 2, c), 20, 2)
    return s


def make_food(kind):
    S = 44
    c = S // 2
    s = pygame.Surface((S, S), pygame.SRCALPHA)
    if kind == "cutlet":
        pygame.draw.ellipse(s, (96, 58, 24), (5, 9, 34, 26))
        pygame.draw.ellipse(s, (170, 104, 46), (7, 11, 30, 22))
        for i in range(7):
            pygame.draw.circle(s, (206, 140, 70), (12 + (i * 7) % 22, 15 + (i * 5) % 14), 2)
    elif kind == "plate":
        pygame.draw.circle(s, (250, 250, 255), (c, c), 20)
        pygame.draw.circle(s, (170, 176, 196), (c, c), 20, 2)
        pygame.draw.circle(s, (226, 228, 240), (c, c), 14)
        pygame.draw.circle(s, (242, 218, 150), (c, c), 10)
        pygame.draw.circle(s, (255, 240, 120), (c + 2, c - 2), 3)
    elif kind == "pasta":
        for i in range(6):
            y = 10 + i * 5
            pygame.draw.line(s, (240, 210, 110), (6, y), (22, y + 6), 3)
            pygame.draw.line(s, (240, 210, 110), (22, y + 6), (38, y), 3)
        for i in range(4):
            pygame.draw.circle(s, (200, 60, 40), (10 + i * 8, 14 + (i * 9) % 16), 3)
    else:   # compote
        pygame.draw.circle(s, (210, 232, 255), (c, c), 17)
        pygame.draw.circle(s, (120, 150, 190), (c, c), 17, 2)
        pygame.draw.circle(s, (150, 36, 84), (c, c), 13)
        for pt in ((15, 17), (26, 24), (19, 28)):
            pygame.draw.circle(s, (224, 44, 64), pt, 3)
        pygame.draw.circle(s, (255, 255, 255), (c - 6, c - 7), 3)
    return s


def make_cracker_icon():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.circle(s, (255, 130, 60, 55), (32, 32), 28)
    pygame.draw.circle(s, (255, 130, 60, 40), (32, 32), 22)
    pygame.draw.line(s, (120, 20, 20), (21, 47), (41, 23), 11)
    pygame.draw.line(s, (214, 44, 44), (21, 47), (41, 23), 8)
    for k in range(3):
        px, py = 25 + k * 6, 42 - k * 8
        pygame.draw.line(s, (240, 210, 70), (px - 3, py - 2), (px + 3, py + 2), 2)
    pygame.draw.line(s, (60, 60, 60), (41, 23), (46, 15), 2)
    pygame.draw.circle(s, (255, 236, 130), (47, 13), 4)
    pygame.draw.circle(s, (255, 150, 60), (47, 13), 4, 1)
    return s


def draw_heart(surf, cx, cy, size, color):
    r = int(size * 0.27)
    pygame.draw.circle(surf, color, (int(cx - size * 0.25), int(cy - size * 0.12)), r)
    pygame.draw.circle(surf, color, (int(cx + size * 0.25), int(cy - size * 0.12)), r)
    pygame.draw.polygon(surf, color, ipts([(cx - size * 0.5, cy - size * 0.02),
                                           (cx + size * 0.5, cy - size * 0.02),
                                           (cx, cy + size * 0.5)]))


# --------------------------------------------------------------------------
# Текстуры помещений 1 этажа (процедурные)
# --------------------------------------------------------------------------
POSTER_COLORS = {"red": (200, 70, 70), "blue": (70, 110, 200), "green": (80, 160, 100),
                 "yellow": (226, 190, 70), "gold": (214, 170, 60), "purple": (140, 90, 190)}

# вид пола: (генератор, цвет A, цвет B)
FLOOR_KINDS = {
    "corridor": ("marble", (206, 200, 184), (178, 172, 158)),
    "gym": ("parquet", (206, 160, 96), None),
    "locker": ("lino", (122, 130, 144), (110, 118, 132)),
    "theater": ("parquet", (92, 58, 42), None),
    "stage": ("parquet", (176, 126, 74), None),
    "stone": ("marble", (150, 150, 158), (130, 130, 138)),
    "tech": ("lino", (132, 128, 120), (120, 116, 108)),
    "wood_warm": ("parquet", (158, 114, 74), None),
    "carpet_blue": ("carpet", (58, 78, 130), None),
    "carpet_red": ("carpet", (146, 34, 50), None),
    "cloak": ("lino", (110, 126, 150), (100, 116, 140)),
    "class": ("lino", (184, 198, 152), (170, 186, 140)),
    "wc": ("tiles", (214, 232, 240), (180, 208, 222)),
    "canteen": ("tiles", (232, 222, 196), (200, 128, 96)),
    "storage": ("lino", (120, 114, 106), (106, 100, 94)),
    "sport": ("lino", (104, 142, 124), (92, 130, 112)),
    "library": ("parquet", (126, 88, 56), None),
    "council": ("carpet", (66, 50, 112), None),
    "med": ("tiles", (236, 242, 244), (198, 226, 228)),
    "dance": ("tiles", (44, 38, 64), (32, 28, 50)),
}


def floor_carpet(base, rng):
    s = pygame.Surface((TILE, TILE))
    s.fill(base)
    for _ in range(80):
        s.set_at((rng.randint(0, TILE - 1), rng.randint(0, TILE - 1)), shade(base, rng.choice((0.85, 1.14))))
    pygame.draw.polygon(s, shade(base, 0.8), [(32, 6), (58, 32), (32, 58), (6, 32)], 2)
    pygame.draw.polygon(s, shade(base, 1.25), [(32, 14), (50, 32), (32, 50), (14, 32)], 1)
    pygame.draw.circle(s, shade(base, 1.3), (32, 32), 4)
    pygame.draw.rect(s, shade(base, 0.9), (0, 0, TILE, TILE), 1)
    return s


def floor_tiles(a, b, rng):
    s = pygame.Surface((TILE, TILE))
    q = TILE // 4
    for i in range(4):
        for j in range(4):
            c = a if (i + j) % 2 == 0 else b
            pygame.draw.rect(s, shade(c, rng.uniform(0.96, 1.04)), (i * q, j * q, q, q))
    for i in range(5):
        pygame.draw.line(s, shade(a, 0.7), (i * q, 0), (i * q, TILE), 1)
        pygame.draw.line(s, shade(a, 0.7), (0, i * q), (TILE, i * q), 1)
    return s


def make_chair(variant):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (9, 10, 48, 50), border_radius=8)
    col = (150, 30, 52) if variant % 2 == 0 else (136, 26, 46)
    pygame.draw.rect(s, shade(col, 0.7), (6, 6, 52, 14), border_radius=6)
    pygame.draw.rect(s, shade(col, 1.15), (6, 6, 52, 14), 2, border_radius=6)
    pygame.draw.rect(s, col, (10, 20, 44, 34), border_radius=8)
    pygame.draw.rect(s, shade(col, 0.6), (10, 20, 44, 34), 2, border_radius=8)
    pygame.draw.rect(s, shade(col, 0.75), (4, 22, 8, 28), border_radius=3)
    pygame.draw.rect(s, shade(col, 0.75), (52, 22, 8, 28), border_radius=3)
    pygame.draw.line(s, shade(col, 1.3), (16, 28), (48, 28), 1)
    return s


def make_table(l, r, u, d):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    x0, x1 = (0 if l else 4), (TILE if r else TILE - 4)
    y0, y1 = (0 if u else 4), (TILE if d else TILE - 4)
    pygame.draw.rect(s, (0, 0, 0, 60), (x0 + 3, y0 + 4, x1 - x0, y1 - y0))
    pygame.draw.rect(s, (112, 70, 34), (x0, y0, x1 - x0, y1 - y0))
    pygame.draw.rect(s, (44, 84, 64), (x0 + (0 if l else 7), y0 + (0 if u else 7),
                                       x1 - x0 - (0 if l else 7) - (0 if r else 7),
                                       y1 - y0 - (0 if u else 7) - (0 if d else 7)))
    edge = (66, 40, 18)
    if not u:
        pygame.draw.line(s, edge, (x0, y0), (x1 - 1, y0), 2)
    if not d:
        pygame.draw.line(s, edge, (x0, y1 - 1), (x1 - 1, y1 - 1), 2)
    if not l:
        pygame.draw.line(s, edge, (x0, y0), (x0, y1 - 1), 2)
    if not r:
        pygame.draw.line(s, edge, (x1 - 1, y0), (x1 - 1, y1 - 1), 2)
    return s


def make_shelf(variant):
    rng = random.Random(40 + variant)
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (3, 6, 60, 56))
    pygame.draw.rect(s, (92, 58, 30), (1, 2, 62, 60))
    pygame.draw.rect(s, (52, 32, 16), (1, 2, 62, 60), 2)
    for row in range(3):
        y = 6 + row * 18
        pygame.draw.rect(s, (60, 38, 20), (5, y + 14, 54, 3))
        x = 6
        while x < 56:
            w = rng.randint(4, 7)
            c = rng.choice([(190, 60, 60), (60, 100, 190), (220, 190, 70), (80, 160, 100), (230, 230, 220), (150, 90, 170)])
            pygame.draw.rect(s, c, (x, y + rng.randint(0, 3), w, 14 - rng.randint(0, 3)))
            x += w + 1
    return s


def make_sofa():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (5, 12, 58, 50), border_radius=10)
    c = (130, 52, 52)
    pygame.draw.rect(s, shade(c, 0.7), (2, 6, 60, 18), border_radius=8)
    pygame.draw.rect(s, c, (2, 20, 60, 38), border_radius=10)
    pygame.draw.rect(s, shade(c, 0.5), (2, 20, 60, 38), 2, border_radius=10)
    pygame.draw.line(s, shade(c, 0.55), (32, 24), (32, 54), 2)
    pygame.draw.rect(s, shade(c, 0.8), (2, 22, 9, 34), border_radius=4)
    pygame.draw.rect(s, shade(c, 0.8), (53, 22, 9, 34), border_radius=4)
    return s


def make_plant():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.circle(s, (0, 0, 0, 70), (35, 38), 24)
    pygame.draw.circle(s, (150, 92, 52), (32, 32), 17)
    pygame.draw.circle(s, (96, 56, 28), (32, 32), 17, 3)
    pygame.draw.circle(s, (80, 50, 30), (32, 32), 11)
    for k in range(8):
        a = k * math.pi / 4.0
        pygame.draw.ellipse(s, (60 + k * 6, 150 - k * 4, 70), (int(32 + math.cos(a) * 12) - 8, int(32 + math.sin(a) * 12) - 5, 16, 11))
    pygame.draw.circle(s, (96, 180, 96), (32, 32), 7)
    return s


def make_hoop():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 60), (8, 8, 50, 10))
    pygame.draw.rect(s, (245, 245, 250), (8, 2, 48, 9))
    pygame.draw.rect(s, (40, 40, 50), (8, 2, 48, 9), 2)
    pygame.draw.rect(s, (220, 60, 50), (27, 4, 10, 5), 1)
    pygame.draw.line(s, (90, 90, 100), (32, 11), (32, 24), 4)
    pygame.draw.circle(s, (240, 110, 30), (32, 36), 13, 3)
    for k in range(-2, 3):
        pygame.draw.line(s, (235, 235, 240), (32 + k * 4, 26), (32 + k * 2, 44), 1)
    pygame.draw.line(s, (235, 235, 240), (22, 33), (42, 33), 1)
    return s


def make_bench():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 60), (5, 16, 56, 34), border_radius=4)
    pygame.draw.rect(s, (60, 40, 24), (4, 14, 8, 36))
    pygame.draw.rect(s, (60, 40, 24), (52, 14, 8, 36))
    for i in range(3):
        pygame.draw.rect(s, (176, 126, 74), (6, 14 + i * 12, 52, 10), border_radius=3)
        pygame.draw.rect(s, (110, 74, 40), (6, 14 + i * 12, 52, 10), 1, border_radius=3)
    return s


def make_lockers(variant):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    base = (92, 114, 142) if variant % 2 == 0 else (110, 130, 120)
    pygame.draw.rect(s, (0, 0, 0, 60), (3, 5, 60, 58))
    pygame.draw.rect(s, base, (1, 1, 62, 62))
    pygame.draw.rect(s, shade(base, 0.55), (1, 1, 62, 62), 2)
    for i in range(3):
        x = 3 + i * 20
        pygame.draw.rect(s, shade(base, 1.12), (x, 4, 18, 56))
        pygame.draw.rect(s, shade(base, 0.6), (x, 4, 18, 56), 1)
        for k in range(3):
            pygame.draw.line(s, shade(base, 0.6), (x + 3, 9 + k * 3), (x + 14, 9 + k * 3), 1)
        pygame.draw.circle(s, (230, 220, 150), (x + 14, 34), 2)
    return s


def make_sink():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 60), (5, 8, 58, 54), border_radius=6)
    pygame.draw.rect(s, (236, 240, 244), (2, 4, 60, 56), border_radius=6)
    pygame.draw.rect(s, (150, 160, 175), (2, 4, 60, 56), 2, border_radius=6)
    pygame.draw.ellipse(s, (160, 196, 220), (12, 16, 40, 34))
    pygame.draw.ellipse(s, (110, 150, 180), (12, 16, 40, 34), 2)
    pygame.draw.circle(s, (170, 176, 186), (32, 12), 4)
    pygame.draw.circle(s, (60, 60, 70), (32, 36), 3)
    return s


def make_stall():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (0, 0, TILE, TILE))
    pygame.draw.ellipse(s, (236, 240, 244), (18, 6, 28, 26))
    pygame.draw.rect(s, (236, 240, 244), (22, 28, 20, 8))
    pygame.draw.rect(s, (196, 206, 216), (2, 2, 60, 60), 4)
    pygame.draw.rect(s, (150, 176, 196), (6, 38, 52, 22), border_radius=3)
    pygame.draw.rect(s, (96, 120, 140), (6, 38, 52, 22), 2, border_radius=3)
    pygame.draw.circle(s, (230, 220, 150), (50, 49), 3)
    return s


def make_curtain(variant):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 60), (0, 0, TILE, TILE))
    for i in range(8):
        c = (146, 22, 44) if (i + variant) % 2 == 0 else (112, 12, 34)
        pygame.draw.rect(s, c, (i * 8, 4, 8, 56))
        pygame.draw.line(s, shade(c, 1.35), (i * 8 + 1, 4), (i * 8 + 1, 59), 1)
    pygame.draw.rect(s, (214, 170, 60), (0, 0, TILE, 5))
    for i in range(8):
        pygame.draw.circle(s, (214, 170, 60), (i * 8 + 4, 61), 2)
    return s


def make_stairs_plain(up):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (46, 40, 36), (0, 0, TILE, TILE))
    steps = 6
    for i in range(steps):
        k = i if up else steps - 1 - i
        c = shade((176, 150, 110), 0.55 + 0.1 * k)
        y = i * (TILE // steps)
        pygame.draw.rect(s, c, (0, y, TILE, TILE // steps - 1))
        pygame.draw.line(s, shade(c, 1.3), (0, y), (TILE - 1, y), 1)
    return s


def make_stove(variant):
    """Кухонное оборудование столовой: холодильник, плита, мойка."""
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    steel = (176, 184, 194)
    pygame.draw.rect(s, (0, 0, 0, 70), (3, 5, 60, 58))
    pygame.draw.rect(s, steel, (1, 1, 62, 62), border_radius=3)
    pygame.draw.rect(s, shade(steel, 0.55), (1, 1, 62, 62), 2, border_radius=3)
    if variant % 3 == 0:    # холодильник
        pygame.draw.rect(s, shade(steel, 1.1), (5, 5, 54, 54), border_radius=2)
        pygame.draw.line(s, shade(steel, 0.6), (5, 32), (58, 32), 2)
        pygame.draw.rect(s, (70, 76, 86), (50, 10, 4, 16), border_radius=2)
        pygame.draw.rect(s, (70, 76, 86), (50, 38, 4, 16), border_radius=2)
    elif variant % 3 == 1:  # плита с кастрюлей
        for bx, by in ((18, 18), (46, 18), (18, 46), (46, 46)):
            pygame.draw.circle(s, (46, 46, 54), (bx, by), 11)
            pygame.draw.circle(s, (200, 90, 50), (bx, by), 7, 2)
        pygame.draw.circle(s, (150, 154, 164), (46, 46), 13)
        pygame.draw.circle(s, (96, 100, 110), (46, 46), 13, 2)
        pygame.draw.circle(s, (210, 150, 70), (46, 46), 8)
    else:                                                  # мойка
        pygame.draw.rect(s, (110, 124, 140), (8, 10, 48, 38), border_radius=6)
        pygame.draw.rect(s, (70, 84, 100), (8, 10, 48, 38), 2, border_radius=6)
        pygame.draw.circle(s, (50, 56, 66), (32, 29), 3)
        pygame.draw.rect(s, (90, 96, 108), (28, 52, 8, 7), border_radius=2)
    return s


def make_crates(variant):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (5, 7, 58, 56))
    if variant % 2 == 0:  # деревянный ящик
        wood = (176, 132, 78)
        pygame.draw.rect(s, wood, (3, 3, 58, 58))
        pygame.draw.rect(s, shade(wood, 0.5), (3, 3, 58, 58), 3)
        for k in range(1, 4):
            pygame.draw.line(s, shade(wood, 0.7), (3, 3 + k * 14), (60, 3 + k * 14), 1)
        pygame.draw.line(s, shade(wood, 0.55), (6, 6), (58, 58), 3)
        pygame.draw.line(s, shade(wood, 0.55), (58, 6), (6, 58), 3)
    else:  # картонные коробки
        card = (200, 164, 112)
        pygame.draw.rect(s, card, (4, 5, 34, 34))
        pygame.draw.rect(s, shade(card, 0.6), (4, 5, 34, 34), 2)
        pygame.draw.rect(s, (230, 220, 190), (17, 5, 8, 34))
        pygame.draw.rect(s, shade(card, 1.08), (28, 30, 32, 30))
        pygame.draw.rect(s, shade(card, 0.6), (28, 30, 32, 30), 2)
        pygame.draw.rect(s, (230, 220, 190), (41, 30, 7, 30))
    return s


def make_ballcart():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (6, 8, 56, 54), border_radius=8)
    pygame.draw.rect(s, (96, 108, 122), (4, 4, 56, 56), border_radius=8)
    pygame.draw.rect(s, (50, 58, 70), (4, 4, 56, 56), 3, border_radius=8)
    for bx, by, col in ((20, 20, (232, 120, 40)), (42, 20, (240, 240, 244)), (20, 42, (90, 170, 90)),
                        (42, 42, (232, 120, 40)), (31, 31, (220, 70, 70))):
        pygame.draw.circle(s, col, (bx, by), 9)
        pygame.draw.circle(s, shade(col, 0.5), (bx, by), 9, 2)
        pygame.draw.line(s, shade(col, 0.5), (bx - 8, by), (bx + 8, by), 1)
    return s


def make_cot():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (5, 6, 56, 58), border_radius=5)
    pygame.draw.rect(s, (226, 232, 238), (3, 2, 58, 60), border_radius=5)
    pygame.draw.rect(s, (140, 152, 166), (3, 2, 58, 60), 2, border_radius=5)
    pygame.draw.ellipse(s, (252, 252, 255), (12, 6, 40, 16))
    pygame.draw.ellipse(s, (180, 190, 204), (12, 6, 40, 16), 1)
    pygame.draw.rect(s, (96, 170, 186), (6, 26, 52, 33), border_radius=4)
    pygame.draw.rect(s, (60, 120, 140), (6, 26, 52, 33), 2, border_radius=4)
    for k in range(3):
        pygame.draw.line(s, (150, 210, 220), (10, 34 + k * 8), (54, 34 + k * 8), 1)
    pygame.draw.rect(s, (214, 60, 70), (28, 8, 8, 2))
    pygame.draw.rect(s, (214, 60, 70), (31, 5, 2, 8))
    return s


def make_trophy():
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, 70), (3, 6, 60, 58))
    pygame.draw.rect(s, (88, 56, 30), (1, 2, 62, 60))
    pygame.draw.rect(s, (46, 28, 14), (1, 2, 62, 60), 2)
    pygame.draw.rect(s, (36, 46, 76), (5, 6, 54, 52))
    pygame.draw.line(s, (120, 90, 50), (5, 32), (58, 32), 2)
    gold = (244, 200, 70)
    for cx in (17, 32, 47):
        pygame.draw.polygon(s, gold, [(cx - 7, 12), (cx + 7, 12), (cx + 4, 22), (cx - 4, 22)])
        pygame.draw.rect(s, gold, (cx - 1, 22, 3, 5))
        pygame.draw.rect(s, shade(gold, 0.7), (cx - 5, 27, 10, 3))
        pygame.draw.circle(s, gold, (cx, 46), 5)
        pygame.draw.circle(s, shade(gold, 0.6), (cx, 46), 5, 1)
        pygame.draw.rect(s, (200, 50, 60), (cx - 2, 49, 4, 7))
    pygame.draw.line(s, (255, 255, 255, 90), (8, 8), (20, 56), 2)
    return s


def draw_rug(surf, x0, y0, x1, y1, color):
    r = pygame.Rect(int(x0 * TILE) + 6, int(y0 * TILE) + 6, int((x1 - x0) * TILE) - 12, int((y1 - y0) * TILE) - 12)
    pygame.draw.rect(surf, shade(color, 0.7), r, border_radius=10)
    pygame.draw.rect(surf, color, r.inflate(-12, -12), border_radius=8)
    pygame.draw.rect(surf, (226, 190, 96), r.inflate(-24, -24), 2, border_radius=6)
    cx, cy = r.center
    pygame.draw.polygon(surf, shade(color, 1.25), [(cx, cy - 22), (cx + 22, cy), (cx, cy + 22), (cx - 22, cy)], 2)
    pygame.draw.circle(surf, (226, 190, 96), (cx, cy), 5, 2)


def draw_cork(surf, x0, y, x1):
    px, py = int(x0 * TILE) + 4, int(y * TILE) + 10
    w = int((x1 - x0 + 1) * TILE) - 8
    pygame.draw.rect(surf, (110, 76, 40), (px - 3, py - 3, w + 6, 48), border_radius=3)
    pygame.draw.rect(surf, (196, 150, 98), (px, py, w, 42))
    cols = [(250, 250, 244), (255, 226, 130), (250, 170, 180), (170, 214, 250)]
    for k in range(max(1, w // 26)):
        c = cols[k % len(cols)]
        pygame.draw.rect(surf, c, (px + 6 + k * 26, py + 6 + (k % 2) * 6, 18, 22))
        pygame.draw.circle(surf, (210, 40, 40), (px + 15 + k * 26, py + 8 + (k % 2) * 6), 2)


def draw_court(surf, x0, y0, x1, y1):
    col = (250, 250, 250)
    r = pygame.Rect(int(x0 * TILE), int(y0 * TILE), int((x1 - x0) * TILE), int((y1 - y0) * TILE))
    pygame.draw.rect(surf, col, r, 3)
    pygame.draw.line(surf, col, (r.left, r.centery), (r.right, r.centery), 3)
    pygame.draw.circle(surf, col, (r.centerx, r.centery), int(TILE * 1.4), 3)
    kw, kd = int(TILE * 3), int(TILE * 3.5)
    pygame.draw.rect(surf, col, (r.centerx - kw // 2, r.top, kw, kd), 3)
    pygame.draw.rect(surf, col, (r.centerx - kw // 2, r.bottom - kd, kw, kd), 3)
    rad = int(TILE * 1.5)
    pygame.draw.arc(surf, col, pygame.Rect(r.centerx - rad, r.top + kd - rad, 2 * rad, 2 * rad), math.pi, 2 * math.pi, 3)
    pygame.draw.arc(surf, col, pygame.Rect(r.centerx - rad, r.bottom - kd - rad, 2 * rad, 2 * rad), 0, math.pi, 3)
    big = int(TILE * 3.2)
    pygame.draw.arc(surf, col, pygame.Rect(r.centerx - big, r.top - big + int(TILE * 0.8), 2 * big, 2 * big), math.pi * 1.2, math.pi * 1.8, 3)
    pygame.draw.arc(surf, col, pygame.Rect(r.centerx - big, r.bottom - big - int(TILE * 0.8), 2 * big, 2 * big), math.pi * 0.2, math.pi * 0.8, 3)


def draw_stage_rim(surf, x0, y, x1):
    px0, px1, py = int(x0 * TILE), int(x1 * TILE), int(y * TILE)
    pygame.draw.rect(surf, (54, 32, 24), (px0, py - 4, px1 - px0, 12))
    pygame.draw.line(surf, (214, 170, 60), (px0, py + 8), (px1, py + 8), 2)
    for x in range(px0 + 16, px1, 48):
        pygame.draw.circle(surf, (255, 236, 150), (x, py + 2), 3)


def draw_board(surf, x0, y, x1):
    px, py = int(x0 * TILE) + 4, int(y * TILE) + 12
    w = int((x1 - x0 + 1) * TILE) - 8
    pygame.draw.rect(surf, (150, 110, 60), (px - 3, py - 3, w + 6, 46), border_radius=3)
    pygame.draw.rect(surf, (30, 74, 56), (px, py, w, 40))
    for k in range(3):
        pygame.draw.line(surf, (214, 224, 214), (px + 10, py + 10 + k * 10), (px + 10 + 30 + k * 18, py + 10 + k * 10), 2)
    pygame.draw.rect(surf, (170, 130, 80), (px, py + 42, w, 4))


def draw_poster(surf, tx, ty, color):
    c = POSTER_COLORS.get(color, (200, 200, 200))
    x, y = tx * TILE + 14, ty * TILE + 10
    pygame.draw.rect(surf, (0, 0, 0), (x + 3, y + 3, 36, 44))
    pygame.draw.rect(surf, c, (x, y, 36, 44))
    pygame.draw.rect(surf, (240, 240, 240), (x, y, 36, 44), 2)
    for k in range(4):
        pygame.draw.line(surf, (245, 245, 245), (x + 6, y + 10 + k * 8), (x + 30, y + 10 + k * 8), 2)


_DOOR_CACHE = {}


def render_door(angle_deg, locked, vertical):
    key = (int(angle_deg // 5), bool(locked), bool(vertical))
    if key in _DOOR_CACHE:
        return _DOOR_CACHE[key]
    angle_deg = key[0] * 5
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    frame = (58, 40, 26)
    pygame.draw.rect(s, frame, (0, 20, 8, 24))
    pygame.draw.rect(s, frame, (TILE - 8, 20, 8, 24))
    pygame.draw.rect(s, (30, 20, 12), (0, 20, 8, 24), 1)
    pygame.draw.rect(s, (30, 20, 12), (TILE - 8, 20, 8, 24), 1)
    hx, hy = 8, 32
    L, T = TILE - 16, 13
    a = -math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    nx, ny = -dy, dx

    def P(t, k):
        return (hx + dx * L * t + nx * T * k / 2.0, hy + dy * L * t + ny * T * k / 2.0)

    wood = (160, 104, 52) if not locked else (86, 100, 124)
    if angle_deg > 5:
        sh = [P(0, -1), P(1, -1), P(1, 1), P(0, 1)]
        pygame.draw.polygon(s, (0, 0, 0, 60), ipts([(x + 3, y + 4) for x, y in sh]))
    pygame.draw.polygon(s, wood, ipts([P(0, -1), P(1, -1), P(1, 1), P(0, 1)]))
    pygame.draw.polygon(s, shade(wood, 0.82), ipts([P(0.1, -0.5), P(0.9, -0.5), P(0.9, 0.5), P(0.1, 0.5)]))
    pygame.draw.polygon(s, shade(wood, 0.45), ipts([P(0, -1), P(1, -1), P(1, 1), P(0, 1)]), 2)
    hxp, hyp = P(0.86, 0.0)
    pygame.draw.circle(s, (230, 195, 100), (int(hxp), int(hyp)), 3)
    if locked and angle_deg < 5:
        pygame.draw.rect(s, (190, 40, 40), (TILE // 2 - 7, 26, 14, 12), border_radius=3)
        pygame.draw.rect(s, (255, 120, 120), (TILE // 2 - 7, 26, 14, 12), 1, border_radius=3)
        pygame.draw.circle(s, (240, 240, 240), (TILE // 2, 32), 2)
    if vertical:
        s = pygame.transform.rotate(s, 90)
    _DOOR_CACHE[key] = s
    return s


class Assets:
    def __init__(self):
        self.fonts = {
            "tiny": pygame.font.SysFont(FONT_NAMES, 16),
            "small": pygame.font.SysFont(FONT_NAMES, 20),
            "norm": pygame.font.SysFont(FONT_NAMES, 26),
            "bold": pygame.font.SysFont(FONT_NAMES, 24, bold=True),
            "big": pygame.font.SysFont(FONT_NAMES, 44, bold=True),
            "head": pygame.font.SysFont(FONT_NAMES, 76, bold=True),
            "title": pygame.font.SysFont(FONT_NAMES, 104, bold=True),
            "icon": pygame.font.SysFont(FONT_NAMES, 38, bold=True),
        }
        self.floors, self.walls = [], []
        for ti, th in enumerate(THEMES):
            rng = random.Random(100 + ti)
            if th["kind"] == "parquet":
                self.floors.append([floor_parquet(th["a"], rng) for _ in range(4)])
            elif th["kind"] == "lino":
                self.floors.append([floor_lino(th["a"], th["b"], rng) for _ in range(4)])
            else:
                self.floors.append([floor_marble(th["a"], th["b"], rng, i // 2) for i in range(4)])
            self.walls.append([make_wall(th["wall"], rng) for _ in range(4)])
        rng = random.Random(5)
        self.desks = [make_desk(rng) for _ in range(4)]
        self.pillar = make_pillar()
        self.coats = [make_coats(rng, v) for v in range(4)]
        self.stairs = {"^": make_stairs(True, None), "v": make_stairs(False, None),
                       "^p": make_stairs_plain(True), "vp": make_stairs_plain(False)}
        self.exit_left = make_exit(True, None)
        self.exit_right = make_exit(False, None)
        self.exit_v_top = pygame.transform.rotate(self.exit_left, -90)
        self.exit_v_bottom = pygame.transform.rotate(self.exit_right, -90)
        self.zone_floors = {}
        for fi, (kname, (gen, ca, cb)) in enumerate(sorted(FLOOR_KINDS.items())):
            frng = random.Random(300 + fi)
            if gen == "parquet":
                self.zone_floors[kname] = [floor_parquet(ca, frng) for _ in range(4)]
            elif gen == "lino":
                self.zone_floors[kname] = [floor_lino(ca, cb, frng) for _ in range(4)]
            elif gen == "marble":
                self.zone_floors[kname] = [floor_marble(ca, cb, frng, i // 2) for i in range(4)]
            elif gen == "carpet":
                self.zone_floors[kname] = [floor_carpet(ca, frng) for _ in range(4)]
            else:
                self.zone_floors[kname] = [floor_tiles(ca, cb, frng) for _ in range(4)]
        self.chairs = [make_chair(v) for v in range(2)]
        self.shelves = [make_shelf(v) for v in range(3)]
        self.lockers = [make_lockers(v) for v in range(2)]
        self.sofa = make_sofa()
        self.plant = make_plant()
        self.hoop = make_hoop()
        self.hoop_flipped = pygame.transform.rotate(self.hoop, 180)
        self.bench = make_bench()
        self.sink = make_sink()
        self.stall = make_stall()
        self.curtains = [make_curtain(v) for v in range(2)]
        self.table_cache = {}
        self.stoves = [make_stove(v) for v in range(3)]
        self.crates = [make_crates(v) for v in range(2)]
        self.ballcart = make_ballcart()
        self.cot = make_cot()
        self.trophy = make_trophy()
        self.disco_lights = [make_disco_light(hsv(i / 24.0, 0.95, 1.0), 18) for i in range(24)]
        self.key_icon = make_key_icon()
        self.note_icon = make_note_icon()
        self.glow_green = make_glow((90, 255, 150), 90)
        self.chars = {}
        for style in ("player", "zavuch", "physruk", "guard", "director", "himichka") + DANCE_F + DANCE_M:
            self.chars[style] = [make_character(style, 0), make_character(style, 1)]
        self.shadow_top = pygame.Surface((TILE, 14), pygame.SRCALPHA)
        for i in range(14):
            pygame.draw.line(self.shadow_top, (0, 0, 0, int(95 * (1 - i / 14.0))), (0, i), (TILE, i))
        self.shadow_left = pygame.transform.rotate(self.shadow_top, 90)
        self.boss_sprite = make_boss_sprite()
        self.food = {k: make_food(k) for k in ("cutlet", "plate", "pasta", "compote")}
        self.cracker_icon = make_cracker_icon()
        self.cracker_small = pygame.transform.smoothscale(self.cracker_icon, (36, 36))
        self.rot_cache = {}
        self.vignette = self._vignette()
        self.red = pygame.Surface((SW, SH))
        self.red.fill((255, 20, 20))
        self.black = pygame.Surface((SW, SH))
        self.black.fill((0, 0, 0))

    def table(self, l, r, u, d):
        k = (l, r, u, d)
        t = self.table_cache.get(k)
        if t is None:
            t = make_table(l, r, u, d)
            self.table_cache[k] = t
        return t

    def rotated(self, key, img, deg):
        q = int(round(deg / 15.0)) % 24
        k = (key, q)
        r = self.rot_cache.get(k)
        if r is None:
            r = pygame.transform.rotate(img, q * 15)
            self.rot_cache[k] = r
        return r

    def _vignette(self):
        s = pygame.Surface((SW, SH), pygame.SRCALPHA)
        s.fill((4, 6, 20, 200))
        cx, cy = SW // 2, SH // 2
        maxr = int(math.hypot(cx, cy)) + 10
        for r in range(maxr, 0, -5):
            t = r / float(maxr)
            a = int(200 * max(0.0, (t - 0.22) / 0.78) ** 1.35)
            pygame.draw.circle(s, (4, 6, 20, a), (cx, cy), r)
        return s



# Игровые объекты
class Door:
    def __init__(self, tx, ty, vertical, locked):
        self.tx, self.ty = tx, ty
        self.rect = pygame.Rect(tx * TILE, ty * TILE, TILE, TILE)
        self.center = pygame.math.Vector2(self.rect.centerx, self.rect.centery)
        self.vertical = vertical
        self.locked = locked
        self.open_target = False
        self.openness = 0.0
        self.auto = False # открыта учителем: закроется сама
        self.timer = 0.0

    def solid(self):
        return not (self.open_target and self.openness > 0.45)

    def set_open(self, value, auto=False):
        self.open_target = value
        self.auto = auto and value
        self.timer = 3.5

    def update(self, dt):
        if self.open_target:
            self.openness = min(1.0, self.openness + dt * 4.0)
        else:
            self.openness = max(0.0, self.openness - dt * 4.0)

    def draw(self, surf, ox, oy):
        img = render_door(self.openness * 100.0, self.locked, self.vertical)
        surf.blit(img, (self.rect.x - ox, self.rect.y - oy))


class Item:
    def __init__(self, kind, tx, ty):
        self.kind = kind
        self.tx, self.ty = tx, ty
        self.rect = pygame.Rect(tx * TILE + 12, ty * TILE + 12, TILE - 24, TILE - 24)
        self.phase = (tx * 1.7 + ty * 0.9)


class Stair:
    def __init__(self, kind, tx, ty):
        self.kind = kind    # '^' или 'v'
        self.tx, self.ty = tx, ty
        self.rect = pygame.Rect(tx * TILE, ty * TILE, TILE, TILE)
        self.center = pygame.math.Vector2(self.rect.centerx, self.rect.centery)


class Progress:
    def __init__(self):
        self.collected = set()
        self.unlocked = set()
        self.keys = 0
        self.notes = 0
        self.crackers = 0

    def copy(self):
        p = Progress()
        p.collected = set(self.collected)
        p.unlocked = set(self.unlocked)
        p.keys = self.keys
        p.notes = self.notes
        p.crackers = self.crackers
        return p


class Level:
    def __init__(self, idx, progress, assets):
        data = FLOORS[idx]()
        self.idx = idx
        self.data = data
        self.assets = assets
        self.rows = data["rows"]
        self.theme = data["theme"]
        self.h = len(self.rows)
        self.w = len(self.rows[0])
        self.px_w, self.px_h = self.w * TILE, self.h * TILE
        self.doors = {}
        self.items = []
        self.stairs = []
        self.exits = []
        self.zones = []
        self.zone_kind = {}
        self.dancers = []
        self.spawn = None
        for ty, row in enumerate(self.rows):
            for tx, ch in enumerate(row):
                if ch in "DL":
                    locked = ch == "L" and (idx, tx, ty) not in progress.unlocked
                    self.doors[(tx, ty)] = Door(tx, ty, self._door_vertical(tx, ty), locked)
                elif ch in "knr":
                    if (idx, tx, ty) not in progress.collected:
                        self.items.append(Item({"k": "key", "n": "note", "r": "petard"}[ch], tx, ty))
                elif ch in "^v":
                    self.stairs.append(Stair(ch, tx, ty))
                elif ch == "X":
                    self.exits.append(pygame.Rect(tx * TILE, ty * TILE, TILE, TILE))
                elif ch == "R":
                    self.dancers.append((tx, ty))
                elif ch in ZONE_CHARS:
                    self.zones.append((tx, ty))
                    self.zone_kind[(tx, ty)] = ch
                elif ch == "P":
                    self.spawn = pygame.math.Vector2(tx * TILE + TILE // 2, ty * TILE + TILE // 2)
        if self.spawn is None and self.stairs:
            self.spawn = pygame.math.Vector2(self.stairs[0].center)
        self.zone_rects = [pygame.Rect(tx * TILE, ty * TILE, TILE, TILE) for tx, ty in self.zones]
        self.teachers = [Teacher(self, t["kind"], t["patrol"], t.get("angle")) for t in data["teachers"]]
        self.bang_spots = [pygame.math.Vector2(tx * TILE + TILE / 2.0, ty * TILE + TILE / 2.0)
                           for tx, ty in data.get("bang", [])]
        self.flashes = []
        self.disco = None
        if data.get("disco"):
            self.disco = self._make_disco(data["disco"])
        self.boss = None
        if data.get("boss"):
            self.boss = Boss(self, pygame.math.Vector2(data["boss"][0] * TILE + TILE // 2,
                                                       data["boss"][1] * TILE + TILE // 2))
        self.static = self._build_static()

    #карта
    def ch(self, tx, ty):
        if 0 <= ty < self.h and 0 <= tx < self.w:
            return self.rows[ty][tx]
        return "#"

    def _door_vertical(self, tx, ty):
        if self.ch(tx - 1, ty) == "#" and self.ch(tx + 1, ty) == "#":
            return False
        if self.ch(tx, ty - 1) == "#" and self.ch(tx, ty + 1) == "#":
            return True
        return False

    def solid_tile(self, tx, ty):
        c = self.ch(tx, ty)
        if c in SOLID_CHARS:
            return True
        d = self.doors.get((tx, ty))
        return d is not None and d.solid()

    def blocks_vision(self, tx, ty):
        c = self.ch(tx, ty)
        if c in VISION_CHARS:
            return True
        d = self.doors.get((tx, ty))
        return d is not None and d.solid()

    def passable_ai(self, tx, ty):
        c = self.ch(tx, ty)
        if c in SOLID_CHARS:
            return False
        d = self.doors.get((tx, ty))
        if d is not None and d.locked:
            return False
        return True

    def passable_px(self, x, y):
        return self.passable_ai(tile_of(x), tile_of(y))

    def solid_rects_near(self, rect):
        out = []
        for ty in range(tile_of(rect.top), tile_of(rect.bottom - 1) + 1):
            for tx in range(tile_of(rect.left), tile_of(rect.right - 1) + 1):
                if self.solid_tile(tx, ty):
                    out.append(pygame.Rect(tx * TILE, ty * TILE, TILE, TILE))
        return out

    def line_of_sight(self, a, b):
        dx, dy = b.x - a.x, b.y - a.y
        dist = math.hypot(dx, dy)
        n = int(dist // 8)
        for i in range(1, n + 1):
            k = i / float(n)
            if self.blocks_vision(tile_of(a.x + dx * k), tile_of(a.y + dy * k)):
                return False
        return True

    def line_walkable(self, a, b):
        dx, dy = b.x - a.x, b.y - a.y
        dist = math.hypot(dx, dy)
        n = max(1, int(dist // 10))
        for i in range(n + 1):
            k = i / float(n)
            x, y = a.x + dx * k, a.y + dy * k
            for ox, oy in ((-11, -11), (11, -11), (-11, 11), (11, 11)):
                if not self.passable_px(x + ox, y + oy):
                    return False
        return True

    def find_path(self, start, goal):
        s = (tile_of(start.x), tile_of(start.y))
        g = (tile_of(goal.x), tile_of(goal.y))
        goal_v = pygame.math.Vector2(goal.x, goal.y)
        if s == g:
            return [goal_v]
        if not self.passable_ai(g[0], g[1]):
            return []
        prev = {s: None}
        dq = deque([s])
        found = False
        while dq:
            cur = dq.popleft()
            if cur == g:
                found = True
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (cur[0] + dx, cur[1] + dy)
                if n in prev or not self.passable_ai(n[0], n[1]):
                    continue
                prev[n] = cur
                dq.append(n)
        if not found:
            return []
        cells = []
        c = g
        while c != s:
            cells.append(c)
            c = prev[c]
        cells.reverse()
        pts = [pygame.math.Vector2(cx * TILE + TILE / 2.0, cy * TILE + TILE / 2.0) for cx, cy in cells]
        pts[-1] = goal_v
        # спрямление пути (жадно вперёд)
        res = []
        cur = pygame.math.Vector2(start.x, start.y)
        i = 0
        while i < len(pts):
            j = i
            while j + 1 < len(pts) and self.line_walkable(cur, pts[j + 1]):
                j += 1
            res.append(pts[j])
            cur = pts[j]
            i = j + 1
        return res

    #отрисовка статики
    def _build_static(self):
        A = self.assets
        surf = pygame.Surface((self.px_w, self.px_h))
        surf.fill(BG_COLOR)
        floors, walls = A.floors[self.theme], A.walls[self.theme]
        kind_at = {}
        for zx0, zy0, zx1, zy1, kname in self.data.get("zones", []):
            for zy in range(zy0, zy1 + 1):
                for zx in range(zx0, zx1 + 1):
                    kind_at[(zx, zy)] = kname
        for ty in range(self.h):
            for tx in range(self.w):
                x, y = tx * TILE, ty * TILE
                if self.rows[ty][tx] == "#":
                    surf.blit(walls[(tx * 7 + ty * 3) % 4], (x, y))
                else:
                    fl = A.zone_floors[kind_at[(tx, ty)]] if (tx, ty) in kind_at else floors
                    surf.blit(fl[((tx + ty) & 1) * 2 + ((tx * 3 + ty * 5) & 1)], (x, y))
        for op in self.data.get("decor", []):
            if op[0] == "court":
                draw_court(surf, op[1], op[2], op[3], op[4])
            elif op[0] == "stage_rim":
                draw_stage_rim(surf, op[1], op[2], op[3])
            elif op[0] == "rug":
                draw_rug(surf, op[1], op[2], op[3], op[4], op[5])
        for ty in range(self.h):
            for tx in range(self.w):
                if self.rows[ty][tx] == "#":
                    continue
                x, y = tx * TILE, ty * TILE
                if self.ch(tx, ty - 1) == "#":
                    surf.blit(A.shadow_top, (x, y))
                if self.ch(tx - 1, ty) == "#":
                    surf.blit(A.shadow_left, (x, y))
        for op in self.data.get("decor", []):
            if op[0] == "board":
                draw_board(surf, op[1], op[2], op[3])
            elif op[0] == "poster":
                draw_poster(surf, op[1], op[2], op[3])
            elif op[0] == "cork":
                draw_cork(surf, op[1], op[2], op[3])
        for ty in range(self.h):
            for tx in range(self.w):
                c = self.rows[ty][tx]
                x, y = tx * TILE, ty * TILE
                if c == "B":
                    surf.blit(A.desks[(tx * 5 + ty) % 4], (x, y))
                elif c == "C":
                    surf.blit(A.pillar, (x, y))
                elif c == "H":
                    surf.blit(A.chairs[(tx + ty) % 2], (x, y))
                elif c == "T":
                    surf.blit(A.table(self.ch(tx - 1, ty) == "T", self.ch(tx + 1, ty) == "T",
                                      self.ch(tx, ty - 1) == "T", self.ch(tx, ty + 1) == "T"), (x, y))
                elif c == "M":
                    surf.blit(A.shelves[(tx * 3 + ty) % 3], (x, y))
                elif c == "O":
                    surf.blit(A.sofa, (x, y))
                elif c == "F":
                    surf.blit(A.plant, (x, y))
                elif c == "Y":
                    surf.blit(A.hoop_flipped if self.ch(tx, ty + 1) == "#" else A.hoop, (x, y))
                elif c == "G":
                    surf.blit(A.bench, (x, y))
                elif c == "E":
                    surf.blit(A.lockers[(tx + ty) % 2], (x, y))
                elif c == "Z":
                    surf.blit(A.sink, (x, y))
                elif c == "K":
                    surf.blit(A.stoves[tx % 3], (x, y))
                elif c == "U":
                    surf.blit(A.crates[(tx + ty) % 2], (x, y))
                elif c == "A":
                    surf.blit(A.ballcart, (x, y))
                elif c == "N":
                    surf.blit(A.cot, (x, y))
                elif c == "J":
                    surf.blit(A.trophy, (x, y))
                elif c in "^v":
                    plain = self.ch(tx - 1, ty) == c or self.ch(tx, ty - 1) == c
                    surf.blit(A.stairs[c + "p" if plain else c], (x, y))
                elif c == "X":
                    if self.ch(tx, ty + 1) == "X" or self.ch(tx, ty - 1) == "X":
                        top = self.ch(tx, ty + 1) == "X"
                        surf.blit(A.exit_v_top if top else A.exit_v_bottom, (x, y))
                        if top:
                            sign = pygame.Surface((70, 22), pygame.SRCALPHA)
                            pygame.draw.rect(sign, (20, 120, 60), (0, 0, 70, 22), border_radius=5)
                            pygame.draw.rect(sign, (150, 255, 190), (0, 0, 70, 22), 2, border_radius=5)
                            txt = A.fonts["tiny"].render("ВЫХОД", True, (230, 255, 235))
                            sign.blit(txt, txt.get_rect(center=(35, 11)))
                            sx = x - 76 if self.ch(tx - 1, ty) != "#" else x + TILE + 6
                            surf.blit(sign, (sx, y + TILE - 11))
                    else:
                        left = self.ch(tx + 1, ty) == "X"
                        surf.blit(A.exit_left if left else A.exit_right, (x, y))
                        if left:
                            sign = pygame.Surface((70, 22), pygame.SRCALPHA)
                            pygame.draw.rect(sign, (20, 120, 60), (0, 0, 70, 22), border_radius=5)
                            pygame.draw.rect(sign, (150, 255, 190), (0, 0, 70, 22), 2, border_radius=5)
                            txt = A.fonts["tiny"].render("ВЫХОД", True, (230, 255, 235))
                            sign.blit(txt, txt.get_rect(center=(35, 11)))
                            surf.blit(sign, (x + TILE - 35, y - 26))
        for tx, ty, text in self.data["labels"]:
            img = A.fonts["small"].render(text, True, (255, 255, 255))
            img.set_alpha(110)
            surf.blit(img, (tx * TILE + 8, ty * TILE + 6))
        return surf

    def draw_under(self, surf, ox, oy, t):
        for it in self.items:
            icon = {"key": self.assets.key_icon, "petard": self.assets.cracker_icon}.get(it.kind, self.assets.note_icon)
            bob = math.sin(t * 3.0 + it.phase) * 3
            surf.blit(icon, (it.tx * TILE - ox, int(it.ty * TILE - oy + bob)))
        for d in self.doors.values():
            d.draw(surf, ox, oy)
        for pos, age in self.flashes:
            k = age / 0.7
            r = int(24 + 120 * k)
            fl = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(fl, (255, 200, 90, int(170 * (1 - k))), (r, r), r)
            pygame.draw.circle(fl, (255, 250, 220, int(220 * (1 - k))), (r, r), max(2, r // 2))
            surf.blit(fl, (int(pos.x - ox - r), int(pos.y - oy - r)))

    # дискотека в актовом зале
    def _make_disco(self, cfg):
        x0, y0, x1, y1 = cfg["rect"]
        rect = pygame.Rect(x0 * TILE, y0 * TILE, (x1 - x0 + 1) * TILE, (y1 - y0 + 1) * TILE)
        bw, bh = rect.w // DISCO_SCALE, rect.h // DISCO_SCALE
        return dict(rect=rect, tiles=(x0, y0, x1, y1), buf=pygame.Surface((bw, bh)), ray=pygame.Surface((bw, bh)),
                    ball=(int(cfg["ball"][0] * TILE), int(cfg["ball"][1] * TILE)))

    def disco_visible(self, ox, oy):
        d = self.disco
        if d is None:
            return False
        r = d["rect"]
        return r.right - ox > 0 and r.left - ox < SW and r.bottom - oy > 0 and r.top - oy < SH

    def draw_disco(self, surf, ox, oy, t):
        if not self.disco_visible(ox, oy):
            return
        d, A = self.disco, self.assets
        rect, buf, ray = d["rect"], d["buf"], d["ray"]
        k = DISCO_SCALE
        bw, bh = buf.get_size()
        buf.fill((0, 0, 0))
        x0, y0, x1, y1 = d["tiles"]
        q = TILE // k
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                pulse = 0.5 + 0.5 * math.sin(t * 1.6 + tx * 0.9 + ty * 1.3)
                col = hsv(tx * 0.06 + ty * 0.1 + t * 0.1, 0.9, 0.12 + 0.2 * pulse)
                buf.fill(col, ((tx - x0) * q, (ty - y0) * q, q, q))
        for i in range(5):
            cx = bw * (0.5 + 0.44 * math.sin(t * 0.45 + i * 1.7))
            cy = bh * (0.5 + 0.42 * math.sin(t * 0.37 + i * 2.3 + 1.0))
            lt = A.disco_lights[int(((t * 0.06 + i * 0.2) % 1.0) * 24) % 24]
            buf.blit(lt, (int(cx - 18), int(cy - 18)), special_flags=pygame.BLEND_RGB_ADD)
        ray.fill((0, 0, 0))
        bx, by = (d["ball"][0] - rect.left) // k, (d["ball"][1] - rect.top) // k
        for n in range(8):
            a = t * 0.3 + n * math.pi / 4.0
            w = 0.09
            pts = [(bx, by), (bx + math.cos(a - w) * 76, by + math.sin(a - w) * 76),
                   (bx + math.cos(a + w) * 76, by + math.sin(a + w) * 76)]
            pygame.draw.polygon(ray, hsv(t * 0.08 + n / 8.0, 0.85, 0.55), ipts(pts))
        buf.blit(ray, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        try:
            big = pygame.transform.smoothscale(buf, rect.size)
        except Exception:
            big = pygame.transform.scale(buf, rect.size)
        surf.blit(big, (rect.left - ox, rect.top - oy), special_flags=pygame.BLEND_RGB_ADD)

    def draw_dancers(self, surf, assets, ox, oy, t):
        for tx, ty in self.dancers:
            cx, cy = tx * TILE + TILE / 2.0 - ox, ty * TILE + TILE / 2.0 - oy
            if cx < -80 or cx > SW + 80 or cy < -80 or cy > SH + 80:
                continue
            i = (tx * 7 + ty * 3) % 4
            theta = i * 0.9 + t * (0.45 if (tx + ty) % 2 == 0 else -0.45)
            cx += math.sin(t * 1.1 + tx) * 3
            cy += math.cos(t * 0.9 + ty) * 2
            step = int(t * 1.2 + tx) % 2
            for sign, style in ((1, DANCE_F[i]), (-1, DANCE_M[(i + tx) % 4])):
                ang = theta + (math.pi if sign == 1 else 0.0)
                img = assets.rotated((style, step), assets.chars[style][step], -math.degrees(ang))
                px = cx + sign * 12 * math.cos(theta)
                py = cy + sign * 12 * math.sin(theta)
                surf.blit(img, img.get_rect(center=(int(px), int(py))))
            ph = (t * 0.35 + i * 0.25 + tx * 0.13) % 1.0
            if ph < 0.7:
                draw_heart(surf, int(cx + math.sin(ph * 9) * 6), int(cy - 24 - ph * 46), 11, (255, 110, 160))

    def draw_disco_top(self, surf, ox, oy, t):
        if not self.disco_visible(ox, oy):
            return
        bx, by = self.disco["ball"][0] - ox, self.disco["ball"][1] - oy
        pygame.draw.line(surf, (170, 170, 190), (bx, by - 300), (bx, by - 22), 2)
        pygame.draw.circle(surf, (110, 112, 132), (bx, by), 24)
        for u in range(-3, 4):
            for v in range(-3, 4):
                if u * u + v * v > 11:
                    continue
                ph = math.sin(t * 2.2 + u * 1.3 + v * 0.8)
                col = hsv(t * 0.15 + (u + v) * 0.08, 0.5, 0.75 + 0.25 * ph) if ph > 0.2 else (200, 204, 222)
                pygame.draw.rect(surf, col, (bx + u * 6 - 3, by + v * 6 - 3, 5, 5))
        pygame.draw.circle(surf, (60, 62, 80), (bx, by), 24, 2)
        for n in range(6):
            a = t * 0.9 + n * 1.047
            sx = bx + int(math.cos(a) * (34 + 8 * math.sin(t * 3 + n)))
            sy = by + int(math.sin(a) * (30 + 8 * math.sin(t * 2.4 + n)))
            pygame.draw.line(surf, (255, 255, 255), (sx - 4, sy), (sx + 4, sy), 1)
            pygame.draw.line(surf, (255, 255, 255), (sx, sy - 4), (sx, sy + 4), 1)

    def bang(self, game, pos):
        """Петарда взорвана: директор идёт проверять, другие учителя рядом тоже слышат."""
        self.flashes.append([pygame.math.Vector2(pos), 0.0])
        lured = False
        for t in self.teachers:
            if t.kind == "director":
                lured = t.investigate(self, pos, 9.0) or lured
            elif (t.pos - pos).length() < 420:
                t.investigate(self, pos, 5.0)
        return lured

    def draw_zones(self, surf, ox, oy):
        A = self.assets
        for tx, ty in self.zones:
            kind = self.zone_kind.get((tx, ty), "S")
            if kind == "Q":
                img = A.curtains[(tx + ty) % 2]
            elif kind == "W":
                img = A.stall
            else:
                img = A.coats[(tx * 3 + ty) % 4]
            surf.blit(img, (tx * TILE - ox, ty * TILE - oy))

    #логика
    def update(self, dt, player, game):
        for d in self.doors.values():
            d.update(dt)
            if d.open_target and d.auto:
                near = (d.center - player.pos).length() < 85
                if not near:
                    for tch in self.teachers:
                        if (d.center - tch.pos).length() < 85:
                            near = True
                            break
                if near:
                    d.timer = 3.5
                else:
                    d.timer -= dt
                    if d.timer <= 0:
                        d.set_open(False)
        for tch in self.teachers:
            tch.update(dt, player, self, game)
        for f in self.flashes:
            f[1] += dt
        self.flashes = [f for f in self.flashes if f[1] < 0.7]
        if self.boss is not None:
            self.boss.update(dt, player, self, game)

    def door_occupied(self, door, player):
        if door.rect.colliderect(player.hitbox):
            return True
        for tch in self.teachers:
            if door.rect.colliderect(tch.hitbox):
                return True
        return False


class Player:
    def __init__(self, x, y):
        self.pos = pygame.math.Vector2(x, y)
        self.hitbox = pygame.Rect(0, 0, 22, 22)
        self.hitbox.center = (int(x), int(y))
        self.angle = 0.0
        self.want_angle = 0.0
        self.speed = 235
        self.sneaking = False
        self.moving = False
        self.hidden = False
        self.noise = 0
        self.anim = 0.0
        self.hp = 5
        self.inv = 0.0
        self.cracks = 0
        self.throw_cd = 0.0

    def update(self, dt, level, keys):
        if self.inv > 0:
            self.inv -= dt
        if self.throw_cd > 0:
            self.throw_cd -= dt
        mv = pygame.math.Vector2(0, 0)
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            mv.y -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            mv.y += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            mv.x -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            mv.x += 1
        self.sneaking = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        speed = self.speed * (0.45 if self.sneaking else 1.0)
        self.moving = mv.length_squared() > 0
        if self.moving:
            mv = mv.normalize()
            self.want_angle = math.atan2(mv.y, mv.x)
            self.anim += dt * speed / 22.0
        self.noise = 175 if (self.moving and not self.sneaking) else 0

        self.pos.x += mv.x * speed * dt
        self.hitbox.centerx = int(round(self.pos.x))
        for r in level.solid_rects_near(self.hitbox):
            if self.hitbox.colliderect(r):
                if mv.x > 0:
                    self.hitbox.right = r.left
                elif mv.x < 0:
                    self.hitbox.left = r.right
                self.pos.x = self.hitbox.centerx
        self.pos.y += mv.y * speed * dt
        self.hitbox.centery = int(round(self.pos.y))
        for r in level.solid_rects_near(self.hitbox):
            if self.hitbox.colliderect(r):
                if mv.y > 0:
                    self.hitbox.bottom = r.top
                elif mv.y < 0:
                    self.hitbox.top = r.bottom
                self.pos.y = self.hitbox.centery

        self.hidden = False
        for z in level.zone_rects:
            if z.collidepoint(self.hitbox.centerx, self.hitbox.centery):
                self.hidden = True
                break
        self.angle += clamp(angle_diff(self.want_angle, self.angle), -14 * dt, 14 * dt)

    def draw(self, surf, assets, ox, oy):
        frames = assets.chars["player"]
        img = frames[int(self.anim) % 2 if self.moving else 0]
        img = pygame.transform.rotate(img, -math.degrees(self.angle))
        if self.hidden:
            img.set_alpha(150)
        elif self.inv > 0 and int(self.inv * 14) % 2 == 0:
            img.set_alpha(90)
        surf.blit(img, img.get_rect(center=(self.hitbox.centerx - ox, self.hitbox.centery - oy)))


class Teacher:
    def __init__(self, level, kind, patrol_tiles, post_angle=None):
        cfg = TEACHER_TYPES[kind]
        self.kind = kind
        self.cfg = cfg
        self.patrol = [pygame.math.Vector2(tx * TILE + TILE / 2.0, ty * TILE + TILE / 2.0)
                       for tx, ty in patrol_tiles]
        self.pos = pygame.math.Vector2(self.patrol[0])
        self.hitbox = pygame.Rect(0, 0, 24, 24)
        self.hitbox.center = (int(self.pos.x), int(self.pos.y))
        self.idx = 1 % len(self.patrol)
        self.post_angle = post_angle
        self.angle = post_angle if post_angle is not None else 0.0
        self.want_angle = self.angle
        self.state = "PATROL"# PATROL/CHASE/SEARCH/STUNNED
        self.alert = 0.0
        self.sees = False
        self.path = []
        self.repath_t = 0.0
        self.wait_t = 0.0
        self.lose_t = 0.0
        self.search_t = 0.0
        self.stun_t = 0.0
        self.hear_cd = 0.0
        self.last_seen = pygame.math.Vector2(self.pos)
        self.anim = 0.0
        self.moving = False

    #сервис
    def can_trip(self):
        return self.state in ("PATROL", "SEARCH") and self.alert < 0.25

    def stun(self, duration=6.0):
        self.state = "STUNNED"
        self.stun_t = duration
        self.alert = 0.0
        self.sees = False
        self.path = []

    def set_path(self, level, goal):
        self.path = level.find_path(self.pos, goal)

    def investigate(self, level, pos, secs):
        """Услышал шум: идёт к месту, осматривается secs секунд, потом возвращается на пост."""
        if self.state in ("STUNNED", "CHASE"):
            return False
        self.state = "SEARCH"
        self.search_t = secs
        self.alert = 0.0
        self.hear_cd = 6.0
        self.wait_t = 0.0
        self.set_path(level, pygame.math.Vector2(pos))
        return True

    def face(self, vec):
        if vec.length_squared() > 0.01:
            self.want_angle = math.atan2(vec.y, vec.x)

    def check_vision(self, player, level):
        if self.state == "STUNNED" or player.hidden:
            return False
        v = player.pos - self.pos
        d = v.length()
        if d > self.cfg["radius"]:
            return False
        if d < 1:
            return True
        ang = math.atan2(v.y, v.x)
        if abs(angle_diff(ang, self.angle)) > math.radians(self.cfg["fov"]) / 2.0:
            return False
        return level.line_of_sight(self.pos, player.pos)

    def follow(self, dt, speed):
        if not self.path:
            self.moving = False
            return
        target = self.path[0]
        v = target - self.pos
        dist = v.length()
        step = speed * dt
        if dist <= step:
            self.pos = pygame.math.Vector2(target)
            self.path.pop(0)
        else:
            self.pos += v / dist * step
        self.hitbox.center = (int(round(self.pos.x)), int(round(self.pos.y)))
        self.moving = True
        self.anim += dt * speed / 22.0
        if dist > 0.5:
            self.face(v)

    def open_doors(self, level):
        for d in level.doors.values():
            if not d.locked and not d.open_target and (d.center - self.pos).length() < 70:
                d.set_open(True, auto=True)

    #обновление
    def update(self, dt, player, level, game):
        cfg = self.cfg
        self.moving = False
        if self.hear_cd > 0:
            self.hear_cd -= dt
        if self.state == "STUNNED":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self.state = "PATROL"
                self.alert = 0.0
                self.path = []
            return

        mult = 1.2 if game.alarm else 1.0
        sees = self.check_vision(player, level)
        self.sees = sees
        self.open_doors(level)

        if sees:
            self.last_seen = pygame.math.Vector2(player.pos)
            self.lose_t = 0.0
            if self.state != "CHASE":
                d = (player.pos - self.pos).length()
                rate = (1.0 / cfg["reaction"]) * (1.8 - 1.2 * d / cfg["radius"])
                if player.sneaking:
                    rate *= 0.75
                prev = self.alert
                self.alert = min(1.0, self.alert + rate * dt)
                if prev < 0.08 <= self.alert:
                    game.sfx.play("ping")
                if self.alert >= 1.0:
                    self.state = "CHASE"
                    self.path = []
                    self.repath_t = 0.0
                    game.sfx.play("alert")
        else:
            if self.state == "CHASE":
                self.lose_t += dt
                if self.lose_t > 2.0:
                    self.state = "SEARCH"
                    self.search_t = 4.0
                    self.alert = 0.0
                    self.set_path(level, self.last_seen)
            else:
                self.alert = max(0.0, self.alert - 0.4 * dt)

        # слух: бег шумит
        if (self.state == "PATROL" and self.alert < 0.05 and self.hear_cd <= 0
                and player.noise > 0):
            d = (player.pos - self.pos).length()
            rad = player.noise if level.line_of_sight(self.pos, player.pos) else player.noise * 0.55
            if d < rad:
                self.state = "SEARCH"
                self.search_t = 3.5
                self.hear_cd = 6.0
                self.set_path(level, player.pos)
                game.sfx.play("ping")

        turn = 10.0 if self.state == "CHASE" else 6.0
        if self.state == "CHASE":
            goal = player.pos if sees else self.last_seen
            self.repath_t -= dt
            if self.repath_t <= 0 or not self.path:
                self.set_path(level, goal)
                self.repath_t = 0.3
            self.follow(dt, cfg["chase"] * mult)
        elif self.alert > 0.08:
            self.face(self.last_seen - self.pos)# замер и присматривается
        elif self.state == "SEARCH":
            if self.path:
                self.follow(dt, cfg["speed"] * 1.15 * mult)
            else:
                self.search_t -= dt
                self.want_angle = self.angle + math.sin(self.anim * 1.0 + self.search_t * 2.4) * 1.2
                self.anim += dt
                if self.search_t <= 0:
                    self.state = "PATROL"
                    self.path = []
        else:
            if self.wait_t > 0:
                self.wait_t -= dt
            else:
                if not self.path:
                    tgt = self.patrol[self.idx]
                    if (tgt - self.pos).length() < 8:
                        self.idx = (self.idx + 1) % len(self.patrol)
                        self.wait_t = cfg["wait"]
                    else:
                        self.set_path(level, tgt)
                        if not self.path:
                            self.idx = (self.idx + 1) % len(self.patrol)
                self.follow(dt, cfg["speed"] * mult)
            if (self.post_angle is not None and len(self.patrol) == 1 and not self.path
                    and (self.patrol[0] - self.pos).length() < 8):
                self.want_angle = self.post_angle      # стоит на посту и смотрит на дверь
        self.angle += clamp(angle_diff(self.want_angle, self.angle), -turn * dt, turn * dt)

    #отрисовка
    def cone_points(self, level, ox, oy):
        fov = math.radians(self.cfg["fov"])
        radius = self.cfg["radius"]
        rays = 34
        pts = [(self.pos.x - ox, self.pos.y - oy)]
        inner = [(self.pos.x - ox, self.pos.y - oy)]
        for i in range(rays + 1):
            a = self.angle - fov / 2.0 + fov * i / rays
            cx, cy = math.cos(a), math.sin(a)
            dist = radius
            t = 6.0
            while t <= radius:
                if level.blocks_vision(tile_of(self.pos.x + cx * t), tile_of(self.pos.y + cy * t)):
                    dist = t - 4
                    break
                t += 6.0
            pts.append((self.pos.x + cx * dist - ox, self.pos.y + cy * dist - oy))
            inner.append((self.pos.x + cx * dist * 0.55 - ox, self.pos.y + cy * dist * 0.55 - oy))
        return pts, inner

    def draw_cone(self, overlay, level, ox, oy):
        if self.state == "STUNNED":
            return
        pts, inner = self.cone_points(level, ox, oy)
        if self.state == "CHASE":
            base, a = (255, 40, 40), 70
        else:
            base = mix((255, 245, 120), (255, 120, 40), clamp(self.alert * 1.2, 0, 1))
            a = 52 + int(self.alert * 30)
        pygame.draw.polygon(overlay, (base[0], base[1], base[2], a), ipts(pts))
        pygame.draw.polygon(overlay, (base[0], base[1], base[2], int(a * 1.5)), ipts(inner))

    def draw(self, surf, assets, ox, oy, t):
        frames = assets.chars[self.cfg_style()]
        img = frames[int(self.anim) % 2 if self.moving else 0]
        img = pygame.transform.rotate(img, -math.degrees(self.angle))
        if self.state == "STUNNED":
            img.set_alpha(150)
        cx, cy = self.hitbox.centerx - ox, self.hitbox.centery - oy
        surf.blit(img, img.get_rect(center=(cx, cy)))
        if self.state == "STUNNED":
            for i in range(3):
                a = t * 4 + i * 2.09
                pygame.draw.circle(surf, (255, 230, 90), (int(cx + math.cos(a) * 15), int(cy - 20 + math.sin(a) * 5)), 3)

    def cfg_style(self):
        return self.kind

    def draw_icon(self, surf, assets, ox, oy, t):
        cx, cy = self.hitbox.centerx - ox, self.hitbox.centery - oy
        if self.state == "CHASE":
            txt, col = "!", (255, 70, 70)
        elif self.alert > 0.08 or (self.state == "SEARCH" and self.search_t > 0):
            txt, col = "?", (255, 210, 70)
        else:
            return
        bob = math.sin(t * 10) * 2
        blit_text(surf, assets.fonts["icon"], txt, col, (cx, cy - 36 + bob), "center")



# Финальный босс: повариха Света
FOOD_KINDS = {
    "cutlet": dict(speed=380, r=11, color=(170, 104, 46)),
    "plate": dict(speed=300, r=15, color=(242, 218, 150)),
    "pasta": dict(speed=430, r=10, color=(240, 210, 110)),
    "compote": dict(speed=280, r=13, color=(180, 40, 84)),
}
BOSS_NAME = "ТЁТЯ СВЕТА · ПОВАРИХА"
CRACKER_SPEED = 560
CRACKER_RANGE = 760
CRACKER_DAMAGE = 30


class Food:
    def __init__(self, kind, pos, ang):
        cfg = FOOD_KINDS[kind]
        self.kind = kind
        self.r = cfg["r"]
        self.pos = pygame.math.Vector2(pos)
        self.vel = pygame.math.Vector2(math.cos(ang), math.sin(ang)) * cfg["speed"]
        self.spin = random.uniform(0, 6.28)
        self.spin_v = random.uniform(-9, 9)
        self.age = 0.0


class Cracker:
    def __init__(self, pos, target):
        self.pos = pygame.math.Vector2(pos)
        d = pygame.math.Vector2(target.x - pos.x, target.y - pos.y)
        dist = d.length()
        if dist < 1:
            self.dir = pygame.math.Vector2(1, 0)
            dist = 0.0
        else:
            self.dir = d / dist
        self.left = min(dist, CRACKER_RANGE)
        self.trail = 0.0


class Boss:
    def __init__(self, level, pos):
        self.pos = pygame.math.Vector2(pos)
        self.vel = pygame.math.Vector2(0, 0)
        self.hitbox = pygame.Rect(0, 0, 60, 60)
        self.hitbox.center = (int(pos.x), int(pos.y))
        self.radius = 34
        self.max_hp = 450
        self.hp = self.max_hp
        self.phase = 1
        self.dead = False
        self.cleared = False
        self.dead_t = 0.0
        self.angle = math.pi / 2
        self.cfg = dict(name="Повариха тётя Света",
                        quote="— Садись, отощал совсем! Сейчас я тебя накормлю…")
        self.attack_t = 2.2
        self.wind = 0.0
        self.pattern = "aimed"
        self.rage_t = 0.0
        self.flash = 0.0
        self.strafe = 1
        self.strafe_t = 2.5
        self.age = 0.0
        self.anim = 0.0
        self.spawn_t = 2.0
        self.pickups = [pygame.math.Vector2(2 * TILE + 32, 8 * TILE + 32),
                        pygame.math.Vector2(16 * TILE + 32, 8 * TILE + 32),
                        pygame.math.Vector2(9 * TILE + 32, 5 * TILE + 32)]
        self.foods = []
        self.crackers = []
        self.particles = []
        self.effects = []
        self.game = None

    # вспомогательное
    def burst(self, pos, color, n, speed=160, life=0.5, size=4):
        for _ in range(n):
            a = random.uniform(0, 6.283)
            v = random.uniform(speed * 0.3, speed)
            self.particles.append([pos.x, pos.y, math.cos(a) * v, math.sin(a) * v,
                                   0.0, random.uniform(life * 0.6, life), color, size])

    def update_fx(self, dt):
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= 0.94
            p[3] *= 0.94
            p[4] += dt
        self.particles = [p for p in self.particles if p[4] < p[5]]
        for e in self.effects:
            e[1] += dt
        self.effects = [e for e in self.effects if e[1] < 0.5]

    def throw(self, origin, target):
        self.crackers.append(Cracker(origin, target))

    def explode(self, pos):
        g = self.game
        self.effects.append([pygame.math.Vector2(pos), 0.0])
        self.burst(pos, (255, 190, 70), 22, 260, 0.6, 4)
        self.burst(pos, (255, 90, 40), 10, 160, 0.5, 5)
        if g is not None:
            g.sfx.play("boom")
            g.shake = max(g.shake, 0.22)
        keep = []
        for f in self.foods:
            if (f.pos - pos).length() > 95:
                keep.append(f)
            else:
                self.burst(f.pos, FOOD_KINDS[f.kind]["color"], 5, 120, 0.4, 3)
        self.foods = keep
        if self.dead:
            return
        d = (self.pos - pos).length()
        dmg = 0
        if d <= self.radius + 26:
            dmg = CRACKER_DAMAGE
        elif d <= self.radius + 80:
            dmg = CRACKER_DAMAGE // 2
        if dmg:
            self.hp = max(0, self.hp - dmg)
            self.flash = 0.18
            self.burst(self.pos, (255, 255, 255), 8, 140, 0.35, 4)
            if self.hp <= 0:
                self.die()

    def die(self):
        self.dead = True
        self.dead_t = 0.0
        self.wind = 0.0
        self.foods = []
        self.crackers = []
        self.pickups = []
        for _ in range(4):
            self.burst(self.pos, random.choice([(255, 200, 80), (255, 120, 120), (255, 255, 255)]), 20, 300, 0.9, 5)
        self.effects.append([pygame.math.Vector2(self.pos), 0.0])
        if self.game is not None:
            self.game.sfx.play("win")
            self.game.shake = 0.7
            self.game.toast("Повариха повержена!", GOLD)

    def pick_pattern(self):
        if self.phase == 1:
            return random.choice(["aimed", "aimed", "aimed", "fan3"])
        if self.phase == 2:
            return random.choice(["aimed", "fan3", "fan3", "ring"])
        return random.choice(["fan5", "ring", "ring", "aimed2"])

    def fire(self, player):
        v = player.pos - self.pos
        base = math.atan2(v.y, v.x) if v.length_squared() > 1 else self.angle
        kinds = list(FOOD_KINDS.keys())
        origin = self.pos + pygame.math.Vector2(math.cos(base), math.sin(base)) * 40
        pat = self.pattern
        if pat == "aimed":
            angs = [base]
        elif pat == "aimed2":
            angs = [base - 0.1, base + 0.1]
        elif pat == "fan3":
            angs = [base - 0.3, base, base + 0.3]
        elif pat == "fan5":
            angs = [base + 0.3 * k for k in (-2, -1, 0, 1, 2)]
        else:
            n = 10 if self.phase == 2 else 14
            off = random.uniform(0, 6.283)
            for i in range(n):
                kind = "plate" if i % 2 == 0 else "compote"
                self.foods.append(Food(kind, self.pos, off + 6.283 * i / n))
            angs = []
            origin = None
        for a in angs:
            self.foods.append(Food(random.choice(kinds), origin, a))
        if self.game is not None:
            self.game.sfx.play("throw")

    def move_axis(self, level, step):
        self.pos.x += step.x
        self.hitbox.centerx = int(round(self.pos.x))
        for r in level.solid_rects_near(self.hitbox):
            if self.hitbox.colliderect(r):
                if step.x > 0:
                    self.hitbox.right = r.left
                elif step.x < 0:
                    self.hitbox.left = r.right
                self.pos.x = self.hitbox.centerx
        self.pos.y += step.y
        self.hitbox.centery = int(round(self.pos.y))
        for r in level.solid_rects_near(self.hitbox):
            if self.hitbox.colliderect(r):
                if step.y > 0:
                    self.hitbox.bottom = r.top
                elif step.y < 0:
                    self.hitbox.top = r.bottom
                self.pos.y = self.hitbox.centery

    #обновление
    def update(self, dt, player, level, game):
        self.game = game
        self.age += dt
        self.anim += dt
        self.update_fx(dt)
        if self.flash > 0:
            self.flash -= dt
        if self.dead:
            self.dead_t += dt
            if self.dead_t > 2.0 and not self.cleared:
                self.cleared = True
                game.toast("Путь свободен — беги к выходу!", (150, 255, 170))
            self.update_crackers(dt, level)
            return

        ratio = self.hp / float(self.max_hp)
        ph = 1 if ratio > 0.66 else (2 if ratio > 0.33 else 3)
        if ph != self.phase:
            self.phase = ph
            self.rage_t = 1.0
            self.wind = 0.0
            self.attack_t = max(self.attack_t, 1.2)
            game.shake = 0.4
            game.toast("Повариха в ярости!" if ph == 2 else "Тётя Света вышла из себя!", (255, 150, 120))

        # подброс петарды
        self.spawn_t -= dt
        if len(self.pickups) < 3 and self.spawn_t <= 0:
            for _ in range(40):
                tx = random.randint(1, level.w - 2)
                ty = random.randint(1, level.h - 2)
                if level.ch(tx, ty) not in ".P":
                    continue
                c = pygame.math.Vector2(tx * TILE + TILE / 2.0, ty * TILE + TILE / 2.0)
                if (c - player.pos).length() < 110 or (c - self.pos).length() < 100:
                    continue
                if any((c - q).length() < 80 for q in self.pickups):
                    continue
                self.pickups.append(c)
                break
            self.spawn_t = 2.0

        # движение
        v = player.pos - self.pos
        d = v.length()
        if d < 1:
            d = 1.0
        self.strafe_t -= dt
        if self.strafe_t <= 0:
            self.strafe = -self.strafe
            self.strafe_t = random.uniform(1.5, 3.0)
        speed = (55, 80, 105)[self.phase - 1]
        if self.rage_t > 0:
            self.rage_t -= dt
            speed = 0
        elif self.wind > 0:
            speed *= 0.3
        if d > 300:
            dirv = v / d
        elif d < 190:
            dirv = -v / d
        else:
            dirv = pygame.math.Vector2(-v.y, v.x) / d * self.strafe
        before = pygame.math.Vector2(self.pos)
        self.move_axis(level, dirv * speed * dt)
        self.vel = (self.pos - before) / max(dt, 1e-6)
        self.angle += clamp(angle_diff(math.atan2(v.y, v.x), self.angle), -4.0 * dt, 4.0 * dt)

        # атаки
        self.attack_t -= dt
        if self.wind > 0:
            self.wind -= dt
            if self.wind <= 0:
                self.fire(player)
        elif self.attack_t <= 0 and self.rage_t <= 0:
            self.pattern = self.pick_pattern()
            self.wind = (0.5, 0.42, 0.35)[self.phase - 1]
            self.attack_t = (1.7, 1.35, 1.1)[self.phase - 1] + self.wind

        # еда в полёте
        alive = []
        for f in self.foods:
            f.pos += f.vel * dt
            f.age += dt
            f.spin += f.spin_v * dt
            if f.age > 7.0 or level.solid_tile(tile_of(f.pos.x), tile_of(f.pos.y)):
                self.burst(f.pos, FOOD_KINDS[f.kind]["color"], 6, 130, 0.4, 3)
                game.sfx.play("splat")
                continue
            if (f.pos - player.pos).length() < f.r + 10:
                self.burst(f.pos, FOOD_KINDS[f.kind]["color"], 8, 150, 0.45, 3)
                game.sfx.play("splat")
                game.hurt_player()
                continue
            alive.append(f)
        self.foods = alive

        self.update_crackers(dt, level)

        if self.hitbox.colliderect(player.hitbox):
            game.hurt_player()

    def update_crackers(self, dt, level):
        remaining = []
        for c in self.crackers:
            step = min(CRACKER_SPEED * dt, c.left)
            n = int(step // 8) + 1
            sub = step / n
            boom = False
            for _ in range(n):
                c.pos += c.dir * sub
                if level.solid_tile(tile_of(c.pos.x), tile_of(c.pos.y)):
                    boom = True
                    break
                if not self.dead and (c.pos - self.pos).length() < self.radius + 6:
                    boom = True
                    break
            c.left -= step
            c.trail -= dt
            if c.trail <= 0:
                c.trail = 0.03
                self.particles.append([c.pos.x, c.pos.y, random.uniform(-30, 30), random.uniform(-30, 30),
                                       0.0, 0.25, (255, 190, 80), 3])
            if boom or c.left <= 0.5:
                self.explode(c.pos)
            else:
                remaining.append(c)
        self.crackers = remaining

    # отрисовка
    def draw_pickups(self, surf, assets, ox, oy, t):
        for q in self.pickups:
            bob = math.sin(t * 4 + q.x) * 3
            surf.blit(assets.cracker_icon, (int(q.x - 32 - ox), int(q.y - 32 - oy + bob)))

    def draw_overlay(self, ov, ox, oy):
        for pos, t in self.effects:
            k = t / 0.5
            rad = int(20 + 85 * k)
            a = int(190 * (1 - k))
            pygame.draw.circle(ov, (255, 170, 60, a), (int(pos.x - ox), int(pos.y - oy)), rad)
            pygame.draw.circle(ov, (255, 240, 170, min(255, a + 40)), (int(pos.x - ox), int(pos.y - oy)), rad, 3)
        if self.dead:
            return
        cx, cy = int(self.pos.x - ox), int(self.pos.y - oy)
        if self.wind > 0:
            pulse = int(48 + 8 * math.sin(self.anim * 30))
            pygame.draw.circle(ov, (255, 70, 60, 110), (cx, cy), pulse, 4)
        if self.flash > 0:
            pygame.draw.circle(ov, (255, 255, 255, 130), (cx, cy), 42)

    def draw(self, surf, assets, ox, oy, t):
        for f in self.foods:
            img = assets.rotated(("food", f.kind), assets.food[f.kind], -math.degrees(f.spin))
            surf.blit(img, img.get_rect(center=(int(f.pos.x - ox), int(f.pos.y - oy))))
        img = pygame.transform.rotate(assets.boss_sprite, -math.degrees(self.angle))
        if self.dead:
            img.set_alpha(150)
        cx, cy = int(self.pos.x - ox), int(self.pos.y - oy)
        surf.blit(img, img.get_rect(center=(cx, cy)))
        if self.dead:
            for i in range(4):
                a = t * 4 + i * 1.57
                pygame.draw.circle(surf, (255, 230, 90), (int(cx + math.cos(a) * 30), int(cy - 34 + math.sin(a) * 7)), 4)
        for c in self.crackers:
            img = assets.rotated("crk", assets.cracker_small, t * 700.0)
            surf.blit(img, img.get_rect(center=(int(c.pos.x - ox), int(c.pos.y - oy))))
        for p in self.particles:
            k = 1.0 - p[4] / p[5]
            r = max(1, int(p[7] * k))
            pygame.draw.circle(surf, p[6], (int(p[0] - ox), int(p[1] - oy)), r)

    def draw_icon(self, surf, assets, ox, oy, t):
        if self.dead or self.wind <= 0:
            return
        bob = math.sin(t * 14) * 2
        blit_text(surf, assets.fonts["icon"], "!", (255, 70, 70),
                  (int(self.pos.x - ox), int(self.pos.y - oy - 64 + bob)), "center")



# музыка
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MUSIC_DIRS = [os.path.join(BASE_DIR, "music"), os.path.join(os.getcwd(), "music")]
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
DISCO_SCALE = 8
MUSIC_FILES = {
    "menu": ("last_crismas.mp3", "last_crismas.ogg"),
    "game": ("gameplay.ogg", "gameplay.mp3", "gameplay.m4a"),
    "final": ("final.ogg", "final.mp3", "final.m4a"),
    "hall": ("kabinet.mp3", "kabinet.ogg"),
}
MUSIC_LEVELS = {"menu": 0.6, "game": 0.28, "final": 0.5, "hall": 0.42}
MUSIC_DUCK = 0.3
HALL_DUCK = 0.85
HALL_RANGE = TILE * 9
MUSIC_DEFAULT_VOLUME = 0.7


def find_music(name):
    for folder in MUSIC_DIRS:
        for fn in MUSIC_FILES[name]:
            path = os.path.join(folder, fn)
            if os.path.isfile(path):
                yield path


class Music:
    def __init__(self):
        self.enabled = False
        self.master = MUSIC_DEFAULT_VOLUME
        self.cur = None
        self.fade = 0.0
        self.duck_cur = 1.0
        self.extra_cur = 1.0
        self.hall_cur = 0.0
        self.hall_sound = None
        self.hall_loading = False
        self.hall_chan = None
        self.load_settings()
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            if pygame.mixer.get_init():
                pygame.mixer.set_reserved(1)
                self.hall_chan = pygame.mixer.Channel(0)
                self.enabled = True
        except Exception:
            self.enabled = False

    # громкость музыки из файла настроек
    def load_settings(self):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                self.master = clamp(float(json.load(f)["music_volume"]), 0.0, 1.0)
        except Exception:
            self.master = MUSIC_DEFAULT_VOLUME

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump({"music_volume": round(self.master, 3)}, f)
        except Exception:
            pass

    def set_master(self, v):
        self.master = clamp(v, 0.0, 1.0)

    # фоновая загрузка музыки актового зала
    def preload_hall(self):
        if not self.enabled or self.hall_sound is not None or self.hall_loading:
            return
        self.hall_loading = True
        threading.Thread(target=self._load_hall, daemon=True).start()

    def _load_hall(self):
        try:
            for path in find_music("hall"):
                try:
                    self.hall_sound = pygame.mixer.Sound(path)
                    break
                except Exception:
                    continue
        finally:
            self.hall_loading = False

    def _switch(self, name):
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        self.cur = name
        self.fade = 0.0
        if name is None:
            return
        for path in find_music(name):
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.set_volume(0.0)
                pygame.mixer.music.play(-1)
                return
            except Exception:
                continue

    # обновление музыки каждый кадр
    def update(self, dt, track, duck, extra, hall, muted):
        if not self.enabled:
            return
        k = min(1.0, dt * 3.0)
        self.duck_cur += (duck - self.duck_cur) * k
        self.extra_cur += (extra - self.extra_cur) * k
        if self.cur != track:
            self.fade = max(0.0, self.fade - dt / 1.1)
            if self.fade <= 0.0:
                self._switch(track)
        else:
            self.fade = min(1.0, self.fade + dt / 1.6)
        step = dt * 1.2
        goal = hall if hall is not None else 0.0
        self.hall_cur += clamp(goal - self.hall_cur, -step, step)
        loud = 0.0 if muted else self.master * self.extra_cur
        main = 0.0
        if self.cur is not None:
            main = MUSIC_LEVELS[self.cur] * self.fade * self.duck_cur * loud
            if self.cur == "game":
                main *= 1.0 - HALL_DUCK * self.hall_cur
        try:
            pygame.mixer.music.set_volume(clamp(main, 0.0, 1.0))
        except Exception:
            pass
        self._update_hall(hall is not None, loud)

    def _update_hall(self, active, loud):
        chan, snd = self.hall_chan, self.hall_sound
        if chan is None or snd is None:
            return
        try:
            if active and not chan.get_busy():
                chan.play(snd, loops=-1)
            elif not active and self.hall_cur < 0.003 and chan.get_busy():
                chan.stop()
            chan.set_volume(clamp(MUSIC_LEVELS["hall"] * self.hall_cur * loud, 0.0, 1.0))
        except Exception:
            pass


# Игра
class Game:
    def __init__(self):
        pygame.init()
        try:
            self.screen = pygame.display.set_mode((SW, SH), pygame.SCALED | pygame.RESIZABLE)
        except Exception:
            self.screen = pygame.display.set_mode((SW, SH))
        pygame.display.set_caption("MY TYPICAL SCHOOL DAY: Мой обычный день в школе")
        self.clock = pygame.time.Clock()
        self.assets = Assets()
        self.F = self.assets.fonts
        self.sfx = Sfx()
        self.music = Music()
        self.back_scene = "menu"
        self.settings_drag = False
        self.settings_index = 0
        self.slider_rect = pygame.Rect(SW // 2 - 260, 360, 520, 14)
        self.running = True
        self.t = 0.0
        self.scene = "menu"
        self.menu_index = 0
        self.menu_rects = []
        self.pause_index = 0
        self.fade = 1.0
        self.overlay = pygame.Surface((SW, SH), pygame.SRCALPHA)
        rng = random.Random(11)
        self.stars = [(rng.randint(0, SW), rng.randint(0, 330), rng.choice((1, 1, 2)), rng.random() * 6)
                      for _ in range(90)]
        self.snow = [[rng.uniform(0, SW), rng.uniform(0, SH), rng.uniform(30, 90),
                      rng.choice((1, 2, 2, 3)), rng.uniform(-18, 18)] for _ in range(110)]
        self.menu_sky = pygame.Surface((SW, SH))
        for y in range(SH):
            self.menu_sky.fill(mix((8, 10, 28), (40, 52, 96), y / float(SH)), (0, y, SW, 1))
        self.glow_title = None
        self._reset_run_state()

    #состояние забега
    def _reset_run_state(self):
        self.progress = Progress()
        self.levels = {}
        self.level = None
        self.player = None
        self.floor = 0
        self.checkpoint = None
        self.play_time = 0.0
        self.caught_count = 0
        self.stuns = 0
        self.toasts = []
        self.caught_by = None
        self.caught_t = 0.0
        self.note_text = None
        self.note_t = 0.0
        self.card_t = 0.0
        self.slide = 0
        self.slide_t = 0.0
        self.stair_cd = 0.0
        self.grace = 0.0
        self.shake = 0.0
        self.cam = pygame.math.Vector2(0, 0)
        self.hint_t = 0.0
        self.disco_seen = False

    @property
    def alarm(self):
        return self.progress.notes >= NOTES_NEEDED

    def start_new_game(self):
        self.music.preload_hall()
        self._reset_run_state()
        self.scene = "intro"
        self.slide = 0
        self.slide_t = 0.0
        self.fade = 1.0

    def begin_floor(self, idx, pos=None, card=True):
        self.floor = idx
        if idx not in self.levels:
            self.levels[idx] = Level(idx, self.progress, self.assets)
        self.level = self.levels[idx]
        if pos is None:
            pos = self.level.spawn
        self.player = Player(pos.x, pos.y)
        self.save_checkpoint(pos)
        self.snap_camera()
        self.stair_cd = 0.8
        self.grace = 1.5
        self.fade = 1.0
        if card:
            self.scene = "card"
            self.card_t = 0.0
        else:
            self.scene = "play"

    def save_checkpoint(self, pos=None):
        if pos is None:
            pos = self.checkpoint["pos"] if self.checkpoint else self.player.pos
        self.checkpoint = dict(floor=self.floor, pos=pygame.math.Vector2(pos), progress=self.progress.copy())

    def retry_floor(self):
        cp = self.checkpoint
        self.progress = cp["progress"].copy()
        self.floor = cp["floor"]
        self.levels[self.floor] = Level(self.floor, self.progress, self.assets)
        self.begin_floor(self.floor, pygame.math.Vector2(cp["pos"]), card=False)
        self.scene = "play"

    def go_stairs(self, stair):
        target = self.floor + (1 if stair.kind == "v" else -1)
        if target < 0 or target >= len(FLOORS):
            return
        if target not in self.levels:
            self.levels[target] = Level(target, self.progress, self.assets)
        lvl = self.levels[target]
        want = "^" if stair.kind == "v" else "v"
        pos = None
        for st in lvl.stairs:
            if st.kind == want:
                pos = pygame.math.Vector2(st.center)
                break
        if pos is None:
            pos = pygame.math.Vector2(lvl.spawn)
        self.sfx.play("stairs")
        self.begin_floor(target, pos, card=True)

    # события
    def handle_event(self, ev):
        if ev.type == pygame.QUIT:
            self.running = False
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_F11:
                try:
                    pygame.display.toggle_fullscreen()
                except Exception:
                    pass
                return
            if ev.key == pygame.K_m:
                self.sfx.muted = not self.sfx.muted
                self.toast("Звук выключен" if self.sfx.muted else "Звук включён")
                return
        fn = getattr(self, "ev_" + self.scene, None)
        if fn:
            fn(ev)

    def toast(self, text, color=WHITE):
        self.toasts.append([text, 3.0, color])
        self.toasts = self.toasts[-4:]

    def is_confirm(self, ev):
        return ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER)

    def ev_menu(self, ev):
        items = self.menu_items()
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):
                self.menu_index = (self.menu_index - 1) % len(items)
                self.sfx.play("menu")
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.menu_index = (self.menu_index + 1) % len(items)
                self.sfx.play("menu")
            elif self.is_confirm(ev):
                items[self.menu_index][1]()
        elif ev.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self.menu_rects):
                if r.collidepoint(ev.pos) and i != self.menu_index:
                    self.menu_index = i
                    self.sfx.play("menu")
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, r in enumerate(self.menu_rects):
                if r.collidepoint(ev.pos):
                    self.menu_index = i
                    items[i][1]()

    def menu_items(self):
        return [("Начать игру", self.start_new_game),
                ("Как играть", lambda: setattr(self, "scene", "help")),
                ("Настройки", self.open_settings),
                ("Звук: выкл" if self.sfx.muted else "Звук: вкл", self.toggle_sound),
                ("Выход", lambda: setattr(self, "running", False))]

    def toggle_sound(self):
        self.sfx.muted = not self.sfx.muted

    # настройки громкости
    def open_settings(self):
        self.back_scene = self.scene
        self.scene = "settings"
        self.settings_index = 0
        self.settings_drag = False

    def close_settings(self):
        self.settings_drag = False
        self.music.save_settings()
        self.scene = self.back_scene

    def volume_from_mouse(self, x):
        r = self.slider_rect
        self.music.set_master((x - r.left) / float(r.width))

    def ev_settings(self, ev):
        back_rect = pygame.Rect(0, 0, 300, 52)
        back_rect.center = (SW // 2, 470)
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_p):
                self.close_settings()
            elif ev.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                self.settings_index = 1 - self.settings_index
                self.sfx.play("menu")
            elif ev.key in (pygame.K_LEFT, pygame.K_a) and self.settings_index == 0:
                self.music.set_master(round(self.music.master * 20 - 1) / 20.0)
            elif ev.key in (pygame.K_RIGHT, pygame.K_d) and self.settings_index == 0:
                self.music.set_master(round(self.music.master * 20 + 1) / 20.0)
            elif self.is_confirm(ev) and self.settings_index == 1:
                self.close_settings()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.slider_rect.inflate(30, 40).collidepoint(ev.pos):
                self.settings_index = 0
                self.settings_drag = True
                self.volume_from_mouse(ev.pos[0])
            elif back_rect.collidepoint(ev.pos):
                self.close_settings()
        elif ev.type == pygame.MOUSEMOTION and self.settings_drag:
            self.volume_from_mouse(ev.pos[0])
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.settings_drag:
            self.settings_drag = False
            self.music.save_settings()

    def ev_help(self, ev):
        if ev.type == pygame.KEYDOWN or (ev.type == pygame.MOUSEBUTTONDOWN):
            self.scene = "menu"

    def ev_intro(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.begin_floor(0)
            return
        if self.is_confirm(ev) or (ev.type == pygame.MOUSEBUTTONDOWN):
            text = INTRO_SLIDES[self.slide][1]
            if self.slide_t * 55 < len(text):
                self.slide_t = len(text) / 55.0 + 0.01
            else:
                self.slide += 1
                self.slide_t = 0.0
                if self.slide >= len(INTRO_SLIDES):
                    self.begin_floor(0)

    def ev_card(self, ev):
        if self.card_t > 0.6 and (ev.type == pygame.KEYDOWN or ev.type == pygame.MOUSEBUTTONDOWN):
            self.scene = "play"

    def ev_play(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE or ev.key == pygame.K_p:
                self.scene = "pause"
                self.pause_index = 0
            elif ev.key in (pygame.K_e, pygame.K_SPACE):
                self.interact()
            elif ev.key == pygame.K_f:
                self.throw_cracker()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            ox, oy = int(round(self.cam.x)), int(round(self.cam.y))
            self.throw_cracker(pygame.math.Vector2(ev.pos[0] + ox, ev.pos[1] + oy))

    def ev_bossintro(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.begin_floor(ARENA_IDX)
            return
        if self.is_confirm(ev) or ev.type == pygame.MOUSEBUTTONDOWN:
            text = BOSS_INTRO_SLIDES[self.slide][1]
            if self.slide_t * 55 < len(text):
                self.slide_t = len(text) / 55.0 + 0.01
            else:
                self.slide += 1
                self.slide_t = 0.0
                if self.slide >= len(BOSS_INTRO_SLIDES):
                    self.begin_floor(ARENA_IDX)

    def ev_note(self, ev):
        if self.note_t > 0.5 and ev.type == pygame.KEYDOWN and ev.key in (
                pygame.K_RETURN, pygame.K_SPACE, pygame.K_e, pygame.K_ESCAPE, pygame.K_KP_ENTER):
            self.scene = "play"

    def ev_pause(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if ev.key in (pygame.K_ESCAPE, pygame.K_p):
            self.scene = "play"
        elif ev.key in (pygame.K_UP, pygame.K_w):
            self.pause_index = (self.pause_index - 1) % 4
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.pause_index = (self.pause_index + 1) % 4
        elif self.is_confirm(ev):
            if self.pause_index == 0:
                self.scene = "play"
            elif self.pause_index == 1:
                self.retry_floor()
            elif self.pause_index == 2:
                self.open_settings()
            else:
                self.scene = "menu"
                self.fade = 1.0

    def ev_caught(self, ev):
        if self.caught_t < 0.8 or ev.type != pygame.KEYDOWN:
            return
        if ev.key in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self.retry_floor()
        elif ev.key == pygame.K_ESCAPE:
            self.scene = "menu"
            self.fade = 1.0

    def ev_ending(self, ev):
        if self.is_confirm(ev) or ev.type == pygame.MOUSEBUTTONDOWN:
            if self.slide < len(ENDING_SLIDES):
                text = ENDING_SLIDES[self.slide][1]
                if self.slide_t * 55 < len(text):
                    self.slide_t = len(text) / 55.0 + 0.01
                else:
                    self.slide += 1
                    self.slide_t = 0.0
            else:
                self.scene = "menu"
                self.fade = 1.0
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.scene = "menu"
            self.fade = 1.0

    #взаимодействие
    def find_interact(self):
        p, lvl = self.player, self.level
        best = None

        def consider(dist, limit, kind, obj, label, bonus=0):
            nonlocal best
            if dist <= limit:
                score = dist - bonus
                if best is None or score < best[0]:
                    best = (score, kind, obj, label)

        for d in lvl.doors.values():
            dist = (d.center - p.pos).length()
            if d.locked:
                label = "Отпереть дверь (ключ)" if self.progress.keys > 0 else "Заперто — нужен ключ"
            else:
                label = "Закрыть дверь" if d.open_target else "Открыть дверь"
            consider(dist, 78, "door", d, label)
        for st in lvl.stairs:
            dist = (st.center - p.pos).length()
            nxt = self.floor + (1 if st.kind == "v" else -1)
            if 0 <= nxt < len(FLOORS):
                n_floor = 3 - nxt
                consider(dist, 84, "stairs", st,
                         ("Спуститься на %d этаж" if st.kind == "v" else "Подняться на %d этаж") % n_floor)
        for tch in lvl.teachers:
            if tch.can_trip():
                dist = (tch.pos - p.pos).length()
                consider(dist, 58, "teacher", tch, "Подставить ногу (%s)" % tch.cfg["name"], bonus=20)
        for sp in lvl.bang_spots:
            label = ("Взорвать петарду в туалете (%d)" % self.progress.crackers if self.progress.crackers > 0
                     else "Нужна петарда (поищи в младших классах)")
            consider((sp - p.pos).length(), 80, "bang", sp, label, bonus=30)
        if lvl.boss is not None and not lvl.boss.dead and p.cracks < 3:
            for q in lvl.boss.pickups:
                consider((q - p.pos).length(), 70, "cracker", q, "Подобрать петарду (%d/3)" % p.cracks, bonus=10)
        for r in lvl.exits:
            dist = (pygame.math.Vector2(r.center) - p.pos).length()
            if lvl.boss is not None:
                label = "Выйти из школы" if lvl.boss.cleared else "Сначала победи повариху!"
            elif self.progress.notes >= NOTES_NEEDED:
                label = "Выйти из школы"
            else:
                label = "Выход закрыт: нужны все 3 страницы (%d/3)" % self.progress.notes
            consider(dist, 90, "exit", r, label)
        return best

    def interact(self):
        cand = self.find_interact()
        if not cand:
            return
        _, kind, obj, _label = cand
        lvl, p = self.level, self.player
        if kind == "door":
            if obj.locked:
                if self.progress.keys > 0:
                    self.progress.keys -= 1
                    obj.locked = False
                    self.progress.unlocked.add((self.floor, obj.tx, obj.ty))
                    obj.set_open(True)
                    self.save_checkpoint()
                    self.sfx.play("unlock")
                    self.toast("Дверь отперта", (150, 255, 170))
                else:
                    self.sfx.play("locked")
                    self.toast("Заперто. Нужен ключ.", (255, 150, 120))
            else:
                if obj.open_target:
                    if lvl.door_occupied(obj, p):
                        self.toast("В проёме что-то мешает", (255, 150, 120))
                        return
                    obj.set_open(False)
                else:
                    obj.set_open(True)
                obj.auto = False
                self.sfx.play("door")
        elif kind == "stairs":
            if self.stair_cd <= 0:
                self.go_stairs(obj)
        elif kind == "bang":
            if self.progress.crackers <= 0:
                self.sfx.play("locked")
                self.toast("Нужна петарда. Поищи в классах младших классов.", (255, 150, 120))
                return
            self.progress.crackers -= 1
            self.sfx.play("boom")
            self.shake = max(self.shake, 0.3)
            if lvl.bang(self, obj):
                self.toast("БАХ! Директор пошла проверять, что случилось!", (255, 220, 130))
            else:
                self.toast("БАХ! Но директор сейчас занята другим…", (255, 190, 120))
        elif kind == "cracker":
            for i, q in enumerate(lvl.boss.pickups):
                if q is obj:
                    del lvl.boss.pickups[i]
                    break
            p.cracks += 1
            self.sfx.play("pick")
        elif kind == "teacher":
            obj.stun(6.0)
            self.stuns += 1
            self.sfx.play("stun")
            self.toast("Подножка! Он отключился на 6 секунд", (255, 230, 120))
        elif kind == "exit":
            if lvl.boss is not None:
                if lvl.boss.cleared:
                    self.sfx.play("win")
                    self.scene = "ending"
                    self.slide = 0
                    self.slide_t = 0.0
                    self.fade = 1.0
                else:
                    self.sfx.play("locked")
                    self.toast("Повариха не выпустит, пока она на ногах!", (255, 180, 120))
            elif self.progress.notes >= NOTES_NEEDED:
                self.sfx.play("door")
                self.scene = "bossintro"
                self.slide = 0
                self.slide_t = 0.0
                self.fade = 1.0
            else:
                self.sfx.play("locked")
                self.toast("Без трёх страниц журнала уходить нельзя — тебе никто не поверит!", (255, 180, 120))

    def throw_cracker(self, aim=None):
        if self.scene != "play" or self.level is None or self.level.boss is None:
            return
        b, p = self.level.boss, self.player
        if b.dead or p.cracks <= 0 or p.throw_cd > 0:
            return
        if aim is None:
            # автоприцел: с упреждением по скорости поварихи
            dist = (b.pos - p.pos).length()
            aim = pygame.math.Vector2(b.pos) + b.vel * (dist / CRACKER_SPEED)
        p.cracks -= 1
        p.throw_cd = 0.25
        b.throw(p.pos, aim)
        self.sfx.play("throw")

    def hurt_player(self):
        p = self.player
        if p.inv > 0 or self.scene != "play":
            return
        p.hp -= 1
        p.inv = 1.3
        self.shake = max(self.shake, 0.25)
        self.sfx.play("hurt")
        if p.hp <= 0:
            self.caught(self.level.boss)

    #обновление
    def update(self, dt):
        self.t += dt
        if self.fade > 0:
            self.fade = max(0.0, self.fade - dt * 1.6)
        for ts in self.toasts:
            ts[1] -= dt
        if self.shake > 0:
            self.shake -= dt
        self.toasts = [ts for ts in self.toasts if ts[1] > 0]
        for s in self.snow:
            s[1] += s[2] * dt
            s[0] += s[4] * dt
            if s[1] > SH + 5:
                s[1] = -5
                s[0] = random.uniform(0, SW)
        fn = getattr(self, "upd_" + self.scene, None)
        if fn:
            fn(dt)
        self.update_music(dt)

    # выбор музыки по сцене
    def music_plan(self):
        sc = self.back_scene if self.scene == "settings" else self.scene
        extra = 0.55 if sc == "pause" else 1.0
        if sc in ("menu", "help"):
            return "menu", 1.0, extra, None
        if sc == "intro":
            return "menu", MUSIC_DUCK, extra, None
        if sc == "bossintro":
            return "game", MUSIC_DUCK, extra, None
        if sc == "ending":
            return "final", MUSIC_DUCK, extra, None
        boss = self.level is not None and self.level.boss is not None
        if boss:
            return "final", 1.0, extra, None
        return "game", 1.0, extra, self.hall_mix()

    def hall_mix(self):
        lvl, p = self.level, self.player
        zone = lvl.data.get("music_zone") if lvl is not None else None
        if zone is None or p is None:
            return None
        x0, y0, x1, y1 = zone
        dx = max(x0 * TILE - p.pos.x, 0.0, p.pos.x - (x1 + 1) * TILE)
        dy = max(y0 * TILE - p.pos.y, 0.0, p.pos.y - (y1 + 1) * TILE)
        t = clamp(1.0 - math.hypot(dx, dy) / HALL_RANGE, 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    def update_music(self, dt):
        track, duck, extra, hall = self.music_plan()
        self.music.update(dt, track, duck, extra, hall, self.sfx.muted)

    def upd_intro(self, dt):
        self.slide_t += dt

    def upd_bossintro(self, dt):
        self.slide_t += dt

    def upd_ending(self, dt):
        self.slide_t += dt

    def upd_card(self, dt):
        self.card_t += dt
        self.update_camera(dt)
        if self.card_t > 2.6:
            self.scene = "play"

    def upd_note(self, dt):
        self.note_t += dt

    def upd_caught(self, dt):
        self.caught_t += dt

    def upd_play(self, dt):
        self.play_time += dt
        self.hint_t += dt
        if self.stair_cd > 0:
            self.stair_cd -= dt
        if self.grace > 0:
            self.grace -= dt
        if not self.disco_seen and self.level.disco is not None and (self.hall_mix() or 0.0) > 0.99:
            self.disco_seen = True
            self.toast("В актовом зале дискотека! Учителя танцуют и никого не замечают.", (255, 190, 235))
        keys = pygame.key.get_pressed()
        lvl, p = self.level, self.player
        p.update(dt, lvl, keys)
        lvl.update(dt, p, self)
        if self.scene != "play":
            return
        self.check_items()
        for tch in lvl.teachers:
            if self.grace <= 0 and tch.state != "STUNNED" and tch.hitbox.colliderect(p.hitbox):
                if (not p.hidden) or tch.state == "CHASE":
                    self.caught(tch)
                    return
        self.update_camera(dt)

    def check_items(self):
        p, lvl = self.player, self.level
        for it in list(lvl.items):
            if p.hitbox.colliderect(it.rect.inflate(14, 14)):
                lvl.items.remove(it)
                self.progress.collected.add((self.floor, it.tx, it.ty))
                if it.kind == "petard":
                    self.progress.crackers += 1
                    self.sfx.play("pick")
                    self.toast("Петарда! Взорви её в туалете — директор выйдет из кабинета.", (255, 190, 120))
                    self.save_checkpoint()
                elif it.kind == "key":
                    self.progress.keys += 1
                    self.sfx.play("pick")
                    self.toast("Найден ключ! Он подойдёт к запертой двери.", GOLD)
                    self.save_checkpoint()
                else:
                    self.progress.notes += 1
                    self.save_checkpoint()
                    note = lvl.data["note"]
                    extra = ""
                    if self.progress.notes >= NOTES_NEEDED:
                        extra = "\n\nВО ВСЕЙ ШКОЛЕ ВКЛЮЧИЛАСЬ СИГНАЛИЗАЦИЯ! Учителя стали быстрее. Беги к выходу!"
                    self.note_text = (note["title"], note["text"] + extra)
                    self.note_t = 0.0
                    self.scene = "note"
                    self.sfx.play("note")
                    return

    def caught(self, tch):
        self.caught_by = tch
        self.caught_count += 1
        self.caught_t = 0.0
        self.scene = "caught"
        self.sfx.play("caught")

    #камера
    def cam_target(self):
        lvl, p = self.level, self.player
        tx = p.pos.x - SW / 2.0
        ty = p.pos.y - SH / 2.0
        tx = -(SW - lvl.px_w) / 2.0 if lvl.px_w <= SW else clamp(tx, 0, lvl.px_w - SW)
        ty = -(SH - lvl.px_h) / 2.0 if lvl.px_h <= SH else clamp(ty, 0, lvl.px_h - SH)
        return pygame.math.Vector2(tx, ty)

    def snap_camera(self):
        self.cam = self.cam_target()

    def update_camera(self, dt):
        tgt = self.cam_target()
        k = min(1.0, dt * 8.0)
        self.cam += (tgt - self.cam) * k

    #отрисовка
    def draw(self):
        s = self.screen
        fn = getattr(self, "draw_" + self.scene, None)
        if fn:
            fn(s)
        if self.fade > 0:
            self.assets.black.set_alpha(int(255 * self.fade))
            s.blit(self.assets.black, (0, 0))

    def draw_snow(self, s):
        for x, y, sp, r, dr in self.snow:
            c = 170 + r * 25
            pygame.draw.circle(s, (c, c, 255), (int(x), int(y)), r)

    def draw_menu_bg(self, s):
        t = self.t
        s.blit(self.menu_sky, (0, 0))
        for x, y, r, ph in self.stars:
            c = 150 + int(80 * math.sin(t * 1.5 + ph))
            pygame.draw.circle(s, (c, c, min(255, c + 20)), (x, y), r)
        pygame.draw.circle(s, (236, 236, 214), (1040, 120), 46)
        pygame.draw.circle(s, (206, 206, 186), (1024, 106), 10)
        pygame.draw.circle(s, (206, 206, 186), (1054, 134), 7)
        ink = (14, 18, 32)
        pygame.draw.rect(s, ink, (180, 360, 920, 300))
        pygame.draw.rect(s, ink, (560, 270, 160, 100))
        pygame.draw.polygon(s, ink, [(536, 272), (640, 196), (744, 272)])
        pygame.draw.rect(s, (24, 30, 52), (180, 356, 920, 6))
        lit = None
        for r in range(3):
            for c in range(11):
                x, y = 230 + c * 74, 400 + r * 70
                on = math.sin(t * 0.6 + c * 1.9 + r * 2.7) > 0.72
                if (c, r) == (3, 1):
                    on = True
                    lit = (x + 18, y + 22)
                col = (255, 214, 120) if on else (26, 34, 58)
                pygame.draw.rect(s, col, (x, y, 36, 44), border_radius=3)
        pygame.draw.rect(s, (30, 22, 18), (610, 590, 60, 100), border_radius=4)
        pygame.draw.rect(s, (255, 214, 120), (616, 596, 48, 8))
        pygame.draw.rect(s, (60, 72, 104), (0, 660, SW, 60))
        pygame.draw.rect(s, (90, 104, 140), (0, 660, SW, 4))
        if lit:
            self.overlay.fill((0, 0, 0, 0))
            base = 1.0 + math.sin(t * 0.9) * 0.45
            pts = [lit]
            for i in range(13):
                a = base - 0.24 + 0.48 * i / 12.0
                pts.append((lit[0] + math.cos(a) * 420, lit[1] + math.sin(a) * 420))
            pygame.draw.polygon(self.overlay, (255, 240, 150, 60), ipts(pts))
            s.blit(self.overlay, (0, 0))
        self.draw_snow(s)

    def title_glow(self):
        if self.glow_title is None:
            img = self.F["title"].render(GAME_TITLE, True, (255, 200, 90))
            w, h = img.get_size()
            small = pygame.transform.smoothscale(img, (max(1, w // 6), max(1, h // 6)))
            self.glow_title = pygame.transform.smoothscale(small, (w + 40, h + 40))
        return self.glow_title

    def draw_menu(self, s):
        self.draw_menu_bg(s)
        pulse = 0.6 + 0.4 * math.sin(self.t * 2)
        g = self.title_glow()
        g.set_alpha(int(150 * pulse))
        s.blit(g, g.get_rect(center=(SW // 2, 150)))
        blit_text(s, self.F["title"], GAME_TITLE, (255, 232, 170), (SW // 2, 150), "center", (90, 40, 10))
        blit_text(s, self.F["big"], GAME_SUBTITLE.upper(), (170, 200, 255), (SW // 2, 232), "center", (0, 0, 20))
        items = self.menu_items()
        self.menu_rects = []
        for i, (label, _fn) in enumerate(items):
            r = pygame.Rect(0, 0, 380, 56)
            r.center = (SW // 2, 330 + i * 70)
            self.menu_rects.append(r)
            sel = i == self.menu_index
            if sel:
                panel(s, r, (255, 205, 100, 235), (255, 240, 200, 255), 14)
                blit_text(s, self.F["bold"], label, (40, 24, 8), r.center, "center", None)
            else:
                panel(s, r, (14, 20, 44, 205), (140, 160, 220, 70), 14)
                blit_text(s, self.F["bold"], label, (205, 214, 240), r.center, "center", None)
        blit_text(s, self.F["small"], "↑↓ / мышь — выбор · Enter — подтвердить · M — звук · F11 — во весь экран",
                  (150, 165, 205), (SW // 2, SH - 26), "center")

    def draw_settings(self, s):
        if self.back_scene == "pause":
            self.draw_world(s)
            self.draw_hud(s)
            self.assets.black.set_alpha(190)
            s.blit(self.assets.black, (0, 0))
        else:
            self.draw_menu_bg(s)
        panel(s, (SW // 2 - 360, 150, 720, 400), (8, 12, 28, 235), (255, 255, 255, 50), 18)
        blit_text(s, self.F["big"], "НАСТРОЙКИ", GOLD, (SW // 2, 205), "center")
        sel = self.settings_index == 0
        blit_text(s, self.F["bold"], "Громкость музыки", (255, 232, 170) if sel else (205, 214, 240),
                  (SW // 2 - 260, 300))
        pct = int(round(self.music.master * 100))
        blit_text(s, self.F["bold"], "%d%%" % pct, (255, 232, 170) if sel else (205, 214, 240),
                  (SW // 2 + 260, 300), "topright")
        r = self.slider_rect
        pygame.draw.rect(s, (30, 38, 70), r, border_radius=7)
        fill = pygame.Rect(r.left, r.top, int(r.width * self.music.master), r.height)
        if fill.width > 0:
            pygame.draw.rect(s, (255, 205, 100) if sel else (140, 160, 220), fill, border_radius=7)
        pygame.draw.rect(s, (200, 210, 240), r, 2, border_radius=7)
        kx = r.left + int(r.width * self.music.master)
        pygame.draw.circle(s, (255, 240, 200) if sel else (190, 200, 235), (kx, r.centery), 13)
        pygame.draw.circle(s, (90, 60, 20), (kx, r.centery), 13, 2)
        back = pygame.Rect(0, 0, 300, 52)
        back.center = (SW // 2, 470)
        sel_b = self.settings_index == 1
        panel(s, back, (255, 205, 100, 235) if sel_b else (14, 20, 44, 215),
              (255, 240, 200, 255) if sel_b else (140, 160, 220, 80), 14)
        blit_text(s, self.F["bold"], "Назад", (40, 24, 8) if sel_b else (205, 214, 240), back.center, "center", None)
        blit_text(s, self.F["small"], "← → / мышь — громкость · ↑↓ — выбор · Esc — назад", (150, 165, 205),
                  (SW // 2, 520), "center")

    def draw_help(self, s):
        self.draw_menu_bg(s)
        panel(s, (140, 50, SW - 280, SH - 100), (8, 12, 28, 235), (255, 255, 255, 50), 18)
        blit_text(s, self.F["big"], "КАК ИГРАТЬ", GOLD, (SW // 2, 100), "center")
        rows = [
            ("WASD / стрелки", "ходить"),
            ("Shift (держать)", "красться: тихо и почти незаметно, но медленно"),
            ("E / Пробел", "дверь, ключ, лестница, выход, подножка учителю"),
            ("Esc / P", "пауза"),
            ("M · F11", "звук вкл/выкл · полный экран"),
        ]
        y = 160
        for k, v in rows:
            blit_text(s, self.F["bold"], k, (255, 220, 140), (190, y))
            blit_text(s, self.F["norm"], v, (225, 230, 245), (470, y))
            y += 44
        tips = ("Жёлтый конус — зона зрения учителя. Заметят — конус краснеет, а над головой "
                "появляется «?» и затем «!» (погоня).\n"
                "Беги — шумишь: учитель услышит и пойдёт проверить. Красться — тихо.\n"
                "Зелёные тени с куртками — укрытие: внутри тебя не видно.\n"
                "Закрытые двери не пропускают взгляд, но учителя открывают их сами.\n"
                "Подножка со спины (пока учитель тебя не заметил) отключает его на 6 секунд.\n"
                "Ключ открывает одну запертую дверь. Нужно найти 3 страницы журнала и выйти через главный вход.")
        yy = 400
        for line in wrap_text(self.F["small"], tips, SW - 400):
            blit_text(s, self.F["small"], line, (200, 210, 235), (190, yy))
            yy += 27
        blit_text(s, self.F["small"], "Нажми любую клавишу, чтобы вернуться", (150, 165, 205),
                  (SW // 2, SH - 80), "center")

    def draw_typed(self, s, slides, heading_color):
        head, text = slides[self.slide]
        blit_text(s, self.F["head"], head, heading_color, (SW // 2, 200), "center", (0, 0, 0))
        shown = text[:int(self.slide_t * 55)]
        done = len(shown) >= len(text)
        panel(s, (170, 300, SW - 340, 270), (8, 12, 28, 225), (255, 255, 255, 50), 18)
        yy = 326
        for line in wrap_text(self.F["norm"], shown, SW - 420):
            blit_text(s, self.F["norm"], line, (232, 236, 250), (210, yy))
            yy += 36
        if done and int(self.t * 2) % 2 == 0:
            blit_text(s, self.F["small"], "Пробел — дальше", (160, 175, 215), (SW - 210, 540), "topright")

    def draw_intro(self, s):
        s.blit(self.menu_sky, (0, 0))
        self.draw_snow(s)
        self.draw_typed(s, INTRO_SLIDES, (255, 205, 100))
        blit_text(s, self.F["small"], "Esc — пропустить", (130, 145, 185), (SW - 30, SH - 36), "topright")

    def draw_bossintro(self, s):
        s.blit(self.menu_sky, (0, 0))
        self.draw_snow(s)
        self.draw_typed(s, BOSS_INTRO_SLIDES, (255, 150, 120))
        blit_text(s, self.F["small"], "Esc — пропустить", (130, 145, 185), (SW - 30, SH - 36), "topright")

    def draw_ending(self, s):
        s.blit(self.menu_sky, (0, 0))
        self.draw_snow(s)
        if self.slide < len(ENDING_SLIDES):
            self.draw_typed(s, ENDING_SLIDES, (255, 220, 140))
            return
        panel(s, (300, 120, SW - 600, 470), (8, 12, 28, 235), (255, 255, 255, 60), 18)
        blit_text(s, self.F["head"], "ПОБЕДА!", GOLD, (SW // 2, 200), "center")
        mins = int(self.play_time // 60)
        secs = int(self.play_time % 60)
        rating = "S" if self.caught_count == 0 else "A" if self.caught_count <= 2 else \
            "B" if self.caught_count <= 5 else "C"
        lines = [("Время", "%d:%02d" % (mins, secs)), ("Раз поймали", str(self.caught_count)),
                 ("Подножек", str(self.stuns)), ("Оценка", rating)]
        y = 290
        for k, v in lines:
            blit_text(s, self.F["norm"], k, (200, 210, 235), (400, y))
            blit_text(s, self.F["bold"], v, GOLD, (SW - 400, y), "topright")
            y += 50
        blit_text(s, self.F["small"], "Enter — в главное меню", (160, 175, 215), (SW // 2, 540), "center")

    def draw_world(self, s):
        lvl, p = self.level, self.player
        ox, oy = int(round(self.cam.x)), int(round(self.cam.y))
        if self.shake > 0:
            amp = int(min(self.shake, 0.4) * 22)
            ox += random.randint(-amp, amp)
            oy += random.randint(-amp, amp)
        s.fill(BG_COLOR)
        s.blit(lvl.static, (-ox, -oy))
        if self.alarm and (lvl.boss is None or lvl.boss.cleared):
            for r in lvl.exits:
                g = self.assets.glow_green
                s.blit(g, g.get_rect(center=(r.centerx - ox, r.centery - oy)))
        lvl.draw_under(s, ox, oy, self.t)
        lvl.draw_disco(s, ox, oy, self.t)
        lvl.draw_dancers(s, self.assets, ox, oy, self.t)
        if lvl.boss is not None:
            lvl.boss.draw_pickups(s, self.assets, ox, oy, self.t)
        self.overlay.fill((0, 0, 0, 0))
        for tch in lvl.teachers:
            tch.draw_cone(self.overlay, lvl, ox, oy)
        if lvl.boss is not None:
            lvl.boss.draw_overlay(self.overlay, ox, oy)
        s.blit(self.overlay, (0, 0))
        for tch in lvl.teachers:
            tch.draw(s, self.assets, ox, oy, self.t)
        if lvl.boss is not None:
            lvl.boss.draw(s, self.assets, ox, oy, self.t)
        p.draw(s, self.assets, ox, oy)
        lvl.draw_disco_top(s, ox, oy, self.t)
        lvl.draw_zones(s, ox, oy)
        self.assets.vignette.set_alpha(110 if lvl.boss is not None else 255)
        s.blit(self.assets.vignette, (0, 0))
        for tch in lvl.teachers:
            tch.draw_icon(s, self.assets, ox, oy, self.t)
        if lvl.boss is not None:
            lvl.boss.draw_icon(s, self.assets, ox, oy, self.t)
        if self.alarm:
            a = 24 + int(24 * (0.5 + 0.5 * math.sin(self.t * 7)))
            self.assets.red.set_alpha(a)
            s.blit(self.assets.red, (0, 0))

    def clock_text(self):
        mins = int(CLOCK_START + self.play_time * CLOCK_SPEED / 60.0) % 1440
        return "%02d:%02d" % (mins // 60, mins % 60)

    def draw_hud(self, s):
        p, lvl = self.player, self.level
        panel(s, (16, 16, 330, 132))
        blit_text(s, self.F["bold"], "%s · %s" % (lvl.data["name"].upper(), self.clock_text()), GOLD, (30, 24))
        s.blit(pygame.transform.smoothscale(self.assets.key_icon, (34, 34)), (28, 56))
        blit_text(s, self.F["norm"], "× %d" % self.progress.keys, WHITE, (66, 60))
        s.blit(pygame.transform.smoothscale(self.assets.note_icon, (34, 34)), (150, 56))
        blit_text(s, self.F["norm"], "%d / %d" % (self.progress.notes, NOTES_NEEDED), WHITE, (188, 60))
        if lvl.bang_spots:
            s.blit(pygame.transform.smoothscale(self.assets.cracker_icon, (34, 34)), (240, 56))
            blit_text(s, self.F["norm"], "× %d" % self.progress.crackers, WHITE, (278, 60))
        chase = any(t.state == "CHASE" for t in lvl.teachers)
        top = max([t.alert for t in lvl.teachers] + [0.0])
        if chase:
            status, col = "ПОГОНЯ!", (255, 90, 90)
        elif p.hidden:
            status, col = "В УКРЫТИИ", (120, 255, 170)
        elif top > 0.08:
            status, col = "ТЕБЯ ЗАМЕЧАЮТ…", (255, 190, 80)
        elif p.sneaking:
            status, col = "ТИХО", (130, 220, 255)
        else:
            status, col = "СПОКОЙНО", (180, 190, 215)
        blit_text(s, self.F["bold"], status, col, (30, 100))
        pygame.draw.rect(s, (30, 36, 60), (190, 104, 140, 12), border_radius=6)
        fill = 1.0 if chase else clamp(top, 0, 1)
        if fill > 0:
            pygame.draw.rect(s, mix((255, 220, 90), (255, 60, 60), fill), (190, 104, int(140 * fill), 12), border_radius=6)
        pygame.draw.rect(s, (200, 210, 240), (190, 104, 140, 12), 1, border_radius=6)

        obj = lvl.data["obj_done"] if (self.floor, *self._note_tile()) in self.progress.collected \
            else lvl.data["obj_find"]
        if lvl.boss is None and "obj_steps" in lvl.data and obj == lvl.data["obj_find"]:
            st = lvl.data["obj_steps"]
            if self.progress.keys > 0:
                obj = st["key"]
            elif any(t.kind == "director" and t.state == "SEARCH" for t in lvl.teachers):
                obj = st["lured"]
            elif self.progress.crackers > 0:
                obj = st["petard"]
        if lvl.boss is not None:
            obj = lvl.data["obj_done"] if lvl.boss.dead else lvl.data["obj_find"]
        elif self.alarm:
            obj = "Все страницы собраны! Спускайся на 1 этаж и беги к главному выходу!" \
                if self.floor != len(FLOORS) - 1 else "Все страницы собраны! Беги к главному выходу в холле!"
        lines = wrap_text(self.F["small"], obj, 330)
        panel(s, (SW - 366, 16, 350, 46 + 24 * len(lines)))
        blit_text(s, self.F["bold"], "ЦЕЛЬ", (150, 200, 255), (SW - 350, 24))
        for i, ln in enumerate(lines):
            blit_text(s, self.F["small"], ln, (225, 232, 250), (SW - 350, 54 + i * 24))

        cand = self.find_interact()
        if cand:
            label = cand[3]
            w = self.F["bold"].size(label)[0] + 90
            r = pygame.Rect(0, 0, w, 46)
            r.center = (SW // 2, SH - 64)
            panel(s, r, (10, 14, 28, 215), (255, 220, 140, 120), 12)
            kb = pygame.Rect(r.x + 12, r.y + 9, 28, 28)
            pygame.draw.rect(s, (255, 220, 140), kb, border_radius=6)
            blit_text(s, self.F["bold"], "E", (40, 24, 8), kb.center, "center", None)
            blit_text(s, self.F["bold"], label, WHITE, (r.x + 52, r.y + 9))
        y = SH - 140
        for text, _t, color in reversed(self.toasts):
            blit_text(s, self.F["norm"], text, color, (SW // 2, y), "center")
            y -= 34
        if lvl.boss is not None:
            self.draw_boss_hud(s)
        if self.hint_t < 9 and self.floor == 0:
            blit_text(s, self.F["small"], "WASD — ходить · Shift — красться · E — действие · Esc — пауза",
                      (190, 205, 240), (SW // 2, SH - 24), "center")

    def draw_boss_hud(self, s):
        p, b = self.player, self.level.boss
        panel(s, (16, 156, 330, 76))
        for i in range(5):
            draw_heart(s, 42 + i * 36, 182, 26, (230, 60, 80) if i < p.hp else (70, 50, 62))
        blit_text(s, self.F["small"], "ПЕТАРДЫ", (255, 210, 150), (30, 200))
        for i in range(3):
            if i < p.cracks:
                s.blit(self.assets.cracker_small, (128 + i * 40, 194))
            else:
                pygame.draw.rect(s, (90, 96, 120), (134 + i * 40, 200, 24, 24), 1, border_radius=4)
        x, w = 380, 520
        panel(s, (x - 10, 14, w + 20, 62))
        blit_text(s, self.F["bold"], BOSS_NAME, (255, 220, 190), (SW // 2, 28), "center")
        pygame.draw.rect(s, (46, 20, 26), (x, 46, w, 20), border_radius=10)
        fill = int(w * max(0, b.hp) / float(b.max_hp))
        if fill > 0:
            col = (90, 200, 90) if b.phase == 1 else (240, 190, 60) if b.phase == 2 else (240, 70, 60)
            pygame.draw.rect(s, col, (x, 46, fill, 20), border_radius=10)
        for k in (0.33, 0.66):
            pygame.draw.line(s, (20, 10, 14), (x + int(w * k), 46), (x + int(w * k), 65), 2)
        pygame.draw.rect(s, (240, 230, 230), (x, 46, w, 20), 2, border_radius=10)
        if b.age < 14 and not b.dead:
            blit_text(s, self.F["small"], "E — подобрать петарду · ЛКМ — бросить в курсор · F — бросить в повариху",
                      (190, 205, 240), (SW // 2, SH - 24), "center")

    def _note_tile(self):
        for ty, row in enumerate(self.level.rows):
            for tx, ch in enumerate(row):
                if ch == "n":
                    return (tx, ty)
        return (-1, -1)

    def draw_play(self, s):
        self.draw_world(s)
        self.draw_hud(s)

    def draw_card(self, s):
        self.draw_world(s)
        a = clamp(min(self.card_t / 0.5, (2.6 - self.card_t) / 0.6), 0, 1)
        self.assets.black.set_alpha(int(190 * a))
        s.blit(self.assets.black, (0, 0))
        d = self.level.data
        blit_text(s, self.F["head"], d["name"].upper(), (255, 225, 150), (SW // 2, SH // 2 - 40), "center",
                  (0, 0, 0), int(255 * a))
        blit_text(s, self.F["big"], d["subtitle"], (190, 205, 245), (SW // 2, SH // 2 + 30), "center",
                  (0, 0, 0), int(255 * a))
        blit_text(s, self.F["norm"], self.clock_text(), (160, 175, 215), (SW // 2, SH // 2 + 84), "center",
                  (0, 0, 0), int(255 * a))

    def draw_note(self, s):
        self.draw_world(s)
        self.draw_hud(s)
        self.assets.black.set_alpha(170)
        s.blit(self.assets.black, (0, 0))
        title, text = self.note_text
        r = (SW // 2 - 330, 110, 660, 500)
        panel(s, r, (244, 238, 218, 255), (120, 100, 70, 255), 10)
        blit_text(s, self.F["big"], title, (70, 40, 20), (SW // 2, 160), "center", None)
        yy = 220
        for ln in wrap_text(self.F["norm"], text, 590):
            blit_text(s, self.F["norm"], ln, (50, 44, 40), (SW // 2 - 295, yy), "topleft", None)
            yy += 31
        if self.note_t > 0.5:
            blit_text(s, self.F["small"], "Пробел — убрать в карман", (110, 90, 70), (SW // 2, 580), "center", None)

    def draw_pause(self, s):
        self.draw_world(s)
        self.draw_hud(s)
        self.assets.black.set_alpha(150)
        s.blit(self.assets.black, (0, 0))
        blit_text(s, self.F["head"], "ПАУЗА", GOLD, (SW // 2, 220), "center")
        for i, label in enumerate(("Продолжить", "Начать этаж заново", "Настройки", "В главное меню")):
            r = pygame.Rect(0, 0, 400, 52)
            r.center = (SW // 2, 320 + i * 66)
            sel = i == self.pause_index
            panel(s, r, (255, 205, 100, 235) if sel else (14, 20, 44, 215),
                  (255, 240, 200, 255) if sel else (140, 160, 220, 80), 14)
            blit_text(s, self.F["bold"], label, (40, 24, 8) if sel else (205, 214, 240), r.center, "center", None)

    def draw_caught(self, s):
        self.draw_world(s)
        self.assets.red.set_alpha(90)
        s.blit(self.assets.red, (0, 0))
        self.assets.black.set_alpha(140)
        s.blit(self.assets.black, (0, 0))
        blit_text(s, self.F["head"], "ТЕБЯ ПОЙМАЛИ!", (255, 110, 100), (SW // 2, 230), "center")
        if self.caught_by is not None:
            panel(s, (240, 300, SW - 480, 130), (10, 14, 28, 225), (255, 120, 100, 120), 14)
            blit_text(s, self.F["bold"], self.caught_by.cfg["name"], GOLD, (270, 316))
            yy = 354
            for ln in wrap_text(self.F["norm"], self.caught_by.cfg["quote"], SW - 540):
                blit_text(s, self.F["norm"], ln, WHITE, (270, yy))
                yy += 32
        if self.caught_t > 0.8:
            again = "ещё раз с начала схватки" if self.level.boss is not None else "ещё раз с начала этажа"
            blit_text(s, self.F["bold"], "R / Enter — %s · Esc — в меню" % again, (210, 220, 245),
                      (SW // 2, 500), "center")

    #главный цикл
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for ev in pygame.event.get():
                self.handle_event(ev)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


def main():
    Game().run()
    sys.exit()


if __name__ == "__main__":
    main()
