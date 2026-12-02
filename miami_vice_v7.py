# -*- coding: utf-8 -*-
"""
MIAMI VICE v3 — большой город с островами, яхтами, особняком и реалистичной графикой.

ЧТО НОВОГО
  * Карта окружена океаном. 3 острова: Остров Особняка (в особняк можно зайти),
    Пальмовый риф (пляжный клуб) и Скала с маяком. До них можно доплыть или доехать на яхте.
  * Центр - Даунтаун с небоскрёбами (стекло и известняк), вокруг Мидтаун (дома 8-16 этажей
    с мансардами) и несколько кварталов невысоких домов в стиле Бруклина: коричневый кирпич,
    карнизы, крыльца, пожарные лестницы, баки на крышах, кондиционеры, навесы магазинов.
  * ГРАФИКА: кирпичные/каменные/стеклянные текстуры, дневное небо с облаками, тёплый свет с
    холодными тенями, запечённые тени на земле, осенние деревья, светофоры, фонари, зебры.
  * Яхты и катера: подойдите/подплывите и нажмите [E] - можно рулить, выйти и плавать.
  * Машины с реальным разгоном (0-100 км/ч за 4.5-10 с), плавным педалированием, ручником,
    поворотом, зависящим от скорости, креном кузова.
  * Люди: у каждого две ноги с коленями и руки с локтями, одежда и причёски.
    (Раньше обе ноги были «одной» сеткой: в Ursina одну Mesh нельзя отдавать двум Entity.)

Запуск:  pip install ursina pillow   ->   python miami_vice.py
При первом запуске создаются текстуры и музыка (5-15 секунд), потом всё берётся из кэша.
"""
import os
import sys
import math
import json
import random
import socket
import wave
from array import array

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)

from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from PIL import Image, ImageDraw, ImageChops
from panda3d.core import TransparencyAttrib, AntialiasAttrib, loadPrcFileData

# сглаживание краёв и чёткие текстуры под углом (задаётся ДО создания окна)
loadPrcFileData('', 'framebuffer-multisample 1\nmultisamples 4\ntexture-anisotropic-degree 8')

# =====================================================================================
#  1. РЕСУРСЫ
# =====================================================================================
TEX_DIR = 'textures_v3'
os.makedirs(TEX_DIR, exist_ok=True)
P = lambda n: f'{TEX_DIR}/{n}.png'
SKY_PATH, ROAD_PATH, WALK_PATH, WATER_PATH = P('sky'), P('road'), P('sidewalk'), P('water')
STONE_PATH, MANSION_PATH, MINIMAP_PATH = P('stone_office'), P('mansion_wall'), P('minimap')
BRICK_PATHS = [P('brick_brown'), P('brick_red'), P('brick_tan')]
GLASS_PATHS = [P('glass_blue'), P('glass_smoke')]

# мир: вода со всех сторон
WORLD_X0, WORLD_X1 = -520.0, 520.0
WORLD_Z0, WORLD_Z1 = -460.0, 460.0
SKIRT, SKIRT_DEPTH = 8.0, 1.3
DEEP_Y = -0.9
NET_PORT = 5555
SAVE_PATH = 'savegame.json'
FOG_COLOR = (0.76, 0.80, 0.86)


def cc(v):
    return max(0, min(255, int(v)))


def jit(c, v):
    return (cc(c[0] + v), cc(c[1] + v), cc(c[2] + v))


def mix_stops(stops, e):
    if e <= stops[0][0]:
        return stops[0][1]
    for i in range(len(stops) - 1):
        e0, c0 = stops[i]
        e1, c1 = stops[i + 1]
        if e <= e1:
            t = 0.0 if e1 == e0 else (e - e0) / (e1 - e0)
            return tuple(c0[k] + (c1[k] - c0[k]) * t for k in range(3))
    return stops[-1][1]


def draw_window(d, cx, top, w, h, rng, trim, curtains=True):
    d.rectangle([cx - w // 2 - 9, top - 17, cx + w // 2 + 9, top - 5], fill=trim)               # перемычка
    d.rectangle([cx - 5, top - 20, cx + 5, top - 5], fill=jit(trim, -22))                          # замковый камень
    d.rectangle([cx - w // 2 - 9, top + h + 3, cx + w // 2 + 9, top + h + 13], fill=jit(trim, -12))  # подоконник
    d.rectangle([cx - w // 2 - 4, top - 4, cx + w // 2 + 4, top + h + 4], fill=jit(trim, 6))     # рама
    for i in range(h):
        t = i / max(1, h)
        d.line([cx - w // 2, top + i, cx + w // 2, top + i], fill=(cc(82 - 44 * t), cc(102 - 48 * t), cc(128 - 54 * t)))
    d.polygon([(cx - w // 2, top + h * 0.5), (cx - w // 2 + w * 0.45, top + 1), (cx - w // 2 + w * 0.72, top + 1),
               (cx - w // 2, top + h * 0.85)], fill=(128, 148, 172))
    if curtains:
        r = rng.random()
        if r < 0.28:
            d.rectangle([cx - w // 2, top, cx + w // 2, top + int(h * rng.uniform(0.3, 0.8))], fill=(208, 198, 172))
        elif r < 0.45:
            d.rectangle([cx - w // 2, top, cx - w // 2 + int(w * 0.25), top + h], fill=(120, 62, 58))
            d.rectangle([cx + w // 2 - int(w * 0.25), top, cx + w // 2, top + h], fill=(120, 62, 58))
    d.rectangle([cx - 1, top, cx + 1, top + h], fill=trim)
    d.rectangle([cx - w // 2, top + int(h * 0.4), cx + w // 2, top + int(h * 0.4) + 2], fill=trim)


def gen_brick(path, base, seed, trim=(214, 205, 180)):
    """Тайл 3 м x 6.8 м (2 этажа): кирпич, окна с перемычками, подоконниками, шторами."""
    W, H = 256, 512
    rng = random.Random(seed)
    img = Image.new('RGB', (W, H), (76, 66, 60))
    d = ImageDraw.Draw(img)
    for r in range(H // 8):
        off = 0 if r % 2 == 0 else 8
        for xk in range(-1, W // 16 + 1):
            x, y = xk * 16 + off, r * 8
            v = rng.randint(-16, 16)
            c = (cc(base[0] + v + rng.randint(-5, 5)), cc(base[1] + v * 0.8), cc(base[2] + v * 0.7))
            d.rectangle([x + 1, y + 1, x + 15, y + 7], fill=c)
    for fl in range(2):
        draw_window(d, 128, fl * 256 + 56, 84, 150, rng, trim)
        d.rectangle([0, fl * 256 + 246, W, fl * 256 + 254], fill=jit(trim, -40))              # пояс этажа
        d.line([0, fl * 256 + 255, W, fl * 256 + 255], fill=(60, 52, 46), width=2)
    for _ in range(900):                                                                       # грязь/пятна
        x, y = rng.randint(0, W - 1), rng.randint(0, H - 1)
        v = rng.randint(-22, 0)
        d.point((x, y), fill=(cc(base[0] + v), cc(base[1] + v), cc(base[2] + v)))
    img.save(path)


def gen_stone_office(path):
    """Известняковое здание с рядами окон (как высотки слева на референсе). Тайл 6x6 м."""
    W = 256
    rng = random.Random(33)
    base = (198, 184, 158)
    img = Image.new('RGB', (W, W), base)
    d = ImageDraw.Draw(img)
    for y in range(0, W, 32):
        d.line([0, y, W, y], fill=(168, 154, 130), width=1)
        for x in range(rng.randint(0, 31), W, 64):
            d.line([x, y, x, y + 31], fill=(176, 162, 138), width=1)
    for _ in range(2500):
        x, y = rng.randint(0, W - 1), rng.randint(0, W - 1)
        v = rng.randint(-14, 8)
        d.point((x, y), fill=jit(base, v))
    for fl in range(2):
        for k in range(4):
            cx, top = 32 + k * 64, fl * 128 + 30
            d.rectangle([cx - 20, top - 6, cx + 20, top + 82], fill=(222, 212, 188))
            for i in range(76):
                t = i / 76.0
                d.line([cx - 16, top + i, cx + 16, top + i], fill=(cc(70 - 30 * t), cc(88 - 34 * t), cc(112 - 40 * t)))
            d.polygon([(cx - 16, top + 40), (cx - 2, top), (cx + 8, top), (cx - 16, top + 62)], fill=(112, 132, 158))
            d.line([cx, top, cx, top + 76], fill=(222, 212, 188), width=2)
            d.line([cx - 16, top + 30, cx + 16, top + 30], fill=(222, 212, 188), width=2)
        d.rectangle([0, fl * 128 + 118, W, fl * 128 + 127], fill=(180, 166, 140))
    img.save(path)


def gen_glass(path, base, seed):
    W = 256
    rng = random.Random(seed)
    img = Image.new('RGB', (W, W), (34, 40, 50))
    d = ImageDraw.Draw(img)
    for gx in range(4):
        for gy in range(2):
            x0, y0 = gx * 64 + 3, gy * 128 + 3
            lit = rng.random() < 0.07
            k = rng.randint(-14, 14)
            for i in range(122):
                t = i / 122.0
                if lit:
                    col = (255, cc(214 - 20 * t), cc(140 - 30 * t))
                else:
                    col = (cc(base[0] + 38 * (1 - t) + k), cc(base[1] + 44 * (1 - t) + k), cc(base[2] + 40 * (1 - t) + k))
                d.line([x0, y0 + i, x0 + 57, y0 + i], fill=col)
            if not lit:
                d.polygon([(x0, y0 + 90), (x0 + 30, y0), (x0 + 44, y0), (x0, y0 + 122)], fill=(cc(base[0] + 80), cc(base[1] + 88), cc(base[2] + 80)))
    img.save(path)


def gen_mansion_wall(path):
    W = 256
    rng = random.Random(8)
    img = Image.new('RGB', (W, W), (236, 226, 204))
    d = ImageDraw.Draw(img)
    for _ in range(1800):
        x, y = rng.randint(0, W - 1), rng.randint(0, W - 1)
        d.point((x, y), fill=jit((236, 226, 204), rng.randint(-10, 4)))
    d.rectangle([0, 0, W, 8], fill=(214, 204, 182))
    d.rectangle([0, 246, W, 255], fill=(206, 196, 174))
    d.rectangle([58, 38, 198, 214], fill=(250, 246, 236))                                   # наличники
    for i in range(160):
        t = i / 160.0
        d.line([76, 54 + i, 180, 54 + i], fill=(cc(74 - 30 * t), cc(96 - 36 * t), cc(122 - 44 * t)))
    d.ellipse([76, 38, 180, 88], fill=(250, 246, 236))
    d.pieslice([80, 46, 176, 100], 180, 360, fill=(70, 92, 118))
    d.line([128, 54, 128, 214], fill=(250, 246, 236), width=3)
    d.line([76, 120, 180, 120], fill=(250, 246, 236), width=3)
    d.rectangle([20, 50, 54, 210], fill=(58, 98, 84))                                       # ставни
    d.rectangle([202, 50, 236, 210], fill=(58, 98, 84))
    for yy in range(58, 206, 10):
        d.line([22, yy, 52, yy], fill=(44, 78, 66))
        d.line([204, yy, 234, yy], fill=(44, 78, 66))
    d.rectangle([52, 214, 204, 224], fill=(214, 204, 182))
    img.save(path)


def gen_road(path):
    img = Image.new('RGB', (256, 256), (66, 67, 72))
    d = ImageDraw.Draw(img)
    rng = random.Random(42)
    for _ in range(7000):
        x, y = rng.randint(0, 255), rng.randint(0, 255)
        v = rng.randint(48, 88)
        d.point((x, y), fill=(v, v, v + 4))
    for cx in (64, 192):
        d.rectangle([cx - 15, 0, cx + 15, 255], fill=(58, 59, 64))
    for _ in range(14):
        x, y = rng.randint(0, 255), rng.randint(0, 255)
        d.line([x, y, x + rng.randint(-30, 30), y + rng.randint(10, 40)], fill=(40, 40, 44), width=1)
    d.rectangle([122, 0, 124, 255], fill=(232, 188, 62))
    d.rectangle([131, 0, 133, 255], fill=(232, 188, 62))
    d.rectangle([10, 0, 13, 255], fill=(206, 208, 214))
    d.rectangle([242, 0, 245, 255], fill=(206, 208, 214))
    for y0 in (0, 128):
        d.rectangle([62, y0, 66, y0 + 63], fill=(214, 216, 222))
        d.rectangle([190, y0, 194, y0 + 63], fill=(214, 216, 222))
    img.save(path)


def gen_sidewalk(path):
    img = Image.new('RGB', (128, 128), (178, 174, 168))
    d = ImageDraw.Draw(img)
    rng = random.Random(101)
    for x in range(0, 128, 32):
        for y in range(0, 128, 32):
            s = rng.randint(-10, 10)
            d.rectangle([x + 1, y + 1, x + 31, y + 31], fill=(178 + s, 174 + s, 168 + s))
    for _ in range(900):
        x, y = rng.randint(0, 127), rng.randint(0, 127)
        v = rng.randint(-20, 6)
        d.point((x, y), fill=(178 + v, 174 + v, 168 + v))
    img.save(path)


def gen_water(path):
    S = 256
    img = Image.new('RGB', (S, S), (16, 92, 128))
    d = ImageDraw.Draw(img)
    rng = random.Random(9)
    for _ in range(320):
        x, y, w = rng.randint(0, S), rng.randint(0, S), rng.randint(10, 40)
        b = rng.randint(0, 50)
        col = (30 + b, 128 + b, 166 + b)
        d.line([x, y, x + w, y], fill=col)
        d.line([x - S, y, x + w - S, y], fill=col)
    img.save(path)


def gen_sky(path):
    """Дневное небо: градиент, солнце и облака (без numpy)."""
    W, H = 1024, 256
    E0, E1 = -25.0, 90.0
    stops = [(-25, (0.74, 0.78, 0.84)), (0, (0.80, 0.82, 0.86)), (6, (0.76, 0.82, 0.92)), (22, (0.54, 0.72, 0.92)),
             (55, (0.32, 0.54, 0.86)), (90, (0.20, 0.40, 0.76))]
    sun_az, sun_e = 48.0, 41.0
    img = Image.new('RGB', (W, H))
    px = img.load()
    for y in range(H):
        e = E1 - (y + 0.5) / H * (E1 - E0)
        base = mix_stops(stops, e)
        cosE = math.cos(math.radians(max(-80.0, min(80.0, e))))
        near = abs(e - sun_e) < 46
        for x in range(W):
            r, g, b = base
            if near:
                daz = (((x + 0.5) / W * 360.0 - sun_az + 180.0) % 360.0) - 180.0
                if abs(daz) < 90:
                    dd = math.hypot(daz * cosE, e - sun_e)
                    if dd < 46:
                        gl = (1.0 - dd / 46.0) ** 2.2 * 0.6
                        r += max(0.0, 1.0 - r) * gl
                        g += max(0.0, 0.96 - g) * gl
                        b += max(0.0, 0.82 - b) * gl
                    if dd < 2.4:
                        r, g, b = 1.0, 0.98, 0.90
            px[x, y] = (cc(r * 255), cc(g * 255), cc(b * 255))
    half = Image.new('L', (W // 2, H), 0)
    wts = [(4, 2), (8, 4), (16, 7), (32, 12)]
    acc = None
    for (w, h) in wts:
        n = Image.effect_noise((w, h), 80).resize((W // 2, H), Image.BICUBIC)
        acc = n if acc is None else Image.blend(acc, n, 0.30)
    half = acc
    full = Image.new('L', (W, H))
    full.paste(half, (0, 0))
    full.paste(half.transpose(Image.FLIP_LEFT_RIGHT), (W // 2, 0))
    mask = full.point(lambda v: cc((v - 126) * 3.2))
    vg = Image.new('L', (W, H))
    vd = ImageDraw.Draw(vg)
    for y in range(H):
        e = E1 - (y + 0.5) / H * (E1 - E0)
        k = max(0.0, min(1.0, (e - 4) / 12.0)) * max(0.0, min(1.0, (72 - e) / 22.0))
        vd.line([0, y, W, y], fill=cc(255 * k))
    mask = ImageChops.multiply(mask, vg)
    img = Image.composite(Image.new('RGB', (W, H), (250, 248, 244)), img, mask)
    img.save(path)


def synth_track(path, notes, bpm=112, bars=3, lead='saw', seed=1):
    sr = 22050
    step = 60.0 / bpm / 2.0
    n_step = int(sr * step)
    rng = random.Random(seed)
    tau = 2.0 * math.pi
    out = array('h')
    for _ in range(bars):
        for k, f in enumerate(notes):
            lead_f, bass_f = f * 2.0, f / 2.0
            for i in range(n_step):
                t = i / sr
                gate = min(1.0, t * 300.0) * min(1.0, (step - t) * 40.0)
                ph = (lead_f * t) % 1.0
                if lead == 'saw':
                    l = 2.0 * ph - 1.0
                elif lead == 'square':
                    l = 1.0 if ph < 0.5 else -1.0
                else:
                    l = math.sin(tau * lead_f * t)
                l *= 0.28 * math.exp(-t * 4.0)
                bph = (bass_f * t) % 1.0
                b = ((1.0 if bph < 0.5 else -1.0) * 0.45 + math.sin(tau * bass_f * t) * 0.55) * 0.32 * math.exp(-t * 1.2)
                v = (l + b) * gate
                if k % 2 == 0 and t < 0.22:
                    v += math.sin(tau * (50.0 * t + 6.0 * (1.0 - math.exp(-t * 25.0)))) * math.exp(-t * 18.0) * 0.7
                elif k % 2 == 1:
                    v += (rng.random() * 2.0 - 1.0) * math.exp(-t * 55.0) * 0.16
                out.append(int(max(-1.0, min(1.0, v)) * 30000))
    if sys.byteorder == 'big':
        out.byteswap()
    with wave.open(path, 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out.tobytes())


def gen_shot(path):
    sr = 22050
    rng = random.Random(3)
    out = array('h')
    for i in range(int(sr * 0.2)):
        t = i / sr
        v = (rng.random() * 2 - 1) * math.exp(-t * 26) * 0.8 + math.sin(2 * math.pi * 95 * t) * math.exp(-t * 18) * 0.5
        out.append(int(max(-1, min(1, v)) * 30000))
    if sys.byteorder == 'big':
        out.byteswap()
    with wave.open(path, 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out.tobytes())


def _save_wav(path, out, sr=22050):
    if sys.byteorder == 'big':
        out.byteswap()
    with wave.open(path, 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out.tobytes())


def gen_shot_v(path, dur, noise_k, tone_f, tone_k, gain, seed):
    """Вариант выстрела: длительность, затухание шума, низкий «бум», громкость."""
    sr = 22050
    rng = random.Random(seed)
    out = array('h')
    for i in range(int(sr * dur)):
        t = i / sr
        v = ((rng.random() * 2 - 1) * math.exp(-t * noise_k) * 0.8
             + math.sin(2 * math.pi * tone_f * t) * math.exp(-t * tone_k) * 0.5) * gain
        out.append(int(max(-1, min(1, v)) * 30000))
    _save_wav(path, out)


def gen_siren(path):
    """Американская сирена «wail»: тон плавно ползёт вверх-вниз, цикл зациклен без щелчка."""
    sr = 22050
    T = 3.2
    n = int(sr * T)
    tau = 2.0 * math.pi
    out = array('h')
    ph = 0.0
    for i in range(n):
        t = i / sr
        f = 620.0 + 780.0 * (0.5 - 0.5 * math.cos(tau * t / T))
        ph += tau * f / sr
        v = math.sin(ph) + 0.40 * math.sin(2 * ph) + 0.22 * math.sin(3 * ph) + 0.10 * math.sin(5 * ph)
        v *= 0.42 * min(1.0, i / 330.0, (n - i) / 330.0)
        out.append(int(max(-1, min(1, v)) * 30000))
    _save_wav(path, out)


def gen_click(path):
    sr = 22050
    out = array('h')
    for i in range(int(sr * 0.06)):
        t = i / sr
        v = math.sin(2 * math.pi * 1400 * t) * math.exp(-t * 90) * 0.6
        out.append(int(max(-1, min(1, v)) * 30000))
    _save_wav(path, out)


def ensure_assets():
    jobs = [
        ('shot_smg.wav', lambda p: gen_shot_v(p, 0.09, 45, 140, 40, 0.75, 11)),
        ('shot_shotgun.wav', lambda p: gen_shot_v(p, 0.45, 11, 70, 9, 1.0, 12)),
        ('shot_rifle.wav', lambda p: gen_shot_v(p, 0.22, 28, 110, 22, 0.9, 13)),
        ('hit.wav', lambda p: gen_shot_v(p, 0.15, 30, 60, 20, 0.8, 14)),
        ('siren.wav', gen_siren), ('click.wav', gen_click),
        (BRICK_PATHS[0], lambda p: gen_brick(p, (120, 86, 64), 1)),
        (BRICK_PATHS[1], lambda p: gen_brick(p, (146, 72, 58), 2)),
        (BRICK_PATHS[2], lambda p: gen_brick(p, (160, 146, 122), 3, (226, 218, 196))),
        (STONE_PATH, gen_stone_office), (MANSION_PATH, gen_mansion_wall),
        (GLASS_PATHS[0], lambda p: gen_glass(p, (66, 112, 150), 4)),
        (GLASS_PATHS[1], lambda p: gen_glass(p, (52, 62, 78), 5)),
        (ROAD_PATH, gen_road), (WALK_PATH, gen_sidewalk), (WATER_PATH, gen_water),
        (SKY_PATH, gen_sky), ('shot.wav', gen_shot),
    ]
    for path, fn in jobs:
        if not os.path.exists(path):
            try:
                fn(path)
            except Exception as ex:
                print('Не удалось создать', path, ex)
    tracks = {
        'flash_fm.wav': ([110, 110, 130.81, 146.83, 164.81, 146.83, 130.81, 98], 118, 'saw'),
        'vice_wave.wav': ([82.41, 82.41, 98.00, 110.00, 123.47, 110.00, 98.00, 73.42], 100, 'square'),
        'ocean_lounge.wav': ([130.81, 164.81, 196.00, 246.94, 220.00, 196.00, 164.81, 146.83], 84, 'sine'),
        'neon_pulse.wav': ([146.83, 146.83, 174.61, 196.00, 220.00, 196.00, 174.61, 130.81], 128, 'saw'),
    }
    for i, (fname, (notes, bpm, lead)) in enumerate(tracks.items()):
        if not os.path.exists(fname):
            print('Генерация музыки:', fname)
            try:
                synth_track(fname, notes, bpm=bpm, lead=lead, seed=i + 1)
            except Exception as ex:
                print('Не удалось создать', fname, ex)


print('Подготовка ресурсов...')
ensure_assets()

# =====================================================================================
#  2. ПРИЛОЖЕНИЕ
# =====================================================================================
app = Ursina()
try:
    scene.setAntialias(AntialiasAttrib.MMultisample)
except Exception:
    pass
window.title = "Miami Vice — Города, острова, яхты и особняк"
window.borderless = False
window.fullscreen = False
window.fps_counter.enabled = True
window.color = Vec4(FOG_COLOR[0], FOG_COLOR[1], FOG_COLOR[2], 1.0)
try:
    Texture.default_filtering = 'mipmap'
except Exception:
    pass
camera.fov = 85
camera.clip_plane_near = 0.15
camera.clip_plane_far = 620
try:
    scene.fog_color = Vec4(FOG_COLOR[0], FOG_COLOR[1], FOG_COLOR[2], 1.0)
    scene.fog_density = (150, 580)
except Exception:
    pass

gs = {
    'money': 200, 'in_car': False, 'current_car': None,
    'mission_active': False, 'mission_reward': 0, 'shop_open': False, 'paused': False,
    'speed_boost': 1.0, 'has_neon_glasses': False, 'turbo': False,
    'wanted_level': 0, 'wanted_clear_timer': 0.0, 'radio_index': 0, 'camera_mode': 0,
    'net_role': 'solo', 'player_id': f"p_{random.randint(1000, 9999)}", 'started': False,
    'inside_house': False, 'interior': None, 'saved_outside_pos': Vec3(12.5, 2, -22), 'gps_index': 0,
    'handcuffed_timer': 0.0, 'shoot_cooldown': 0.0, 'story_index': 0, 'story_active': False,
    'net_send_timer': 0.0, 'swimming': False, 'hint_timer': 0.0, 'hit_cooldown': 0.0,
    'lobby_angle': 0.0, 'host_ip': '127.0.0.1', 'muzzle_timer': 0.0, 'cull_timer': 0.0,
    'weapon': 1, 'wheel_open': False, 'fire_prev': False,
    'hp': 100.0, 'hp_timer': 0.0, 'hurt_flash': 0.0, 'pvel': Vec3(0, 0, 0), 'prev_pos': None,
}
camera_mode_names = ["1-е лицо", "3-е лицо", "Сверху"]
SAVE_KEYS = ('money', 'story_index', 'speed_boost', 'has_neon_glasses', 'turbo')


def load_game():
    try:
        with open(SAVE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for k in SAVE_KEYS:
            if k in data:
                gs[k] = data[k]
    except Exception:
        pass


def save_game():
    try:
        with open(SAVE_PATH, 'w', encoding='utf-8') as f:
            json.dump({k: gs[k] for k in SAVE_KEYS}, f)
    except Exception:
        pass


load_game()

# =====================================================================================
#  3. КОНСТРУКТОР МЕШЕЙ: свет «запекается» в цвет вершин (тёплое солнце, холодная тень)
# =====================================================================================
_LX, _LY, _LZ = 0.55, 0.62, 0.55
_LL = math.sqrt(_LX * _LX + _LY * _LY + _LZ * _LZ)
LIGHT = (_LX / _LL, _LY / _LL, _LZ / _LL)
AMB = (0.60, 0.65, 0.78)
SUNC = (0.50, 0.42, 0.30)
SHADOW_DIR = (-0.707, -0.707)          # куда падают тени (от солнца)


def _dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


class MeshBuilder:
    MAX_VERTS = 60000

    def __init__(self):
        self.chunks = []
        self._reset()

    def _reset(self):
        self.v, self.t, self.uv, self.c = [], [], [], []

    def _flush(self):
        if self.v:
            self.chunks.append((self.v, self.t, self.uv, self.c))
        self._reset()

    def quad(self, p0, p1, p2, p3, col, uvs=None, center=None, lit=True, vm=None):
        if len(self.v) > self.MAX_VERTS:
            self._flush()
        a = col[3] if len(col) > 3 else 1.0
        if lit:
            ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            bx, by, bz = p3[0] - p0[0], p3[1] - p0[1], p3[2] - p0[2]
            nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            d = 0.0
            if ln > 1e-9:
                nx, ny, nz = nx / ln, ny / ln, nz / ln
                if center is not None:
                    fx = (p0[0] + p1[0] + p2[0] + p3[0]) / 4.0 - center[0]
                    fy = (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0 - center[1]
                    fz = (p0[2] + p1[2] + p2[2] + p3[2]) / 4.0 - center[2]
                    if nx * fx + ny * fy + nz * fz < 0:
                        nx, ny, nz = -nx, -ny, -nz
                elif ny < 0:
                    nx, ny, nz = -nx, -ny, -nz
                d = max(0.0, nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2])
            r = min(1.0, col[0] * (AMB[0] + SUNC[0] * d))
            g = min(1.0, col[1] * (AMB[1] + SUNC[1] * d))
            b = min(1.0, col[2] * (AMB[2] + SUNC[2] * d))
        else:
            r, g, b = col[0], col[1], col[2]
        cols = [(r, g, b, a)] * 4 if vm is None else [(r * m, g * m, b * m, a) for m in vm]
        i = len(self.v)
        self.v.extend((p0, p1, p2, p3))
        self.uv.extend(uvs if uvs else ((0, 0), (0, 0), (0, 0), (0, 0)))
        self.c.extend(cols)
        self.t.extend((i, i + 1, i + 2, i, i + 2, i + 3))

    def hexa(self, b, t, col, tex=None, bd=1.0, top=True, bottom=False, lit=True):
        pts = list(b) + list(t)
        c = (sum(p[0] for p in pts) / 8.0, sum(p[1] for p in pts) / 8.0, sum(p[2] for p in pts) / 8.0)
        vm = (bd, bd, 1.0, 1.0)
        for i in range(4):
            j = (i + 1) % 4
            p0, p1, p2, p3 = b[i], b[j], t[j], t[i]
            uvs = None
            if tex:
                w, h = _dist(p0, p1), _dist(p0, p3)
                uvs = ((0, 0), (w / tex[0], 0), (w / tex[0], h / tex[1]), (0, h / tex[1]))
            self.quad(p0, p1, p2, p3, col, uvs, c, lit, vm)
        if top:
            uvs = None
            if tex:
                w, h = _dist(t[0], t[1]), _dist(t[1], t[2])
                uvs = ((0, 0), (w / tex[0], 0), (w / tex[0], h / tex[1]), (0, h / tex[1]))
            self.quad(t[0], t[1], t[2], t[3], col, uvs, c, lit)
        if bottom:
            self.quad(b[0], b[1], b[2], b[3], col, None, c, lit)

    def box(self, cx, cy, cz, sx, sy, sz, col, **kw):
        x0, x1, y0, y1, z0, z1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2
        b = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]
        t = [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        self.hexa(b, t, col, **kw)

    def cyl(self, cx, cy, cz, r0, r1, length, col, axis='y', sides=8, cap0=False, cap1=True, lit=True):
        h = length / 2.0

        def ring(i, r, off):
            a = 2.0 * math.pi * i / sides
            ca, sa = math.cos(a) * r, math.sin(a) * r
            if axis == 'y':
                return (cx + ca, cy + off, cz + sa)
            if axis == 'x':
                return (cx + off, cy + ca, cz + sa)
            return (cx + ca, cy + sa, cz + off)

        c = (cx, cy, cz)
        for i in range(sides):
            self.quad(ring(i, r0, -h), ring(i + 1, r0, -h), ring(i + 1, r1, h), ring(i, r1, h), col, None, c, lit)
        if cap1 and r1 > 0:
            pc = ring(0, 0.0, h)
            for i in range(sides):
                self.quad(ring(i, r1, h), ring(i + 1, r1, h), pc, pc, col, None, c, lit)
        if cap0 and r0 > 0:
            pc = ring(0, 0.0, -h)
            for i in range(sides):
                self.quad(ring(i, r0, -h), ring(i + 1, r0, -h), pc, pc, col, None, c, lit)

    def sphere(self, cx, cy, cz, r, col, seg=6, rings=3, sy=1.0, jitter=0.0, rng=None):
        pts = []
        for i in range(rings + 1):
            phi = math.pi * i / rings
            y, rr = cy + math.cos(phi) * r * sy, math.sin(phi) * r
            pts.append([(cx + math.cos(math.tau * j / seg) * rr, y, cz + math.sin(math.tau * j / seg) * rr) for j in range(seg)])
        for i in range(rings):
            for j in range(seg):
                k = 1.0 + (rng.uniform(-jitter, jitter) if (jitter and rng) else 0.0)
                c = (col[0] * k, col[1] * k, col[2] * k, 1.0)
                self.quad(pts[i][j], pts[i][(j + 1) % seg], pts[i + 1][(j + 1) % seg], pts[i + 1][j], c, None, (cx, cy, cz), True)

    def rect(self, x0, x1, z0, z1, y, col, uv=None, lit=False):
        p = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
        uvs = [uv(q[0], q[2]) for q in p] if uv else None
        self.quad(p[0], p[1], p[2], p[3], col, uvs, None, lit)

    def poly(self, pts, y, col):
        """Плоский выпуклый многоугольник (для теней)."""
        for i in range(1, len(pts) - 1):
            a, b, c = pts[0], pts[i], pts[i + 1]
            self.quad((a[0], y, a[1]), (b[0], y, b[1]), (c[0], y, c[1]), (c[0], y, c[1]), col, None, None, False)

    def rect_grid(self, x0, x1, z0, z1, y, col, cell, jitter, rng):
        nx, nz = max(1, int((x1 - x0) / cell)), max(1, int((z1 - z0) / cell))
        dx, dz = (x1 - x0) / nx, (z1 - z0) / nz
        for i in range(nx):
            for j in range(nz):
                k = 1.0 + rng.uniform(-jitter, jitter)
                self.rect(x0 + i * dx, x0 + (i + 1) * dx, z0 + j * dz, z0 + (j + 1) * dz, y, (col[0] * k, col[1] * k, col[2] * k, 1.0))

    def build_all(self, keep=False):
        chunks = list(self.chunks)
        if self.v:
            chunks.append((self.v, self.t, self.uv, self.c))
        meshes = [Mesh(vertices=[Vec3(*p) for p in v], triangles=t, uvs=[Vec2(*u) for u in uv],
                       colors=[Vec4(*k) for k in c], static=True) for v, t, uv, c in chunks]
        if not keep:
            self.chunks = []
            self._reset()
        return meshes

    def build(self):
        """Каждый вызов даёт НОВУЮ Mesh (одну Mesh нельзя отдавать двум Entity!)."""
        m = self.build_all(keep=True)
        return m[0] if m else None


def hull2d(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


class Layer:
    """Слой статики, разбитый на чанки 160x160 м: Panda отсекает невидимые, мы отключаем далёкие."""
    CH = 160.0

    def __init__(self, texture=None, alpha=None):
        self.texture, self.alpha, self.cells = texture, alpha, {}

    def mb(self, x, z):
        k = (int(math.floor(x / self.CH)), int(math.floor(z / self.CH)))
        m = self.cells.get(k)
        if m is None:
            m = self.cells[k] = MeshBuilder()
        return m

    def finalize(self):
        out = []
        for (kx, kz), mb in self.cells.items():
            for m in mb.build_all():
                e = Entity(model=m, texture=self.texture, color=Vec4(1, 1, 1, 1), unlit=True)
                e.setTwoSided(True)
                if self.alpha is not None:
                    e.color = Vec4(0, 0, 0, self.alpha) if self.texture is None and self.alpha < 0.9 and getattr(self, 'dark', False) else Vec4(1, 1, 1, self.alpha)
                    e.setTransparency(TransparencyAttrib.M_alpha)
                    e.setDepthWrite(False)
                e.chunk_center = Vec3((kx + 0.5) * self.CH, 0, (kz + 0.5) * self.CH)
                out.append(e)
        self.cells = {}
        return out


def clampf(v, a, b):
    return a if v < a else b if v > b else v


def dxz(a, b):
    return math.hypot(a.x - b.x, a.z - b.z)

# =====================================================================================
#  4. МИР: суша, острова, вода
# =====================================================================================
world_col = Entity()          # корень коллизий: игрок проверяет только его


def add_collider(x, y, z, sx, sy, sz):
    return Entity(parent=world_col, model='cube', position=(x, y, z), scale=(sx, sy, sz), collider='box', visible=False)


# ---------- лёгкая коллизия мелких объектов (сетка 8x8 м вместо тысяч коллайдеров) ----------
OB_CELL = 8.0
obstacle_grid = {}


def _ob_add(ob, x0, x1, z0, z1):
    for i in range(int(math.floor(x0 / OB_CELL)), int(math.floor(x1 / OB_CELL)) + 1):
        for j in range(int(math.floor(z0 / OB_CELL)), int(math.floor(z1 / OB_CELL)) + 1):
            obstacle_grid.setdefault((i, j), []).append(ob)


def add_circle(x, z, r, top=3.0, bottom=-0.5):
    _ob_add(('c', x, z, r, 0.0, bottom, top), x - r, x + r, z - r, z + r)


def add_box_ob(x, z, sx, sz, top=3.0, bottom=-0.5):
    _ob_add(('b', x, z, sx / 2, sz / 2, bottom, top), x - sx / 2, x + sx / 2, z - sz / 2, z + sz / 2)


def circle_push(x, z, r, ox, oz, orad):
    """Сдвиг (dx, dz), который выводит круг (x, z, r) из круга (ox, oz, orad)."""
    dx, dz = x - ox, z - oz
    d = math.hypot(dx, dz)
    m = r + orad
    if d >= m:
        return 0.0, 0.0
    if d < 1e-6:
        return m, 0.0
    return dx / d * (m - d), dz / d * (m - d)


def obstacle_push(x, z, y, r, height=1.8):
    """Новая позиция круга после выталкивания из препятствий на высоте y..y+height."""
    ci, cj = int(math.floor(x / OB_CELL)), int(math.floor(z / OB_CELL))
    seen = set()
    for i in (ci - 1, ci, ci + 1):
        for j in (cj - 1, cj, cj + 1):
            for ob in obstacle_grid.get((i, j), ()):
                if ob in seen:
                    continue
                seen.add(ob)
                kind, ox, oz, a, b, bottom, top = ob
                if y >= top - 0.05 or y + height <= bottom:
                    continue
                if kind == 'c':
                    px, pz = circle_push(x, z, r, ox, oz, a)
                    x, z = x + px, z + pz
                    continue
                nx, nz = min(max(x, ox - a), ox + a), min(max(z, oz - b), oz + b)
                if nx == x and nz == z:                         # центр внутри бокса
                    ex, ez = a + r - abs(x - ox), b + r - abs(z - oz)
                    if ex < ez:
                        x += ex if x >= ox else -ex
                    else:
                        z += ez if z >= oz else -ez
                else:
                    px, pz = circle_push(x, z, r, nx, nz, 0.0)
                    x, z = x + px, z + pz
    return x, z


MAINLAND = (-330.0, 280.0, -330.0, 330.0)
MANSION_ISL = (355.0, 485.0, -300.0, -180.0)
PALM_ISL = (340.0, 460.0, 175.0, 285.0)
ROCK_ISL = (-475.0, -405.0, 85.0, 155.0)
LAND_RECTS = [MAINLAND, MANSION_ISL, PALM_ISL, ROCK_ISL]
PIERS = []                    # (x0, x1, z0, z1): настилы над водой, считаются «сушей»


def ground_y(x, z):
    """Высота дна/суши: 0 на суше и пирсах, затем пологий склон до -1.3 (вне суши - вода)."""
    best = -9.9
    for (x0, x1, z0, z1) in LAND_RECTS:
        d = max(x0 - x, 0.0, x - x1, z0 - z, z - z1)
        y = 0.0 if d <= 0.0 else -min(SKIRT_DEPTH, d / SKIRT * SKIRT_DEPTH)
        if y > best:
            best = y
    for (x0, x1, z0, z1) in PIERS:
        if x0 <= x <= x1 and z0 <= z <= z1:
            return 0.0
    return best


AVE_X = [-200, -100, 0, 100, 200]
ST_Z = [-200, -100, 0, 100, 200]
RNG = random.Random(1987)

L_GROUND, L_ROAD, L_WALK = Layer(), Layer(ROAD_PATH), Layer(WALK_PATH)
L_BRICK = [Layer(p) for p in BRICK_PATHS]
L_STONE = Layer(STONE_PATH)
L_GLASS = [Layer(p) for p in GLASS_PATHS]
L_MANS = Layer(MANSION_PATH)
L_DETAIL = Layer()
L_SHADOW = Layer(alpha=0.30)
L_FOAM = Layer(alpha=0.5)
ALL_LAYERS = [L_GROUND, L_ROAD, L_WALK, L_STONE, L_MANS, L_DETAIL, L_SHADOW, L_FOAM] + L_BRICK + L_GLASS

building_boxes = []           # (cx, cz, hw, hd, top) - для машин и пуль
enterable_doors = []          # (Vec3, ключ интерьера)


def lrect(layer, x0, x1, z0, z1, y, col, uv=None, lit=False, maxs=100.0):
    nx, nz = max(1, int(math.ceil((x1 - x0) / maxs))), max(1, int(math.ceil((z1 - z0) / maxs)))
    dx, dz = (x1 - x0) / nx, (z1 - z0) / nz
    for i in range(nx):
        for j in range(nz):
            a0, a1, b0, b1 = x0 + i * dx, x0 + (i + 1) * dx, z0 + j * dz, z0 + (j + 1) * dz
            layer.mb((a0 + a1) / 2, (b0 + b1) / 2).rect(a0, a1, b0, b1, y, col, uv, lit)


def lgrid(layer, x0, x1, z0, z1, y, col, cell, jitter):
    nx, nz = max(1, int((x1 - x0) / cell)), max(1, int((z1 - z0) / cell))
    dx, dz = (x1 - x0) / nx, (z1 - z0) / nz
    for i in range(nx):
        for j in range(nz):
            k = 1.0 + RNG.uniform(-jitter, jitter)
            a0, b0 = x0 + i * dx, z0 + j * dz
            layer.mb(a0 + dx / 2, b0 + dz / 2).rect(a0, a0 + dx, b0, b0 + dz, y, (col[0] * k, col[1] * k, col[2] * k, 1.0))


def add_shadow(pts, H):
    """Запечённая тень здания на земле: выпуклая оболочка контура и его сдвига вдоль света."""
    ln = min(H * 1.15, 32.0)
    sx, sz = SHADOW_DIR[0] * ln, SHADOW_DIR[1] * ln
    allp = list(pts) + [(p[0] + sx, p[1] + sz) for p in pts]
    h = hull2d(allp)
    if len(h) >= 3:
        cx, cz = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        L_SHADOW.mb(cx, cz).poly(h, 0.17, (0, 0, 0, 1.0))


def blob_shadow(x, z, r):
    pts = [(x + SHADOW_DIR[0] * r * 0.5 + math.cos(math.tau * i / 8) * r, z + SHADOW_DIR[1] * r * 0.5 + math.sin(math.tau * i / 8) * r) for i in range(8)]
    L_SHADOW.mb(x, z).poly(pts, 0.17, (0, 0, 0, 1.0))


def fbox(mb, anc, f, a, y, off, sa, sy, so, col, **kw):
    """Бокс в системе фасада: a - вдоль фасада, off - наружу от плоскости фасада."""
    tx, tz = -f[1], f[0]
    cx, cz = anc[0] + tx * a + f[0] * off, anc[1] + tz * a + f[1] * off
    sx, sz = (sa, so) if f[0] == 0 else (so, sa)
    mb.box(cx, y, cz, sx, sy, sz, col, **kw)


def fpt(anc, f, a, off):
    return (anc[0] + (-f[1]) * a + f[0] * off, anc[1] + f[0] * a + f[1] * off)


# ---------- деревья, пальмы, мелочи ----------
AUTUMN = [(0.62, 0.36, 0.12), (0.72, 0.46, 0.14), (0.50, 0.42, 0.14), (0.46, 0.50, 0.20), (0.34, 0.42, 0.15), (0.56, 0.30, 0.12)]


def add_tree(x, z, rng, big=1.0):
    D = L_DETAIL.mb(x, z)
    h = rng.uniform(5.2, 7.2) * big
    D.cyl(x, 1.9 * big, z, 0.30 * big, 0.18 * big, 3.8 * big, (0.36, 0.30, 0.24, 1.0), sides=6, cap1=False)
    D.box(x + 0.5 * big, h * 0.62, z, 0.12, h * 0.4, 0.12, (0.34, 0.28, 0.22, 1.0))
    base = rng.choice(AUTUMN)
    for _ in range(6):
        a, dd = rng.uniform(0, math.tau), rng.uniform(0.0, 1.5) * big
        r = rng.uniform(1.4, 2.1) * big
        c = base if rng.random() < 0.7 else rng.choice(AUTUMN)
        D.sphere(x + math.cos(a) * dd, h + rng.uniform(-1.1, 1.0), z + math.sin(a) * dd, r, c, seg=6, rings=3, sy=0.85, jitter=0.12, rng=rng)
    blob_shadow(x, z, 3.2 * big)
    add_circle(x, z, 0.34 * big, 4.0)


def add_pine(x, z, rng):
    D = L_DETAIL.mb(x, z)
    h, k = rng.uniform(0.9, 1.45), rng.uniform(0.85, 1.15)
    D.cyl(x, 1.2 * h, z, 0.36, 0.26, 2.4 * h, (0.30, 0.20, 0.12, 1.0), sides=6, cap1=False)
    for i, (rad, y0, hh) in enumerate([(2.8, 1.5, 2.9), (2.2, 3.3, 2.7), (1.5, 5.0, 2.5)]):
        up = 1.0 + 0.14 * i
        D.cyl(x, (y0 + hh / 2) * h, z, rad * h, 0.0, hh * h, (0.07 * k * up, 0.30 * k * up, 0.13 * k * up, 1.0), sides=7, cap0=True, cap1=False)
    blob_shadow(x, z, 3.0)
    add_circle(x, z, 0.45, 5.0)


def add_palm(x, z, rng, big=True):
    D = L_DETAIL.mb(x, z)
    h = rng.uniform(5.6, 7.2) if big else rng.uniform(4.0, 5.0)
    lean = rng.uniform(-0.5, 0.5)
    ang = rng.uniform(0, math.tau)
    lx, lz = math.cos(ang) * lean, math.sin(ang) * lean
    segs = 3
    for k in range(segs):
        f0, f1 = k / segs, (k + 1) / segs
        mid = (f0 + f1) / 2
        D.cyl(x + lx * mid * mid * 2, h * mid, z + lz * mid * mid * 2, 0.34 - 0.12 * f0, 0.34 - 0.12 * f1, h / segs + 0.05,
              (0.42 - 0.04 * k, 0.29 - 0.03 * k, 0.18, 1.0), sides=6, cap1=False)
    cx, cy, cz = x + lx * 2, h, z + lz * 2
    for i in range(9):
        a = math.tau * i / 9 + rng.uniform(-0.2, 0.2)
        d = (math.cos(a), math.sin(a))
        s = (-d[1], d[0])
        e1 = (cx + d[0] * 1.7, cy + 0.55, cz + d[1] * 1.7)
        e2 = (e1[0] + d[0] * 1.5, e1[1] - 1.15, e1[2] + d[1] * 1.5)
        g = rng.uniform(0.9, 1.15)
        c1, c2 = (0.12 * g, 0.55 * g, 0.22 * g, 1.0), (0.09 * g, 0.42 * g, 0.18 * g, 1.0)
        w0, w1 = 0.16, 0.5
        D.quad((cx - s[0] * w0, cy, cz - s[1] * w0), (cx + s[0] * w0, cy, cz + s[1] * w0),
               (e1[0] + s[0] * w1, e1[1], e1[2] + s[1] * w1), (e1[0] - s[0] * w1, e1[1], e1[2] - s[1] * w1), c1)
        D.quad((e1[0] - s[0] * w1, e1[1], e1[2] - s[1] * w1), (e1[0] + s[0] * w1, e1[1], e1[2] + s[1] * w1),
               (e2[0] + s[0] * 0.05, e2[1], e2[2] + s[1] * 0.05), (e2[0] - s[0] * 0.05, e2[1], e2[2] - s[1] * 0.05), c2)
    D.cyl(cx, cy - 0.2, cz, 0.2, 0.2, 0.3, (0.30, 0.20, 0.10, 1.0), sides=6)
    blob_shadow(x, z, 2.6)
    add_circle(x, z, 0.36, 5.0)


def add_umbrella(x, z, col, rng):
    add_circle(x, z, 0.12, 2.4)
    D = L_DETAIL.mb(x, z)
    D.cyl(x, 1.2, z, 0.05, 0.05, 2.4, (0.9, 0.9, 0.9, 1.0), sides=5, cap1=False)
    D.cyl(x, 2.55, z, 1.5, 0.0, 0.7, col, sides=8, cap0=True, cap1=False)
    a = rng.uniform(0, math.tau)
    for sg in (1, -1):
        D.box(x + math.cos(a) * 2.2 * sg, 0.28, z + math.sin(a) * 2.2 * sg, 0.7, 0.5, 1.6, (0.95, 0.95, 0.98, 1.0))
        add_box_ob(x + math.cos(a) * 2.2 * sg, z + math.sin(a) * 2.2 * sg, 0.7, 1.6, 0.55)


def add_streetlamp(x, z, d):
    add_circle(x, z, 0.16, 7.0)
    D = L_DETAIL.mb(x, z)
    D.cyl(x, 3.6, z, 0.13, 0.09, 7.2, (0.16, 0.18, 0.20, 1.0), sides=6, cap1=False)
    D.box(x + d * 1.4, 7.1, z, 2.8, 0.12, 0.12, (0.16, 0.18, 0.20, 1.0))
    D.box(x + d * 2.7, 6.95, z, 0.9, 0.18, 0.4, (1.0, 0.92, 0.66, 1.0), lit=False)


def add_traffic_light(x, z, d):
    add_circle(x, z, 0.14, 5.0)
    D = L_DETAIL.mb(x, z)
    D.cyl(x, 2.4, z, 0.08, 0.08, 4.8, (0.14, 0.15, 0.17, 1.0), sides=5, cap1=False)
    D.box(x, 4.6, z, 0.28, 0.9, 0.28, (0.08, 0.08, 0.10, 1.0))
    for i, c in enumerate(((1.0, 0.15, 0.1), (1.0, 0.8, 0.1), (0.2, 1.0, 0.3))):
        D.box(x, 4.9 - i * 0.3, z + d * 0.15, 0.2, 0.2, 0.05, c + (1.0,), lit=False)


def add_hydrant(x, z):
    add_circle(x, z, 0.25, 0.9)
    D = L_DETAIL.mb(x, z)
    D.cyl(x, 0.45, z, 0.16, 0.16, 0.7, (0.80, 0.12, 0.10, 1.0), sides=6)
    D.box(x, 0.5, z, 0.45, 0.12, 0.12, (0.80, 0.12, 0.10, 1.0))


def add_bench(x, z, along_z=True):
    D = L_DETAIL.mb(x, z)
    sx, sz = (0.5, 1.8) if along_z else (1.8, 0.5)
    add_box_ob(x, z, sx, sz, 0.6)
    D.box(x, 0.5, z, sx, 0.08, sz, (0.45, 0.30, 0.18, 1.0))
    D.box(x, 0.2, z, sx * 0.9 if not along_z else 0.1, 0.4, sz * 0.9 if along_z else 0.1, (0.15, 0.15, 0.17, 1.0))


def add_bus_shelter(x, z, f):
    D = L_DETAIL.mb(x, z)
    anc = (x, z)
    fbox(D, anc, f, 0, 2.5, 0, 3.6, 0.12, 1.6, (0.20, 0.22, 0.26, 1.0))
    fbox(D, anc, f, 0, 1.2, -0.7, 3.6, 2.4, 0.06, (0.55, 0.78, 0.88, 1.0), lit=False)
    bx, bz = fpt(anc, f, 0, -0.7)                          # задняя стенка остановки
    add_box_ob(bx, bz, 3.6 if f[0] == 0 else 0.2, 0.2 if f[0] == 0 else 3.6, 2.5)
    for a in (-1.7, 1.7):
        px, pz = fpt(anc, f, a, 0.0)
        add_circle(px, pz, 0.1, 2.5)
        fbox(D, anc, f, a, 1.2, 0.0, 0.1, 2.4, 0.1, (0.20, 0.22, 0.26, 1.0))
    fbox(D, anc, f, 0, 0.5, -0.2, 2.8, 0.07, 0.4, (0.4, 0.3, 0.2, 1.0))


# =====================================================================================
#  5. ЗДАНИЯ
# =====================================================================================
def build_brownstone(anc, f, w, floors, var, rng, depth=16.0, enterable=False, shop=False):
    """Дом в стиле Бруклина: кирпич, цоколь, карниз, крыльцо, кондиционеры, пожарная лестница."""
    H = floors * 3.4
    W = L_BRICK[var].mb(anc[0], anc[1])
    D = L_DETAIL.mb(anc[0], anc[1])
    k = rng.uniform(0.92, 1.08)
    col = (k, k * 0.98, k * 0.96, 1.0)
    fbox(W, anc, f, 0, H / 2, -depth / 2, w, H, depth, col, tex=(3.0, 6.8), bd=0.72, top=False)
    fbox(D, anc, f, 0, 0.5, 0.07, w + 0.04, 1.0, 0.16, (0.62, 0.57, 0.48, 1.0))                    # цоколь
    fbox(D, anc, f, 0, H + 0.2, 0.28, w + 0.3, 0.46, 0.95, (0.30, 0.23, 0.18, 1.0))                 # карниз
    fbox(D, anc, f, 0, H + 0.06, -depth / 2, w, 0.12, depth, (0.22, 0.22, 0.24, 1.0))               # крыша
    fbox(D, anc, f, 0, H + 0.45, -0.2, w, 0.6, 0.35, (0.55, 0.40, 0.30, 1.0))                        # парапет
    da = -w / 2 + 1.5
    if shop:
        fbox(D, anc, f, 0, 1.75, 0.08, w - 1.2, 2.7, 0.12, (0.30, 0.72, 0.88, 1.0), lit=False)
        awc = rng.choice(NEON_COLS)
        fbox(D, anc, f, 0, 3.4, 0.9, w - 0.6, 0.16, 1.7, awc)
        fbox(D, anc, f, 0, 4.0, 0.12, w - 2.0, 0.6, 0.12, awc, lit=False)
    else:
        for i in range(3):                                                                           # крыльцо
            hh = (i + 1) * 0.33
            fbox(D, anc, f, da, hh / 2, 0.25 + (2 - i) * 0.5 + 0.25, 1.9, hh, 0.5, (0.66, 0.62, 0.55, 1.0))
        fbox(D, anc, f, da, 2.15, 0.04, 1.2, 2.3, 0.1, (0.30, 0.10, 0.08, 1.0))                      # дверь
        fbox(D, anc, f, da, 3.4, 0.08, 1.7, 0.25, 0.2, (0.80, 0.76, 0.66, 1.0))
        for a in (da - 0.95, da + 0.95):
            fbox(D, anc, f, a, 0.7, 1.4, 0.06, 1.0, 1.6, (0.10, 0.10, 0.12, 1.0))                    # перила
        if enterable:
            p = fpt(anc, f, da, 1.4)
            enterable_doors.append((Vec3(p[0], 1.3, p[1]), 'apartment'))
            fbox(D, anc, f, da, 2.15, 0.1, 1.0, 2.1, 0.06, (0.15, 0.95, 0.45, 1.0), lit=False)
    for _ in range(2):                                                                               # кондиционеры
        a = -w / 2 + 1.5 + 3 * rng.randint(0, int(w / 3) - 1)
        fbox(D, anc, f, a, 3.4 * rng.randint(1, floors - 1) + 0.9, 0.3, 0.7, 0.45, 0.6, (0.78, 0.78, 0.82, 1.0))
    if floors >= 4 and rng.random() < 0.35:                                                          # пожарная лестница
        a = w / 2 - 2.0
        for j in range(1, floors):
            y = 3.4 * j + 0.1
            fbox(D, anc, f, a, y, 0.6, 2.2, 0.08, 1.2, (0.12, 0.12, 0.14, 1.0))
            fbox(D, anc, f, a, y + 0.95, 1.2, 2.2, 0.05, 0.05, (0.12, 0.12, 0.14, 1.0))
            fbox(D, anc, f, a, y + 0.5, 1.2, 2.2, 0.05, 0.05, (0.12, 0.12, 0.14, 1.0))
            for sa in (-1.1, 1.1):
                fbox(D, anc, f, a + sa, y + 0.5, 0.6, 0.05, 0.05, 1.2, (0.12, 0.12, 0.14, 1.0))
        fbox(D, anc, f, a + 0.9, 1.7 + 3.4 * (floors - 1) / 2, 1.2, 0.06, 3.4 * (floors - 1) - 0.1, 0.06, (0.12, 0.12, 0.14, 1.0))
    if rng.random() < 0.3:                                                                           # водяной бак
        a = rng.uniform(-w / 4, w / 4)
        p = fpt(anc, f, a, -depth * 0.4)
        for sx in (-0.7, 0.7):
            for sz in (-0.7, 0.7):
                D.box(p[0] + sx, H + 2.2, p[1] + sz, 0.12, 2.2, 0.12, (0.18, 0.16, 0.14, 1.0))
        D.cyl(p[0], H + 4.3, p[1], 1.2, 1.2, 2.3, (0.42, 0.30, 0.20, 1.0), sides=8, cap0=True)
        D.cyl(p[0], H + 5.8, p[1], 1.3, 0.0, 0.8, (0.30, 0.22, 0.16, 1.0), sides=8, cap0=True, cap1=False)
    for k in range(int(w / 1.8)):                                                                    # кронштейны под карнизом
        fbox(D, anc, f, -w / 2 + 0.9 + k * 1.8, H - 0.25, 0.15, 0.3, 0.4, 0.3, (0.80, 0.74, 0.62, 1.0), top=False)
    if not shop:
        for sgn in (-1, 1):                                                                          # кусты у крыльца
            p = fpt(anc, f, da + sgn * 1.6, 1.3)
            D.sphere(p[0], 0.4, p[1], 0.55, (0.16, 0.40, 0.16), seg=5, rings=2, jitter=0.1, rng=rng)
        if rng.random() < 0.45:                                                                      # кованая ограда
            iron = (0.10, 0.10, 0.12, 1.0)
            for (a0, a1) in ((-w / 2, da - 1.4), (da + 1.4, w / 2)):
                if a1 - a0 > 0.8:
                    for yy in (0.95, 0.3):
                        fbox(D, anc, f, (a0 + a1) / 2, yy, 2.6, a1 - a0, 0.05, 0.05, iron)
                    a = a0 + 0.4
                    while a < a1:
                        fbox(D, anc, f, a, 0.62, 2.6, 0.04, 1.3, 0.04, iron, top=False)
                        a += 1.4
    pa, pb = fpt(anc, f, -w / 2, 0), fpt(anc, f, w / 2, 0)
    pc, pd = fpt(anc, f, w / 2, -depth), fpt(anc, f, -w / 2, -depth)
    add_shadow([pa, pb, pc, pd], H)
    return H


NEON_COLS = [(1.0, 0.15, 0.55, 1.0), (0.0, 0.92, 1.0, 1.0), (1.0, 0.48, 0.08, 1.0), (0.68, 0.25, 1.0, 1.0)]


def brooklyn_block(lx0, lx1, lz0, lz1, rng):
    D = 16.0
    sides = [((lx0, lz0), (1, 0), lx1 - lx0, (0, -1)), ((lx1, lz1), (-1, 0), lx1 - lx0, (0, 1)),
             ((lx0, lz1 - D), (0, -1), lz1 - lz0 - 2 * D, (-1, 0)), ((lx1, lz0 + D), (0, 1), lz1 - lz0 - 2 * D, (1, 0))]
    for (P0, t, L, f) in sides:
        pos, maxh = 0.0, 0.0
        while L - pos >= 9:
            w = rng.choice([9, 12, 12, 15])
            if pos + w > L:
                w = 9
            a = pos + w / 2
            anc = (P0[0] + t[0] * a, P0[1] + t[1] * a)
            fl = rng.choice([4, 4, 5, 5, 6, 3])
            H = build_brownstone(anc, f, w, fl, rng.choice([0, 0, 1, 2]), rng, D, enterable=rng.random() < 0.3, shop=rng.random() < 0.16)
            maxh = max(maxh, H)
            pos += w
        if pos > 0:
            cx = P0[0] + t[0] * pos / 2 - f[0] * D / 2
            cz = P0[1] + t[1] * pos / 2 - f[1] * D / 2
            sx, sz = (pos, D) if f[0] == 0 else (D, pos)
            top = maxh + 1.2
            add_collider(cx, top / 2, cz, sx, top, sz)
            building_boxes.append((cx, cz, sx / 2, sz / 2, top))
    cx0, cx1, cz0, cz1 = lx0 + D + 2, lx1 - D - 2, lz0 + D + 2, lz1 - D - 2          # двор
    if cx1 - cx0 > 6 and cz1 - cz0 > 6:
        lrect(L_GROUND, cx0, cx1, cz0, cz1, 0.15, (0.28, 0.40, 0.20, 1.0))
        for _ in range(int((cx1 - cx0) * (cz1 - cz0) / 400)):
            add_tree(rng.uniform(cx0 + 3, cx1 - 3), rng.uniform(cz0 + 3, cz1 - 3), rng, 0.9)


def midtown_building(cx, cz, w, d, floors, stone, rng):
    Hf = 3.0 if stone else 3.4
    H = floors * Hf
    layer = L_STONE if stone else L_BRICK[2]
    tex = (6.0, 6.0) if stone else (3.0, 6.8)
    W, D = layer.mb(cx, cz), L_DETAIL.mb(cx, cz)
    W.box(cx, H / 2, cz, w, H, d, (1.0, 0.98, 0.96, 1.0), tex=tex, bd=0.74, top=False)
    D.box(cx, 2.1, cz, w + 0.3, 4.2, d + 0.3, (0.40, 0.35, 0.30, 1.0))                              # цоколь
    for sg in (-1, 1):
        D.box(cx + sg * (w / 2 + 0.17), 2.2, cz, 0.08, 2.6, d * 0.85, (0.40, 0.78, 0.92, 1.0), lit=False)
        D.box(cx, 2.2, cz + sg * (d / 2 + 0.17), w * 0.85, 2.6, 0.08, (0.40, 0.78, 0.92, 1.0), lit=False)
    D.box(cx, H + 0.3, cz, w + 0.9, 0.7, d + 0.9, (0.34, 0.28, 0.22, 1.0))                          # карниз
    for j in range(4, floors, 4):                                                                   # межэтажные пояса
        D.box(cx, j * Hf, cz, w + 0.5, 0.28, d + 0.5, (0.72, 0.68, 0.60, 1.0))
    for sx in (-1, 1):                                                                              # угловые пилястры
        for sz in (-1, 1):
            D.box(cx + sx * w / 2, H / 2 + 2, cz + sz * d / 2, 0.8, H - 3.5, 0.8, (0.80, 0.76, 0.68, 1.0), top=False)
    if rng.random() < 0.55:                                                                         # мансарда как на референсе
        b = [(cx - w / 2 - 0.3, H + 0.65, cz - d / 2 - 0.3), (cx + w / 2 + 0.3, H + 0.65, cz - d / 2 - 0.3),
             (cx + w / 2 + 0.3, H + 0.65, cz + d / 2 + 0.3), (cx - w / 2 - 0.3, H + 0.65, cz + d / 2 + 0.3)]
        t = [(cx - w / 2 + 3, H + 5.5, cz - d / 2 + 3), (cx + w / 2 - 3, H + 5.5, cz - d / 2 + 3),
             (cx + w / 2 - 3, H + 5.5, cz + d / 2 - 3), (cx - w / 2 + 3, H + 5.5, cz + d / 2 - 3)]
        D.hexa(b, t, (0.30, 0.32, 0.36, 1.0))
        for k in range(int(w // 8)):
            x = cx - w / 2 + 4 + k * 8
            for sz in (-1, 1):
                D.box(x, H + 2.6, cz + sz * (d / 2 - 0.6), 1.8, 1.8, 0.6, (0.88, 0.84, 0.72, 1.0))
                D.box(x, H + 2.6, cz + sz * (d / 2 - 0.25), 1.2, 1.3, 0.12, (0.08, 0.12, 0.2, 1.0), lit=False)
        top = H + 5.5
    else:
        D.box(cx, H + 0.9, cz, w * 0.4, 1.4, d * 0.4, (0.42, 0.42, 0.46, 1.0))
        if rng.random() < 0.5:
            D.cyl(cx + w * 0.3, H + 3.0, cz + d * 0.2, 1.2, 1.2, 2.4, (0.40, 0.30, 0.22, 1.0), sides=8, cap0=True)
        top = H + 2.4
    add_shadow([(cx - w / 2, cz - d / 2), (cx + w / 2, cz - d / 2), (cx + w / 2, cz + d / 2), (cx - w / 2, cz + d / 2)], H)
    add_collider(cx, top / 2, cz, w, top, d)
    building_boxes.append((cx, cz, w / 2, d / 2, top))


def tower(cx, cz, w, d, H, style, rng):
    """Небоскрёб: стилобат из известняка + стеклянная башня (или ступенчатый арт-деко)."""
    gl = L_STONE if style == 2 else L_GLASS[style]
    Wp, Wt, D = L_STONE.mb(cx, cz), gl.mb(cx, cz), L_DETAIL.mb(cx, cz)
    PH = 12.0
    Wp.box(cx, PH / 2, cz, w + 2, PH, d + 2, (1.0, 0.98, 0.96, 1.0), tex=(6.0, 6.0), bd=0.7, top=False)
    D.box(cx, 1.9, cz, w + 2.4, 3.8, d + 2.4, (0.24, 0.22, 0.24, 1.0))
    for sg in (-1, 1):
        D.box(cx + sg * ((w + 2.4) / 2 + 0.04), 2.0, cz, 0.08, 2.6, (d + 2) * 0.8, (0.55, 0.78, 0.92, 1.0), lit=False)
        D.box(cx, 2.0, cz + sg * ((d + 2.4) / 2 + 0.04), (w + 2) * 0.8, 2.6, 0.08, (0.55, 0.78, 0.92, 1.0), lit=False)
    D.box(cx, PH + 0.3, cz, w + 2.8, 0.6, d + 2.8, (0.62, 0.58, 0.52, 1.0))
    for sx in (-3.0, 3.0):                                                                          # козырёк главного входа
        D.cyl(cx + sx, 2.4, cz - (d + 2.4) / 2 - 2.4, 0.22, 0.22, 4.8, (0.86, 0.84, 0.80, 1.0), sides=8, cap1=False)
    D.box(cx, 4.9, cz - (d + 2.4) / 2 - 1.3, 8.0, 0.3, 2.8, (0.20, 0.22, 0.26, 1.0))
    D.box(cx, 5.35, cz - (d + 2.4) / 2 - 1.3, 5.0, 0.5, 0.1, (0.3, 0.8, 1.0, 1.0), lit=False)
    D.box(cx, 0.1, cz - (d + 2.4) / 2 - 1.5, 7.0, 0.2, 3.0, (0.60, 0.58, 0.55, 1.0))
    tiers = [(H * 0.45, 0.92), (H * 0.30, 0.72), (H * 0.15, 0.52), (H * 0.10, 0.32)] if style == 2 else [(H * 0.7, 0.88), (H * 0.3, 0.64)]
    y0, s = PH + 0.6, 1.0
    for (h, sc) in tiers:
        Wt.box(cx, y0 + h / 2, cz, w * sc, h, d * sc, (1.0, 1.0, 1.0, 1.0), tex=(6.0, 6.0), bd=0.88, top=False)
        D.box(cx, y0 + h + 0.3, cz, w * sc + 0.8, 0.6, d * sc + 0.8, (0.58, 0.55, 0.50, 1.0))
        for sx in (-1, 1):
            for sz in (-1, 1):
                D.box(cx + sx * w * sc / 2, y0 + h / 2, cz + sz * d * sc / 2, 0.9, h, 0.9, (0.30, 0.32, 0.38, 1.0), top=False)
        y0 += h + 0.6
        s = sc
    D.box(cx, y0 + 0.6, cz, w * s * 0.5, 1.2, d * s * 0.5, (0.40, 0.40, 0.44, 1.0))
    D.cyl(cx, y0 + 6.0, cz, 0.15, 0.06, 10.0, (0.75, 0.75, 0.78, 1.0), sides=4, cap1=False)
    D.box(cx, y0 + 11.2, cz, 0.5, 0.5, 0.5, (1.0, 0.1, 0.1, 1.0), lit=False)
    add_shadow([(cx - w / 2, cz - d / 2), (cx + w / 2, cz - d / 2), (cx + w / 2, cz + d / 2), (cx - w / 2, cz + d / 2)], H)
    add_collider(cx, y0 / 2, cz, w + 2.4, y0, d + 2.4)
    building_boxes.append((cx, cz, (w + 2.4) / 2, (d + 2.4) / 2, y0))


def city_block_kind(ix, iz):
    if ix in (1, 2) and iz in (2, 3):
        return 'downtown'
    if (ix in (0, 3) and iz in (2, 3)) or (ix in (1, 2) and iz in (1, 4)):
        return 'midtown'
    if ix == 0 and iz == 4:
        return 'park'
    return 'brooklyn'


def build_city():
    rng = RNG
    xs = [(-200, -100), (-100, 0), (0, 100), (100, 200)]
    zs = [(-330, -200), (-200, -100), (-100, 0), (0, 100), (100, 200), (200, 330)]
    # ---- земля ----
    lgrid(L_GROUND, -215, 222, -330, 330, 0.0, (0.34, 0.34, 0.36), 22, 0.05)
    lgrid(L_GROUND, -330, -215, -330, 330, 0.0, (0.20, 0.36, 0.17), 22, 0.07)
    lgrid(L_GROUND, 222, 266, -330, 330, 0.004, (0.84, 0.74, 0.52), 22, 0.05)
    lrect(L_GROUND, 266, 280, -330, 330, 0.004, (0.64, 0.55, 0.40, 1.0))
    # ---- сплошной коллайдер земли под всем материком (раньше его не было на дорогах!) ----
    add_collider((MAINLAND[0] + MAINLAND[1]) / 2, -0.5, (MAINLAND[2] + MAINLAND[3]) / 2,
                 MAINLAND[1] - MAINLAND[0], 1.0, MAINLAND[3] - MAINLAND[2])
    # ---- дороги ----
    for xa in AVE_X:
        lrect(L_ROAD, xa - 10, xa + 10, -330, 330, 0.02, (1, 1, 1, 1), uv=lambda x, z, xa=xa: ((x - xa + 10) / 20.0, z / 12.0), lit=False)
    edges = [-215, -210, -190, -110, -90, -10, 10, 90, 110, 190, 210, 215]
    for zsr in ST_Z:
        for i in range(0, len(edges), 2):
            lrect(L_ROAD, edges[i], edges[i + 1], zsr - 10, zsr + 10, 0.02, (1, 1, 1, 1),
                  uv=lambda x, z, zsr=zsr: ((z - zsr + 10) / 20.0, x / 12.0), lit=False)
    for xa in AVE_X:
        for zsr in ST_Z:
            lrect(L_GROUND, xa - 10, xa + 10, zsr - 10, zsr + 10, 0.045, (0.27, 0.27, 0.30, 1.0))
            for sg in (-1, 1):                                                                       # зебры
                zc = zsr + sg * 13.0
                xx = xa - 9.0
                while xx < xa + 9.0:
                    L_GROUND.mb(xx, zc).rect(xx, xx + 0.7, zc - 1.6, zc + 1.6, 0.06, (0.92, 0.92, 0.94, 1.0))
                    xx += 1.4
                xc = xa + sg * 13.0
                zz = zsr - 9.0
                while zz < zsr + 9.0:
                    L_GROUND.mb(xc, zz).rect(xc - 1.6, xc + 1.6, zz, zz + 0.7, 0.06, (0.92, 0.92, 0.94, 1.0))
                    zz += 1.4
            for sx in (-1, 1):
                for sz in (-1, 1):
                    add_traffic_light(xa + sx * 11.8, zsr + sz * 11.8, -sz)
    # ---- кварталы ----
    for ix, (xa, xb) in enumerate(xs):
        for iz, (za, zb) in enumerate(zs):
            sx0, sx1 = xa + 10, xb - 10
            sz0 = -326 if iz == 0 else za + 10
            sz1 = 326 if iz == 5 else zb - 10
            cx, cz = (sx0 + sx1) / 2, (sz0 + sz1) / 2
            L_WALK.mb(cx, cz).box(cx, 0.07, cz, sx1 - sx0, 0.14, sz1 - sz0, (1, 1, 1, 1), tex=(4.0, 4.0), bd=0.9)
            add_collider(cx, 0.07, cz, sx1 - sx0, 0.14, sz1 - sz0)
            lx0, lx1 = xa + 15, xb - 15
            lz0 = -320 if iz == 0 else za + 15
            lz1 = 320 if iz == 5 else zb - 15
            if iz == 0:
                lz1 = -215
            if iz == 5:
                lz0 = 215
            kind = city_block_kind(ix, iz)
            if kind == 'brooklyn':
                brooklyn_block(lx0, lx1, lz0, lz1, rng)
            elif kind == 'midtown':
                for (px, pz) in ((0, 0), (1, 0), (0, 1), (1, 1)):
                    w, d = rng.choice([24, 30]), rng.choice([24, 30])
                    midtown_building(lx0 + w / 2 if px == 0 else lx1 - w / 2, lz0 + d / 2 if pz == 0 else lz1 - d / 2,
                                     w, d, rng.randint(8, 15), rng.random() < 0.6, rng)
                lrect(L_GROUND, lx0 + 31, lx1 - 31, lz0 + 31, lz1 - 31, 0.15, (0.32, 0.40, 0.24, 1.0)) if (lx1 - lx0) > 66 else None
            elif kind == 'downtown':
                for (px, pz) in ((0, 0), (1, 0), (0, 1), (1, 1)):
                    w, d = rng.choice([26, 30]), rng.choice([26, 30])
                    H = rng.uniform(70, 150)
                    style = 2 if (ix, iz, px, pz) == (1, 2, 1, 1) else rng.choice([0, 0, 1])
                    if style == 2:
                        H = 170
                    tower(lx0 + w / 2 + 1 if px == 0 else lx1 - w / 2 - 1, lz0 + d / 2 + 1 if pz == 0 else lz1 - d / 2 - 1, w, d, H, style, rng)
            else:                                                                                    # парк
                lrect(L_GROUND, lx0 - 4, lx1 + 4, lz0 - 4, lz1 + 4, 0.15, (0.22, 0.46, 0.18, 1.0))
                lrect(L_GROUND, lx0 + 28, lx1 - 28, lz0 + 25, lz1 - 25, 0.17, (0.14, 0.40, 0.54, 1.0))        # пруд
                for _ in range(46):
                    px, pz = rng.uniform(lx0, lx1), rng.uniform(lz0, lz1)
                    if not (lx0 + 24 < px < lx1 - 24 and lz0 + 21 < pz < lz1 - 21):
                        add_tree(px, pz, rng, 1.1)
                for k in range(6):
                    add_bench(lx0 + 8 + k * 9, lz0 + 6, False)
    # ---- уличная мебель ----
    for xa in AVE_X:
        for sg in (-1, 1):
            z = -318.0
            n = 0
            while z < 320:
                if all(abs(z - zsr) > 17 for zsr in ST_Z):
                    if n % 2 == 0:
                        add_streetlamp(xa + sg * 13.6, z, -sg)
                    elif rng.random() < 0.8:
                        add_tree(xa + sg * 11.8, z, rng, 0.85)
                    if rng.random() < 0.05:
                        add_hydrant(xa + sg * 14.2, z + 2)
                z += 16.0
                n += 1
    for zsr in ST_Z:
        for sg in (-1, 1):
            x = -205.0
            n = 0
            while x < 215:
                if all(abs(x - xa) > 17 for xa in AVE_X):
                    if n % 2 == 0:
                        add_streetlamp(x, zsr + sg * 13.6, 1)
                    elif rng.random() < 0.8:
                        add_tree(x, zsr + sg * 11.8, rng, 0.85)
                x += 16.0
                n += 1
    for (x, z, f) in ((12.8, 36, (-1, 0)), (-12.8, -64, (1, 0)), (87.2, 36, (-1, 0)), (-87.2, 66, (1, 0)), (112.8, -164, (-1, 0)), (-187.2, 130, (1, 0))):
        add_bus_shelter(x, z, f)
    # ---- набережная и пляж ----
    lrect(L_WALK, 215, 222, -330, 330, 0.12, (1, 1, 1, 1), uv=lambda x, z: (x / 4.0, z / 4.0))
    add_collider(218.5, 0.06, 0, 7.0, 0.12, 660)
    for z in range(-320, 321, 24):
        if not any(abs(z - zsr) < 14 for zsr in ST_Z):
            add_palm(218.5, z, rng)
    for _ in range(30):
        add_umbrella(rng.uniform(232, 262), rng.uniform(-310, 310), rng.choice(NEON_COLS)[:3] + (1.0,), rng)
    for _ in range(14):
        add_palm(rng.uniform(226, 240), rng.uniform(-310, 310), rng, big=False)
    D = L_DETAIL.mb(250, -45)
    D.box(250, 1.6, -45, 2.4, 3.2, 2.4, (0.95, 0.30, 0.35, 1.0))
    D.box(250, 3.5, -45, 3.4, 0.3, 3.4, (0.95, 0.95, 0.98, 1.0))
    D.box(250, 4.3, -45, 2.0, 1.4, 2.0, (0.95, 0.95, 0.98, 1.0))
    # ---- лес и домик ----
    for _ in range(110):
        for _t in range(10):
            x, z = rng.uniform(-326, -218), rng.uniform(-320, 320)
            if math.hypot(x + 260, z + 30) > 12:
                break
        if rng.random() < 0.7:
            add_pine(x, z, rng)
        else:
            add_tree(x, z, rng, 1.1)
        add_collider(x, 3, z, 0.9, 6, 0.9)
    cx, cz = -260, -30
    D = L_DETAIL.mb(cx, cz)
    D.box(cx, 1.5, cz, 7, 3, 5.4, (0.50, 0.34, 0.20, 1.0))
    D.hexa([(cx - 4.0, 3.0, cz - 3.2), (cx + 4.0, 3.0, cz - 3.2), (cx + 4.0, 3.0, cz + 3.2), (cx - 4.0, 3.0, cz + 3.2)],
           [(cx - 3.5, 4.4, cz), (cx + 3.5, 4.4, cz), (cx + 3.5, 4.4, cz), (cx - 3.5, 4.4, cz)], (0.34, 0.20, 0.16, 1.0))
    D.box(cx + 3.55, 1.1, cz, 0.12, 2.2, 1.2, (0.08, 0.05, 0.04, 1.0))
    D.box(cx + 3.55, 1.9, cz + 2.0, 0.12, 0.9, 0.9, (1.0, 0.8, 0.4, 1.0), lit=False)
    add_collider(cx, 1.5, cz, 7, 3, 5.4)
    add_box_ob(cx, cz, 7, 5.4, 3.0)
    add_circle(cx + 7, cz + 3, 0.6, 1.0)
    D.cyl(cx + 7, 0.3, cz + 3, 0.6, 0.4, 0.5, (0.35, 0.25, 0.18, 1.0), sides=6, cap1=False)
    D.cyl(cx + 7, 0.95, cz + 3, 0.5, 0.0, 1.0, (1.0, 0.55, 0.1, 1.0), sides=5, cap0=True, cap1=False, lit=False)
    # ---- киоск магазина ----
    D = L_DETAIL.mb(13.6, 27)
    D.box(13.6, 1.5, 27, 2.0, 3.0, 3.2, (0.14, 0.18, 0.26, 1.0))
    D.box(12.55, 1.7, 27, 0.1, 1.6, 2.6, (0.15, 0.95, 0.55, 1.0), lit=False)
    D.box(12.2, 3.2, 27, 1.6, 0.22, 3.6, (1.0, 0.2, 0.6, 1.0), lit=False)
    add_collider(13.6, 1.5, 27, 2.0, 3.0, 3.2)
    add_box_ob(13.6, 27, 2.0, 3.2, 3.0)


# =====================================================================================
#  6. ПИРСЫ, ОСТРОВА, ОСОБНЯК
# =====================================================================================
def build_pier(x0, x1, z, w=4.0):
    D = L_DETAIL.mb((x0 + x1) / 2, z)
    L = x1 - x0
    cx = (x0 + x1) / 2
    D.box(cx, 0.25, z, L, 0.2, w, (0.52, 0.38, 0.26, 1.0))
    k = x0 + 1
    while k < x1:
        D.cyl(k, -4.5, z - w / 2 + 0.1, 0.16, 0.16, 9.6, (0.30, 0.22, 0.16, 1.0), sides=5)
        D.cyl(k, -4.5, z + w / 2 - 0.1, 0.16, 0.16, 9.6, (0.30, 0.22, 0.16, 1.0), sides=5)
        k += 4
    add_collider(cx, 0.0, z, L, 0.7, w)
    PIERS.append((x0, x1, z - w / 2, z + w / 2))


def island_surface(rect, sand_w=10.0):
    x0, x1, z0, z1 = rect
    lgrid(L_GROUND, x0, x1, z0, z1, 0.0, (0.84, 0.74, 0.52), 20, 0.05)
    lgrid(L_GROUND, x0 + sand_w, x1 - sand_w, z0 + sand_w, z1 - sand_w, 0.006, (0.26, 0.48, 0.20), 20, 0.07)
    add_collider((x0 + x1) / 2, -0.5, (z0 + z1) / 2, x1 - x0, 1.0, z1 - z0)


def build_mansion_island():
    rng = random.Random(77)
    island_surface(MANSION_ISL)
    anc, f = (388.0, -240.0), (-1, 0)
    W, D = L_MANS.mb(*anc), L_DETAIL.mb(*anc)
    cream = (1.0, 0.98, 0.94, 1.0)
    fbox(W, anc, f, 0, 6, -15, 40, 12, 30, cream, tex=(4.0, 4.0), bd=0.8, top=False)
    for sg in (-1, 1):
        fbox(W, anc, f, sg * 29, 4.25, -11, 18, 8.5, 22, cream, tex=(4.0, 4.0), bd=0.8, top=False)
    fbox(D, anc, f, 0, 0.3, 0.1, 40.4, 0.6, 0.5, (0.78, 0.74, 0.66, 1.0))
    for sg in (-1, 1):
        fbox(D, anc, f, sg * 29, 0.3, 0.1, 18.4, 0.6, 0.5, (0.78, 0.74, 0.66, 1.0))
    fbox(D, anc, f, 0, 12.3, -0.2, 41, 0.6, 1.4, (0.86, 0.82, 0.74, 1.0))                            # карниз
    for sg in (-1, 1):
        fbox(D, anc, f, sg * 29, 8.8, -0.2, 19, 0.5, 1.2, (0.86, 0.82, 0.74, 1.0))
    # крыши
    for (a0, a1, off0, off1, y0, hh, ins) in ((-21, 21, 0.8, -30.8, 12.6, 5.0, 8.0), (-38.5, -19.5, 0.8, -22.8, 8.8, 3.5, 4.0), (19.5, 38.5, 0.8, -22.8, 8.8, 3.5, 4.0)):
        bp = [fpt(anc, f, a0, off0), fpt(anc, f, a1, off0), fpt(anc, f, a1, off1), fpt(anc, f, a0, off1)]
        tp = [fpt(anc, f, a0 + ins, off0 - ins), fpt(anc, f, a1 - ins, off0 - ins), fpt(anc, f, a1 - ins, off1 + ins), fpt(anc, f, a0 + ins, off1 + ins)]
        D.hexa([(p[0], y0, p[1]) for p in bp], [(p[0], y0 + hh, p[1]) for p in tp], (0.70, 0.34, 0.22, 1.0))
    for a in (-10, 12):
        p = fpt(anc, f, a, -18)
        D.box(p[0], 16.5, p[1], 1.6, 3.5, 1.6, (0.62, 0.40, 0.32, 1.0))
    # портик
    for k in range(6):
        a = -9 + k * 3.6
        p = fpt(anc, f, a, 3.5)
        D.cyl(p[0], 5.6, p[1], 0.58, 0.5, 11.0, (0.97, 0.95, 0.90, 1.0), sides=10, cap1=False)
        D.box(p[0], 11.3, p[1], 1.5, 0.4, 1.5, (0.90, 0.88, 0.82, 1.0))
    fbox(D, anc, f, 0, 11.75, 2.4, 23, 0.6, 7.2, (0.92, 0.90, 0.84, 1.0))
    bp = [fpt(anc, f, -11.5, 6.0), fpt(anc, f, 11.5, 6.0), fpt(anc, f, 11.5, -1.2), fpt(anc, f, -11.5, -1.2)]
    tp = [fpt(anc, f, -11.5, 2.7), fpt(anc, f, 11.5, 2.7), fpt(anc, f, 11.5, 2.1), fpt(anc, f, -11.5, 2.1)]
    D.hexa([(p[0], 12.05, p[1]) for p in bp], [(p[0], 14.6, p[1]) for p in tp], (0.94, 0.92, 0.86, 1.0))
    for i in range(6):
        hh = (i + 1) * 0.22
        fbox(D, anc, f, 0, hh / 2, 3.0 + (5 - i) * 0.8, 15, hh, 0.8, (0.88, 0.86, 0.80, 1.0))
    fbox(D, anc, f, 0, 2.3, 0.04, 2.6, 4.2, 0.18, (0.20, 0.12, 0.08, 1.0))
    fbox(D, anc, f, 0, 2.3, 0.14, 2.9, 4.5, 0.08, (0.90, 0.86, 0.78, 1.0))
    fbox(D, anc, f, 0, 7.3, 2.6, 8, 0.3, 3.0, (0.92, 0.90, 0.84, 1.0))                                # балкон
    for a in range(-4, 5):
        fbox(D, anc, f, a, 7.9, 4.0, 0.12, 0.9, 0.12, (0.92, 0.90, 0.84, 1.0))
    fbox(D, anc, f, 0, 8.4, 4.0, 8, 0.12, 0.14, (0.92, 0.90, 0.84, 1.0))
    # подъездная дорога, фонтан, живая изгородь, пальмы
    lrect(L_GROUND, 357, 384, -243, -237, 0.02, (0.70, 0.68, 0.64, 1.0))
    lrect(L_GROUND, 364, 380, -250, -230, 0.02, (0.70, 0.68, 0.64, 1.0))
    D = L_DETAIL.mb(372, -240)
    D.cyl(372, 0.4, -240, 4.0, 4.0, 0.8, (0.82, 0.80, 0.76, 1.0), sides=12, cap0=True)
    D.cyl(372, 0.82, -240, 3.5, 3.5, 0.1, (0.20, 0.55, 0.72, 1.0), sides=12, cap0=True, lit=False)
    D.cyl(372, 1.6, -240, 0.5, 0.3, 2.2, (0.86, 0.84, 0.80, 1.0), sides=8)
    D.cyl(372, 2.9, -240, 1.4, 0.4, 0.4, (0.86, 0.84, 0.80, 1.0), sides=10, cap0=True)
    for z in (-274, -206):
        D.box(372, 0.6, z, 30, 1.2, 1.4, (0.12, 0.34, 0.14, 1.0))
    for _ in range(14):
        add_palm(rng.uniform(362, 478), rng.choice([rng.uniform(-296, -272), rng.uniform(-208, -184)]), rng)
    # бассейн и терраса за домом
    lrect(L_GROUND, 420, 452, -258, -222, 0.03, (0.88, 0.86, 0.80, 1.0))
    lrect(L_GROUND, 424, 448, -254, -226, 0.05, (0.20, 0.72, 0.86, 1.0))
    D = L_DETAIL.mb(436, -240)
    for k in range(3):
        D.box(430 + k * 2.6, 0.3, -258.6, 1.0, 0.5, 2.0, (0.95, 0.95, 0.98, 1.0))
    # гараж-сарай и вертолётная площадка
    D.box(430, 2.0, -204, 14, 4.0, 10, (0.94, 0.92, 0.86, 1.0))
    D.box(422.5, 1.5, -204, 0.1, 3.0, 8, (0.30, 0.32, 0.36, 1.0))
    add_collider(430, 2.0, -204, 14, 4.0, 10)
    add_box_ob(430, -204, 14, 10, 4.0)
    add_circle(372, -240, 4.0, 0.9)
    for _hz in (-274, -206):
        add_box_ob(372, _hz, 30, 1.4, 1.2)
    lrect(L_GROUND, 436, 462, -292, -270, 0.03, (0.45, 0.46, 0.48, 1.0))
    D.cyl(449, 0.05, -281, 8.5, 8.5, 0.1, (0.95, 0.85, 0.15, 1.0), sides=16, cap0=True)
    add_collider(403, 7, -240, 30, 14, 40)
    add_collider(388 + 11 * 1 - 28 * 0 + 8, 5, -240, 22, 10, 80)
    building_boxes.append((403, -240, 15, 20, 14))
    add_shadow([(388, -260), (418, -260), (418, -220), (388, -220)], 14)
    enterable_doors.append((Vec3(385.5, 1.3, -240), 'mansion'))
    build_pier(332, 356, -240)


def build_palm_island():
    rng = random.Random(55)
    island_surface(PALM_ISL)
    D = L_DETAIL.mb(400, 230)
    D.box(405, 2.2, 232, 22, 4.4, 12, (0.96, 0.94, 0.90, 1.0))
    D.box(405, 4.6, 232, 24, 0.4, 14, (0.30, 0.34, 0.40, 1.0))
    D.box(394.0, 2.0, 225.9, 8, 3.0, 0.1, (0.40, 0.78, 0.92, 1.0), lit=False)
    D.box(405, 1.5, 225.9, 14, 2.4, 0.1, (0.40, 0.78, 0.92, 1.0), lit=False)
    D.cyl(395, 1.6, 245, 4.0, 0.0, 3.2, (0.78, 0.62, 0.30, 1.0), sides=10, cap0=True, cap1=False)
    D.cyl(395, 0.9, 245, 0.2, 0.2, 1.8, (0.45, 0.32, 0.20, 1.0), sides=5)
    add_collider(405, 2.2, 232, 22, 4.4, 12)
    add_box_ob(405, 232, 22, 12, 4.4)
    add_circle(395, 245, 0.25, 2.0)
    add_shadow([(394, 226), (416, 226), (416, 238), (394, 238)], 5)
    lrect(L_GROUND, 430, 452, 240, 266, 0.03, (0.45, 0.46, 0.48, 1.0))
    D.cyl(441, 0.05, 253, 8.0, 8.0, 0.1, (0.95, 0.85, 0.15, 1.0), sides=16, cap0=True)
    for _ in range(26):
        add_palm(rng.uniform(346, 454), rng.uniform(181, 279), rng, big=rng.random() < 0.6)
    for _ in range(12):
        add_umbrella(rng.uniform(348, 380), rng.uniform(190, 270), rng.choice(NEON_COLS)[:3] + (1.0,), rng)
    build_pier(316, 341, 230)
    build_pier(316, 341, 200)


def build_rock_island():
    rng = random.Random(33)
    island_surface(ROCK_ISL, 8.0)
    D = L_DETAIL.mb(-440, 120)
    for _ in range(14):
        rx, rz, rr = rng.uniform(-470, -410), rng.uniform(90, 150), rng.uniform(1.2, 2.6)
        D.sphere(rx, 0.6, rz, rr, (0.50, 0.48, 0.46), seg=6, rings=3, sy=0.7, jitter=0.1, rng=rng)
        add_circle(rx, rz, rr * 0.85, 0.6 + rr * 0.7)
    for i in range(6):
        c = (0.9, 0.12, 0.12, 1.0) if i % 2 == 0 else (0.96, 0.96, 0.98, 1.0)
        D.cyl(-440, 2.4 + i * 4.4, 120, 3.3 - i * 0.28, 3.3 - i * 0.28 - 0.28, 4.4, c, sides=10, cap1=False)
    D.cyl(-440, 28.0, 120, 2.6, 2.6, 2.4, (0.95, 0.9, 0.5, 1.0), sides=10, lit=False)
    D.cyl(-440, 30.2, 120, 3.2, 0.0, 2.0, (0.25, 0.25, 0.28, 1.0), sides=10, cap0=True, cap1=False)
    D.cyl(-440, 26.7, 120, 5.3, 5.3, 0.3, (0.20, 0.20, 0.24, 1.0), sides=10, cap0=True)
    add_collider(-440, 13, 120, 6.6, 26, 6.6)          # ниже галереи, чтобы не мешать ходить наверху
    add_box_ob(-440, 120, 6.6, 6.6, 26.0)
    iron = (0.12, 0.12, 0.15, 1.0)
    for i in range(24):                                  # перила смотровой площадки
        a0, a1 = math.tau * i / 24, math.tau * (i + 1) / 24
        p0 = (-440 + math.cos(a0) * 5.15, 120 + math.sin(a0) * 5.15)
        p1 = (-440 + math.cos(a1) * 5.15, 120 + math.sin(a1) * 5.15)
        D.box(p0[0], 27.4, p0[1], 0.1, 1.1, 0.1, iron)
        for yy in (27.95, 27.45):
            D.quad((p0[0], yy, p0[1]), (p1[0], yy, p1[1]), (p1[0], yy + 0.08, p1[1]), (p0[0], yy + 0.08, p0[1]), iron)
    D.box(-436.65, 1.25, 120, 0.2, 2.5, 1.4, (0.28, 0.14, 0.08, 1.0))                 # дверь
    D.box(-436.55, 2.65, 120, 0.2, 0.25, 1.8, (0.15, 0.95, 0.45, 1.0), lit=False)
    for k in range(1, 6):                                                            # окошки
        D.box(-440 + 3.35 - k * 0.28, 1.5 + k * 4.2, 120, 0.2, 0.9, 0.6, (1.0, 0.85, 0.45, 1.0), lit=False)
    for _ in range(9):
        add_pine(rng.uniform(-468, -412), rng.uniform(92, 148), rng)
    D.box(-425, 1.5, 128, 5, 3, 4, (0.84, 0.80, 0.72, 1.0))
    add_collider(-425, 1.5, 128, 5, 3, 4)
    add_box_ob(-425, 128, 5, 4, 3.0)
    build_pier(-406, -382, 105)


def build_water_edges():
    for (x0, x1, z0, z1) in LAND_RECTS:
        S, dp = SKIRT, SKIRT_DEPTH
        sand, vm = (0.74, 0.64, 0.46, 1.0), (1, 1, 0.5, 0.5)
        zz = z0
        while zz < z1:
            ze = min(zz + 100, z1)
            L_GROUND.mb(x1, (zz + ze) / 2).quad((x1, 0, zz), (x1, 0, ze), (x1 + S, -dp, ze), (x1 + S, -dp, zz), sand, None, None, False, vm)
            L_GROUND.mb(x0, (zz + ze) / 2).quad((x0, 0, ze), (x0, 0, zz), (x0 - S, -dp, zz), (x0 - S, -dp, ze), sand, None, None, False, vm)
            L_FOAM.mb(x1, (zz + ze) / 2).rect(x1 + 0.6, x1 + 2.4, zz, ze, -0.12, (1, 1, 1, 1))
            L_FOAM.mb(x0, (zz + ze) / 2).rect(x0 - 2.4, x0 - 0.6, zz, ze, -0.12, (1, 1, 1, 1))
            zz = ze
        xx = x0
        while xx < x1:
            xe = min(xx + 100, x1)
            L_GROUND.mb((xx + xe) / 2, z1).quad((xe, 0, z1), (xx, 0, z1), (xx, -dp, z1 + S), (xe, -dp, z1 + S), sand, None, None, False, vm)
            L_GROUND.mb((xx + xe) / 2, z0).quad((xx, 0, z0), (xe, 0, z0), (xe, -dp, z0 - S), (xx, -dp, z0 - S), sand, None, None, False, vm)
            L_FOAM.mb((xx + xe) / 2, z1).rect(xx, xe, z1 + 0.6, z1 + 2.4, -0.12, (1, 1, 1, 1))
            L_FOAM.mb((xx + xe) / 2, z0).rect(xx, xe, z0 - 2.4, z0 - 0.6, -0.12, (1, 1, 1, 1))
            xx = xe
        for (cx_, cz_, sx_, sz_) in ((x1, z1, 1, 1), (x0, z1, -1, 1), (x1, z0, 1, -1), (x0, z0, -1, -1)):
            L_GROUND.mb(cx_, cz_).quad((cx_, 0, cz_), (cx_ + sx_ * S, -dp, cz_), (cx_ + sx_ * S, -dp, cz_ + sz_ * S), (cx_, -dp, cz_ + sz_ * S), sand, None, None, False, (1, 0.5, 0.5, 0.5))


# =====================================================================================
#  7. ИНТЕРЬЕРЫ (в стороне от воды: x = 2500)
# =====================================================================================
INTERIORS = {}


class _IB:
    def __init__(self, c):
        self.c, self.mb = c, MeshBuilder()

    def b(self, dx, dy, dz, sx, sy, sz, col, coll=False, lit=True):
        self.mb.box(self.c[0] + dx, self.c[1] + dy, self.c[2] + dz, sx, sy, sz, col, lit=lit)
        if coll:
            add_collider(self.c[0] + dx, self.c[1] + dy, self.c[2] + dz, sx, sy, sz)

    def wall_x(self, x, z0, z1, gaps, col=(0.80, 0.74, 0.66, 1.0), h=5.5):
        cur = z0
        for (g0, g1) in sorted(gaps) + [(z1, z1)]:
            if g0 > cur:
                self.b(x, h / 2, (cur + g0) / 2, 0.4, h, g0 - cur, col, True)
            cur = g1

    def wall_z(self, z, x0, x1, gaps, col=(0.80, 0.74, 0.66, 1.0), h=5.5):
        cur = x0
        for (g0, g1) in sorted(gaps) + [(x1, x1)]:
            if g0 > cur:
                self.b((cur + g0) / 2, h / 2, z, g0 - cur, h, 0.4, col, True)
            cur = g1

    def finish(self):
        make = []
        for m in self.mb.build_all():
            e = Entity(model=m, color=Vec4(1, 1, 1, 1), unlit=True)
            e.setTwoSided(True)
            make.append(e)
        return make


def build_apartment(c):
    I = _IB(c)
    for k in range(16):
        sh = 0.95 + 0.1 * ((k * 7) % 5) / 4.0
        I.b(-7.5 + k, -0.04, 0, 0.96, 0.08, 16, (0.46 * sh, 0.29 * sh, 0.18 * sh, 1.0))
    I.b(0, 0.02, 0.5, 6.5, 0.04, 4.8, (0.60, 0.14, 0.38, 1.0))
    I.b(0, 5.1, 0, 16.4, 0.25, 16.4, (0.82, 0.80, 0.78, 1.0))
    for (x, z, sx, sz) in ((0, 8, 16, 0.4), (0, -8, 16, 0.4), (8, 0, 0.4, 16), (-8, 0, 0.4, 16)):
        I.b(x, 2.5, z, sx, 5, sz, (0.82, 0.74, 0.62, 1.0), True)
    I.b(-3.5, 0.45, 3.5, 3.4, 0.85, 1.2, (0.80, 0.20, 0.45, 1.0), True)
    I.b(-3.5, 1.05, 4.05, 3.4, 0.6, 0.3, (0.65, 0.15, 0.36, 1.0))
    I.b(-0.5, 0.42, 1.2, 1.8, 0.72, 1.1, (0.45, 0.30, 0.18, 1.0), True)
    I.b(5.8, 1.4, 4.5, 1.4, 2.8, 3.2, (0.34, 0.22, 0.15, 1.0), True)
    I.b(0, 3.2, 7.7, 4.5, 1.6, 0.1, (0.55, 0.78, 0.92, 1.0), lit=False)                                  # окно
    I.b(-6.5, 1.6, 0, 0.3, 1.6, 3.2, (0.02, 0.03, 0.05, 1.0))
    I.b(-6.3, 1.6, 0, 0.1, 1.4, 3.0, (0.25, 0.55, 0.95, 1.0), lit=False)
    I.b(3.2, 3.5, 6.0, 0.8, 0.5, 0.8, (1.0, 0.85, 0.5, 1.0), lit=False)
    exit_c = Vec3(c[0], c[1] + 1.2, c[2] - 6.5)
    I.b(0, 1.2, -7.6, 1.6, 2.4, 0.2, (0.15, 0.95, 0.45, 1.0), lit=False)
    I.b(0, -0.5, 0, 16, 1.0, 16, (0, 0, 0, 1), True, lit=False) if False else add_collider(c[0], c[1] - 0.5, c[2], 16, 1.0, 16)
    ents = I.finish()
    INTERIORS['apartment'] = {'exit': Vec3(c[0], c[1] + 1.2, c[2] - 6.8), 'spawn': Vec3(c[0], c[1] + 1.8, c[2] - 3.5), 'ents': ents}


def furnish_mansion(I, c):
    """Богатая отделка особняка: картины, камин, бар, люстры, окна со шторами, статуи, перила, мебель."""
    b = I.b
    rng = random.Random(5)
    gold, wood, cream = (0.80, 0.64, 0.22, 1.0), (0.34, 0.22, 0.14, 1.0), (0.95, 0.93, 0.88, 1.0)
    glow, red = (1.0, 0.92, 0.68, 1.0), (0.58, 0.10, 0.16, 1.0)
    pal = [(0.18, 0.36, 0.62), (0.70, 0.22, 0.22), (0.22, 0.55, 0.38), (0.85, 0.68, 0.25), (0.45, 0.25, 0.55)]

    def cyl(dx, dy, dz, r0, r1, h, col, sides=10, lit=True, cap0=False, cap1=True):
        I.mb.cyl(c[0] + dx, c[1] + dy, c[2] + dz, r0, r1, h, col, sides=sides, lit=lit, cap0=cap0, cap1=cap1)

    def sph(dx, dy, dz, r, col, seg=7, rings=4):
        I.mb.sphere(c[0] + dx, c[1] + dy, c[2] + dz, r, col, seg=seg, rings=rings)

    def painting(x, y, z, nx, nz, w, h):
        col = rng.choice(pal)
        fx, fz = (w + 0.3, 0.06) if nz else (0.06, w + 0.3)
        b(x + nx * 0.03, y, z + nz * 0.03, fx, h + 0.3, fz, gold)
        cx_, cz_ = (w, 0.08) if nz else (0.08, w)
        b(x + nx * 0.06, y, z + nz * 0.06, cx_, h, cz_, (col[0] * 0.9, col[1] * 0.9, col[2] * 0.9, 1.0), lit=False)
        for _ in range(3):
            a2 = rng.choice(pal)
            o, oy = rng.uniform(-w * 0.3, w * 0.3), rng.uniform(-h * 0.3, h * 0.3)
            ww, hh = rng.uniform(w * 0.15, w * 0.35), rng.uniform(h * 0.15, h * 0.35)
            sx_, sz_ = (ww, 0.09) if nz else (0.09, ww)
            px, pz = (o, 0) if nz else (0, o)
            b(x + px + nx * 0.07, y + oy, z + pz + nz * 0.07, sx_, hh, sz_, a2 + (1.0,), lit=False)

    def window(x, z, nx, nz, w, h, y=2.7):
        sx_, sz_ = (w, 0.06) if nz else (0.06, w)
        b(x, y, z, sx_ + (0.3 if nz else 0), h + 0.3, sz_ + (0 if nz else 0.3), cream)
        b(x + nx * 0.03, y, z + nz * 0.03, sx_, h, sz_, (0.62, 0.82, 0.96, 1.0), lit=False)
        b(x + nx * 0.04, y, z + nz * 0.04, 0.05 if nz else 0.08, h, 0.08 if nz else 0.05, cream)
        for sg in (-1, 1):
            ox, oz = (sg * (w / 2 + 0.35), 0) if nz else (0, sg * (w / 2 + 0.35))
            b(x + ox + nx * 0.2, y, z + oz + nz * 0.2, 0.5 if nz else 0.16, h + 0.5, 0.16 if nz else 0.5, red)

    # --- карнизы и плинтуса ---
    for (x, z, sx, sz) in ((0, 14.75, 40, 0.3), (0, -14.75, 40, 0.3), (19.75, 0, 0.3, 30), (-19.75, 0, 0.3, 30)):
        b(x, 5.35, z, sx, 0.25, sz, cream)
        b(x, 0.15, z, sx, 0.3, sz, cream)
    # --- наличники проёмов ---
    trim = (0.95, 0.93, 0.88, 1.0)
    for x in (-8, 8):
        for (g0, g1) in ((-10, -6), (6, 10)):
            b(x, 4.35, (g0 + g1) / 2, 0.5, 2.3, g1 - g0 + 0.4, trim)
            for zz in (g0, g1):
                b(x, 1.6, zz, 0.5, 3.2, 0.3, trim)
    b(0, 4.35, -15, 3.4, 2.3, 0.5, trim)
    for xx in (-1.5, 1.5):
        b(xx, 1.6, -15, 0.3, 3.2, 0.5, trim)
    for xx in (-0.72, 0.72):                                                                  # парадные двери
        b(xx, 1.6, -14.88, 1.4, 3.2, 0.12, (0.28, 0.16, 0.09, 1.0))
        b(xx - 0.15 * (1 if xx > 0 else -1) * -1, 1.6, -14.78, 0.07, 0.3, 0.07, gold)
    b(0, 3.3, -14.78, 3.0, 0.1, 0.05, (0.15, 0.95, 0.45, 1.0), lit=False)
    # --- картины ---
    for z in (-3.2, 0.0, 3.2):
        painting(-7.78, 2.8, z, 1, 0, 2.0, 1.6)
        painting(7.78, 2.8, z, -1, 0, 2.0, 1.6)
    painting(-5.5, 2.9, -14.78, 0, 1, 2.4, 1.8)
    painting(5.5, 2.9, -14.78, 0, 1, 2.4, 1.8)
    painting(-14, 2.8, 0.18, 0, 1, 3.0, 1.8)
    painting(14, 2.8, -0.18, 0, -1, 3.0, 1.8)
    painting(14, 2.8, 0.18, 0, 1, 3.0, 1.8)
    painting(-14, 2.9, -14.78, 0, 1, 2.6, 1.6)
    # --- окна со шторами ---
    window(14, -14.78, 0, 1, 3.0, 1.9)
    window(-14, 14.78, 0, -1, 3.0, 1.9)
    window(-19.78, -12, 1, 0, 2.4, 1.9)
    for zz in (5.6, 10.4):
        b(19.6, 2.6, zz, 0.14, 2.8, 0.5, red)
    # --- освещение ---
    for (x, z) in ((-14, -7.5), (-14, 7.5), (14, -7.5), (14, 7.5)):
        cyl(x, 5.3, z, 1.2, 1.2, 0.2, (1.0, 0.95, 0.8, 1.0), sides=12, lit=False, cap0=True)
    for z in (-9, 9):                                                                          # люстры холла
        cyl(0, 4.6, z, 0.9, 0.9, 0.15, glow, sides=12, lit=False, cap0=True)
        for k in range(6):
            a = math.tau * k / 6
            b(math.cos(a) * 0.9, 4.45, z + math.sin(a) * 0.9, 0.18, 0.3, 0.18, glow, lit=False)
        b(0, 5.2, z, 0.06, 1.2, 0.06, gold)
    for z in (-12.5, -4.5, 4.5, 12.5):                                                         # бра
        b(-7.7, 3.2, z, 0.15, 0.4, 0.2, glow, lit=False)
        b(7.7, 3.2, z, 0.15, 0.4, 0.2, glow, lit=False)
    for z in (-12, -4, 4, 12):                                                                 # балки потолка
        b(0, 5.55, z, 16, 0.25, 0.4, wood)
    # --- холл ---
    cyl(0, 0.035, -3, 3.3, 3.3, 0.03, gold, sides=24, cap0=True)
    cyl(0, 0.05, -3, 2.9, 2.9, 0.03, red, sides=24, cap0=True)
    cyl(0, 0.4, -3, 0.25, 0.25, 0.8, cream, sides=8)
    cyl(0, 0.82, -3, 1.0, 1.0, 0.08, (0.92, 0.92, 0.95, 1.0), sides=14, cap0=True)
    cyl(0, 1.0, -3, 0.12, 0.12, 0.3, (0.3, 0.5, 0.8, 1.0), sides=6)
    sph(0, 1.35, -3, 0.45, (0.88, 0.22, 0.42, 1.0))
    sph(0.25, 1.4, -3.1, 0.3, (1.0, 0.8, 0.2, 1.0))
    add_collider(c[0], c[1] + 0.55, c[2] - 3, 2.0, 1.1, 2.0)
    for sx in (-6.8, 6.8):                                                                     # статуи
        b(sx, 0.5, 13.2, 0.9, 1.0, 0.9, cream)
        cyl(sx, 1.7, 13.2, 0.3, 0.2, 1.4, (0.92, 0.92, 0.95, 1.0), sides=8)
        sph(sx, 2.55, 13.2, 0.22, (0.92, 0.92, 0.95, 1.0))
        add_collider(c[0] + sx, c[1] + 1.2, c[2] + 13.2, 0.9, 2.4, 0.9)
        cyl(sx * 1.05, 0.35, -12.8, 0.4, 0.3, 0.7, (0.70, 0.36, 0.24, 1.0), sides=8)       # кадки с растениями
        sph(sx * 1.05, 1.0, -12.8, 0.6, (0.16, 0.48, 0.20, 1.0))
        sph(sx * 1.05 + 0.2, 1.4, -12.7, 0.4, (0.20, 0.56, 0.24, 1.0))
    b(5.0, 0.35, -13.4, 2.4, 0.7, 0.9, (0.15, 0.25, 0.42, 1.0), True)                         # банкетка
    for k in range(10):                                                                        # ковёр и перила лестницы
        y0 = 0.15 + k * 0.3
        b(0, y0 + 0.16, 6.5 + k * 0.5, 2.2, 0.02, 1.0, red)
        for sx in (-3.05, 3.05):
            b(sx, y0 + 0.6, 6.5 + k * 0.5, 0.08, 1.0, 0.08, wood)
            b(sx, y0 + 1.1, 6.5 + k * 0.5 + 0.25, 0.1, 0.07, 0.55, gold)
    for i in range(10):                                                                        # балюстрада галереи
        for sg in (-1, 1):
            b(sg * (3.4 + i * 0.45), 3.85, 10.7, 0.06, 0.9, 0.06, cream)
    for sg in (-1, 1):
        b(sg * 5.7, 4.3, 10.7, 4.6, 0.08, 0.12, wood)
    # --- гостиная: камин, бар, кресла ---
    b(-8.6, 1.3, -3, 0.8, 2.6, 3.0, (0.55, 0.52, 0.50, 1.0), True)
    b(-8.18, 0.7, -3, 0.06, 1.2, 1.6, (0.04, 0.03, 0.03, 1.0), lit=False)
    b(-8.16, 0.45, -3, 0.06, 0.5, 1.0, (1.0, 0.5, 0.1, 1.0), lit=False)
    b(-8.3, 2.7, -3, 0.9, 0.12, 3.4, wood)
    b(-14, 0.55, -1.2, 4.4, 1.1, 0.7, wood, True)
    b(-14, 1.15, -1.2, 4.6, 0.08, 0.8, (0.10, 0.10, 0.12, 1.0))
    for k in range(3):
        cyl(-15.2 + k * 1.2, 0.45, -2.3, 0.25, 0.25, 0.1, (0.15, 0.15, 0.18, 1.0), sides=8, cap0=True)
        cyl(-15.2 + k * 1.2, 0.22, -2.3, 0.04, 0.04, 0.45, (0.7, 0.7, 0.75, 1.0), sides=5)
    for k in range(7):
        col = pal[k % 5]
        b(-17.5 + k * 0.7, 2.3, -0.28, 0.2, 0.5, 0.15, col + (1.0,), lit=False)
    b(-11, 0.4, -12, 1.2, 0.8, 1.2, (0.55, 0.20, 0.20, 1.0), True)
    b(-18.8, 0.4, -4.5, 0.6, 0.8, 0.6, wood)
    b(-18.8, 0.95, -4.5, 0.3, 0.35, 0.3, glow, lit=False)
    # --- библиотека ---
    b(-14, 0.02, 8, 5.0, 0.04, 4.5, (0.20, 0.30, 0.42, 1.0))
    b(-18.9, 1.5, 5.0, 0.15, 3.0, 0.5, (0.50, 0.36, 0.24, 1.0))
    b(-10.5, 0.4, 4, 0.9, 0.8, 0.9, (0.30, 0.20, 0.14, 1.0), True)
    # --- кухня ---
    b(19.4, 3.2, -9, 0.6, 1.0, 10, (0.84, 0.80, 0.72, 1.0))
    b(19.2, 2.7, -8, 0.8, 0.6, 1.4, (0.75, 0.77, 0.80, 1.0))
    b(14, 0.5, -14.2, 5, 1.0, 0.8, (0.86, 0.84, 0.80, 1.0), True)
    b(14, 1.02, -14.2, 5.1, 0.06, 0.9, (0.20, 0.20, 0.22, 1.0))
    for (x, z) in ((11.2, -3), (14.8, -3)):
        b(x, 0.3, z, 0.5, 0.6, 0.5, (0.36, 0.24, 0.16, 1.0))
    for x in (12, 16):
        cyl(x, 3.5, -8, 0.2, 0.2, 0.5, glow, sides=8, lit=False, cap0=True)
        b(x, 4.4, -8, 0.03, 1.4, 0.03, (0.1, 0.1, 0.1, 1.0))
    # --- спальня ---
    b(18.2, 0.95, 6.9, 0.5, 0.15, 1.2, (0.98, 0.98, 1.0, 1.0))
    b(18.2, 0.95, 9.1, 0.5, 0.15, 1.2, (0.98, 0.98, 1.0, 1.0))
    b(15.9, 0.84, 8, 2.3, 0.05, 4.3, red)
    b(13.8, 0.3, 8, 0.8, 0.6, 3.0, (0.15, 0.25, 0.42, 1.0), True)
    b(19.2, 0.55, 12.3, 0.8, 1.1, 2.4, wood, True)
    b(19.68, 2.4, 12.3, 0.06, 2.4, 1.6, (0.75, 0.85, 0.92, 1.0), lit=False)
    b(19.66, 2.4, 12.3, 0.05, 2.6, 1.8, gold)
    b(15, 0.4, 13.2, 1.2, 0.8, 1.0, (0.40, 0.22, 0.45, 1.0), True)


def build_mansion_interior(c):
    I = _IB(c)
    marble = [(0.92, 0.90, 0.86, 1.0), (0.30, 0.30, 0.34, 1.0)]
    for i in range(8):
        for j in range(15):
            I.b(-7 + i * 2, -0.03, -14 + j * 2, 2.0, 0.06, 2.0, marble[(i + j) % 2])
    for (x0, x1) in ((-20, -8), (8, 20)):
        for k in range(12):
            sh = 0.94 + 0.12 * ((k * 5) % 4) / 3.0
            I.b((x0 + x1) / 2, -0.03, -15 + k * 2.5 + 1.25, x1 - x0, 0.06, 2.5, (0.48 * sh, 0.30 * sh, 0.19 * sh, 1.0))
    I.b(0, 5.8, 0, 40.8, 0.3, 30.8, (0.94, 0.92, 0.88, 1.0))
    wc = (0.90, 0.86, 0.78, 1.0)
    I.wall_z(15, -20, 20, [], wc)
    I.wall_z(-15, -20, 20, [(-1.5, 1.5)], wc)
    I.wall_x(-20, -15, 15, [], wc)
    I.wall_x(20, -15, 15, [], wc)
    for x in (-8, 8):
        I.wall_x(x, -15, 15, [(-10, -6), (6, 10)], (0.84, 0.78, 0.70, 1.0))
    for (a, b) in ((-20, -8), (8, 20)):
        I.wall_z(0, a, b, [], (0.84, 0.78, 0.70, 1.0))
    I.b(0, 0.02, -2, 3.0, 0.04, 26, (0.70, 0.10, 0.14, 1.0))                                            # ковровая дорожка
    for sx in (-5.5, 5.5):
        for sz in (-8, 0, 8):
            I.mb.cyl(c[0] + sx, c[1] + 2.75, c[2] + sz, 0.45, 0.45, 5.5, (0.96, 0.94, 0.90, 1.0), sides=10, cap1=False)
            add_collider(c[0] + sx, c[1] + 2.75, c[2] + sz, 0.9, 5.5, 0.9)
    for k in range(10):                                                                                  # лестница
        I.b(0, 0.15 + k * 0.3, 6.5 + k * 0.5, 6.0, 0.3, 1.0, (0.88, 0.84, 0.78, 1.0))
    add_collider(c[0], c[1] + 1.5, c[2] + 9, 6, 3, 6)
    I.b(0, 3.2, 12.8, 16, 0.3, 4.4, (0.80, 0.70, 0.55, 1.0))
    I.b(0, 4.2, 14.9, 15.6, 1.2, 0.1, (0.55, 0.78, 0.92, 1.0), lit=False)
    I.b(0, 4.5, 0, 3.0, 0.15, 3.0, (1.0, 0.92, 0.65, 1.0), lit=False)                                    # люстра
    I.b(0, 5.2, 0, 0.1, 1.2, 0.1, (0.7, 0.6, 0.3, 1.0))
    I.b(-5.2, 0.55, -12, 2.2, 1.1, 1.5, (0.05, 0.05, 0.07, 1.0), True)                                  # рояль
    I.b(0, 0.5, -11, 1.4, 1.0, 1.4, (0.50, 0.38, 0.28, 1.0), True)
    # гостиная
    I.b(-17, 0.45, -10, 1.2, 0.9, 5.0, (0.20, 0.30, 0.55, 1.0), True)
    I.b(-14, 0.45, -13.5, 4.0, 0.9, 1.2, (0.20, 0.30, 0.55, 1.0), True)
    I.b(-13, 0.3, -9, 2.2, 0.6, 1.2, (0.40, 0.30, 0.22, 1.0), True)
    I.b(-19.7, 1.8, -7.5, 0.2, 1.6, 3.4, (0.02, 0.03, 0.05, 1.0))
    I.b(-19.55, 1.8, -7.5, 0.1, 1.4, 3.2, (0.30, 0.60, 0.95, 1.0), lit=False)
    I.b(-14, 0.02, -8, 5.0, 0.04, 4.0, (0.62, 0.18, 0.28, 1.0))
    # библиотека
    for k in range(5):
        I.b(-19.5, 1.6, 2.5 + k * 2.4, 0.8, 3.2, 2.2, (0.30, 0.20, 0.14, 1.0), True)
        for r in range(4):
            col = NEON_COLS[(k + r) % 4]
            I.b(-19.05, 0.7 + r * 0.7, 2.5 + k * 2.4, 0.1, 0.5, 1.8, (col[0] * 0.7, col[1] * 0.7, col[2] * 0.7, 1.0), lit=False)
    I.b(-14, 0.5, 9, 3.0, 1.0, 1.4, (0.36, 0.24, 0.16, 1.0), True)
    I.b(-14, 0.7, 11.2, 1.4, 1.4, 1.2, (0.40, 0.18, 0.14, 1.0), True)
    I.mb.sphere(c[0] - 17, c[1] + 1.3, c[2] + 6, 0.5, (0.2, 0.45, 0.75, 1.0), seg=8, rings=5)
    # кухня
    I.b(14, 0.5, -8, 4.4, 1.0, 1.6, (0.88, 0.88, 0.90, 1.0), True)
    for k in range(4):
        I.b(19.4, 1.0, -14 + k * 2.4, 1.0, 2.0, 2.2, (0.82, 0.78, 0.70, 1.0), True)
    I.b(19.4, 1.0, -3, 1.0, 2.0, 1.6, (0.78, 0.80, 0.84, 1.0), True)
    I.b(13, 0.5, -3, 2.6, 0.1, 1.4, (0.50, 0.38, 0.28, 1.0), True)
    for sz in (-4.2, -1.8):
        I.b(13, 0.3, sz, 0.5, 0.6, 0.5, (0.36, 0.24, 0.16, 1.0))
    # спальня
    I.b(16, 0.4, 8, 3.4, 0.8, 4.4, (0.92, 0.90, 0.94, 1.0), True)
    I.b(18.9, 1.0, 8, 0.4, 1.8, 4.4, (0.40, 0.28, 0.20, 1.0), True)
    for sz in (5, 11):
        I.b(18.5, 0.4, sz, 0.7, 0.8, 0.7, (0.40, 0.28, 0.20, 1.0), True)
        I.b(18.5, 1.0, sz, 0.3, 0.3, 0.3, (1.0, 0.88, 0.55, 1.0), lit=False)
    I.b(11, 1.4, 14, 2.8, 2.8, 1.2, (0.46, 0.32, 0.22, 1.0), True)
    I.b(13, 0.02, 8, 5.0, 0.04, 5.0, (0.20, 0.38, 0.50, 1.0))
    I.b(19.7, 2.6, 8, 0.1, 1.6, 4.0, (0.55, 0.78, 0.92, 1.0), lit=False)
    furnish_mansion(I, c)
    add_collider(c[0], c[1] - 0.5, c[2], 40, 1.0, 30)
    ents = I.finish()
    INTERIORS['mansion'] = {'exit': Vec3(c[0], c[1] + 1.2, c[2] - 13.6), 'spawn': Vec3(c[0], c[1] + 1.8, c[2] - 12.5), 'ents': ents}


# =====================================================================================
#  8. СБОРКА
# =====================================================================================

def build_street_props():
    """Мусорки, почтовые ящики, кадки, столбики, парковочные счётчики, люки, заплатки на асфальте."""
    rng = random.Random(404)
    for xa in AVE_X:
        for sg in (-1, 1):
            z = -312.0
            while z < 312:
                z += rng.uniform(7, 15)
                if any(abs(z - zs) < 18 for zs in ST_Z):
                    continue
                x = xa + sg * rng.uniform(10.8, 14.2)
                D = L_DETAIL.mb(x, z)
                r = rng.random()
                add_circle(x, z, 0.6 if 0.42 <= r < 0.58 else 0.28, 1.2)
                if r < 0.25:
                    D.cyl(x, 0.5, z, 0.26, 0.24, 0.9, (0.14, 0.30, 0.20, 1.0), sides=8, cap0=True)
                elif r < 0.42:
                    D.box(x, 0.6, z, 0.5, 1.1, 0.5, (0.12, 0.28, 0.62, 1.0))
                    D.box(x, 1.2, z, 0.52, 0.12, 0.52, (0.10, 0.22, 0.50, 1.0))
                elif r < 0.58:
                    D.box(x, 0.3, z, 1.2, 0.6, 1.2, (0.62, 0.58, 0.52, 1.0))
                    D.sphere(x, 0.85, z, 0.55, (0.20, 0.46, 0.20), seg=5, rings=2)
                elif r < 0.75:
                    D.cyl(x, 0.45, z, 0.09, 0.09, 0.9, (0.18, 0.18, 0.20, 1.0), sides=6)
                    D.cyl(x, 0.92, z, 0.09, 0.0, 0.1, (0.9, 0.8, 0.2, 1.0), sides=6, cap0=True, cap1=False)
                elif r < 0.88:
                    D.cyl(x, 0.6, z, 0.04, 0.04, 1.2, (0.4, 0.4, 0.44, 1.0), sides=4)
                    D.box(x, 1.3, z, 0.18, 0.3, 0.12, (0.2, 0.22, 0.26, 1.0))
                else:
                    D.box(x, 0.45, z, 0.45, 0.9, 0.4, (0.72, 0.12, 0.10, 1.0))
        for _ in range(26):                                                                         # люки
            z = rng.uniform(-310, 310)
            if any(abs(z - zs) < 14 for zs in ST_Z):
                continue
            x = xa + rng.choice([-1.8, 1.8])
            pts = [(x + math.cos(math.tau * i / 8) * 0.6, z + math.sin(math.tau * i / 8) * 0.6) for i in range(8)]
            L_GROUND.mb(x, z).poly(pts, 0.055, (0.10, 0.10, 0.12, 1.0))
        for _ in range(22):                                                                         # заплатки асфальта
            z = rng.uniform(-310, 310)
            if any(abs(z - zs) < 14 for zs in ST_Z):
                continue
            x = xa + rng.choice([-5.0, 5.0, -4.2, 4.2])
            L_GROUND.mb(x, z).rect(x - 0.8, x + 0.8, z - 1.6, z + 1.6, 0.052, (0.22, 0.22, 0.24, 1.0))


def add_tufts(x0, x1, z0, z1, n, rng, base=(0.20, 0.42, 0.16)):
    for _ in range(n):
        x, z = rng.uniform(x0, x1), rng.uniform(z0, z1)
        D = L_DETAIL.mb(x, z)
        k = rng.uniform(0.8, 1.25)
        col = (base[0] * k, base[1] * k, base[2] * k, 1.0)
        for i in range(3):
            a = math.pi * i / 3 + rng.uniform(0, 0.5)
            dx, dz = math.cos(a) * 0.22, math.sin(a) * 0.22
            h = rng.uniform(0.35, 0.65)
            D.quad((x - dx, 0.01, z - dz), (x + dx, 0.01, z + dz), (x + dx * 0.2, h, z + dz * 0.2), (x - dx * 0.2, h, z - dz * 0.2), col)
        if rng.random() < 0.18:
            D.sphere(x, 0.45, z, 0.1, rng.choice([(1.0, 0.9, 0.2), (0.95, 0.4, 0.6), (0.95, 0.95, 0.98)]), seg=4, rings=2)


def build_nature_details():
    rng = random.Random(909)
    add_tufts(-326, -218, -320, 320, 900, rng)
    add_tufts(-185, -115, 215, 285, 160, rng)
    add_tufts(-185, -115, 112, 130, 130, rng)
    for r in (MANSION_ISL, PALM_ISL, ROCK_ISL):
        add_tufts(r[0] + 12, r[1] - 12, r[2] + 12, r[3] - 12, 220, rng, (0.22, 0.46, 0.18))
    for _ in range(40):                                                                             # пляжные полотенца
        x, z = rng.uniform(228, 262), rng.uniform(-300, 300)
        c = rng.choice(NEON_COLS)
        L_DETAIL.mb(x, z).rect(x - 0.5, x + 0.5, z - 1.0, z + 1.0, 0.03, (c[0], c[1], c[2], 1.0))
    for _ in range(10):                                                                             # мячи, коряги
        x, z = rng.uniform(228, 262), rng.uniform(-300, 300)
        c = rng.choice(NEON_COLS)
        L_DETAIL.mb(x, z).sphere(x, 0.3, z, 0.3, (c[0], c[1], c[2], 1.0), seg=6, rings=3)
        L_DETAIL.mb(x + 4, z + 3).box(x + 4, 0.15, z + 3, 2.2, 0.25, 0.3, (0.45, 0.36, 0.26, 1.0))
    for _ in range(26):                                                                             # камни у берега
        x, z = rng.uniform(262, 272), rng.uniform(-320, 320)
        rr = rng.uniform(0.4, 1.0)
        L_DETAIL.mb(x, z).sphere(x, 0.2, z, rr, (0.50, 0.48, 0.46), seg=6, rings=3, sy=0.6, jitter=0.1, rng=rng)
        add_circle(x, z, rr * 0.85, 0.2 + rr * 0.6)
    for (x0, x1, z0, z1) in LAND_RECTS:                                                             # буи вдоль берегов
        for k in range(8):
            side = rng.choice([0, 1, 2, 3])
            if side == 0:
                x, z = x1 + rng.uniform(20, 40), rng.uniform(z0, z1)
            elif side == 1:
                x, z = x0 - rng.uniform(20, 40), rng.uniform(z0, z1)
            elif side == 2:
                x, z = rng.uniform(x0, x1), z1 + rng.uniform(20, 40)
            else:
                x, z = rng.uniform(x0, x1), z0 - rng.uniform(20, 40)
            if abs(x) > 505 or abs(z) > 445:
                continue
            D = L_DETAIL.mb(x, z)
            D.sphere(x, 0.0, z, 0.45, (0.95, 0.15, 0.12), seg=6, rings=3)
            D.cyl(x, 0.7, z, 0.08, 0.05, 0.9, (0.95, 0.95, 0.98, 1.0), sides=5)


print('Строим город...')
build_city()
build_mansion_island()
build_palm_island()
build_rock_island()
build_pier(262, 330, -60)
build_pier(262, 320, 60)
build_water_edges()
build_street_props()
build_nature_details()
build_apartment((2500.0, 0.0, 0.0))
build_mansion_interior((2500.0, 0.0, 300.0))
chunk_ents = []
for _l in ALL_LAYERS:
    chunk_ents += _l.finalize()
print('Статичных объектов:', len(chunk_ents), '| колизий:', len(world_col.children) if hasattr(world_col, 'children') else '?')

# карта-ограждение (невидимая стена по краям мира)
for (px, pz, sx, sz) in ((WORLD_X0, 0, 1.5, 930), (WORLD_X1, 0, 1.5, 930), (0, WORLD_Z0, 1050, 1.5), (0, WORLD_Z1, 1050, 1.5)):
    add_collider(px, 3, pz, sx, 6, sz)

# ---------- подводный мир ----------
SEA_MAX = -12.0


def shore_dist(x, z):
    return min(math.hypot(max(x0 - x, 0.0, x - x1), max(z0 - z, 0.0, z - z1)) for (x0, x1, z0, z1) in LAND_RECTS)


def seabed_y(x, z):
    """Высота дна: мелководье у берега, затем склон до глубины около 11 м с холмами."""
    d = shore_dist(x, z)
    if d <= SKIRT:
        return -SKIRT_DEPTH * d / SKIRT
    k = min(1.0, (d - SKIRT) / 34.0)
    bumps = math.sin(x * 0.07) * math.cos(z * 0.055) * 1.3 + math.sin((x + z) * 0.19) * 0.45
    return max(SEA_MAX, -SKIRT_DEPTH - k * 8.5 + bumps * k)


def _sea_col(x, z, y):
    k = 1.0 - min(1.0, -y / 14.0) * 0.55
    n = 1.0 + math.sin(x * 0.9 + math.sin(z * 0.31) * 3.0) * 0.07 + math.sin(z * 0.23) * 0.06      # рябь на песке
    return (0.80 * k * n, 0.72 * k * n, 0.50 * k * n + 0.08, 1.0)


L_SEA = Layer()


def build_seabed():
    rng = random.Random(2024)
    step = 8
    for ix in range(-600, 600, step):
        for iz in range(-536, 536, step):
            pts = [(ix, iz), (ix + step, iz), (ix + step, iz + step), (ix, iz + step)]
            if all(shore_dist(*p) == 0.0 for p in pts):
                continue
            v = [(px, seabed_y(px, pz) - 0.12, pz) for px, pz in pts]
            c = _sea_col(ix + 4, iz + 4, v[0][1])
            L_SEA.mb(ix, iz).quad(v[0], v[1], v[2], v[3], c, None, None, False)
    corals = [(0.95, 0.30, 0.45), (1.0, 0.55, 0.15), (0.70, 0.30, 0.90), (0.95, 0.85, 0.20), (0.15, 0.80, 0.75)]

    def spot(lo, hi):
        x0, x1, z0, z1 = rng.choice(LAND_RECTS)
        while True:
            x, z = rng.uniform(x0 - hi, x1 + hi), rng.uniform(z0 - hi, z1 + hi)
            if shore_dist(x, z) > lo and abs(x) < 505 and abs(z) < 445:
                return x, z, seabed_y(x, z) - 0.12

    for _ in range(420):                                                  # водоросли
        x, z, y = spot(9, 70)
        for _b in range(rng.randint(3, 6)):
            bx, bz = x + rng.uniform(-0.8, 0.8), z + rng.uniform(-0.8, 0.8)
            h = min(rng.uniform(0.8, 3.2), -y - 0.8)
            lean = rng.uniform(-0.5, 0.5)
            g = rng.uniform(0.7, 1.2)
            L_SEA.mb(x, z).quad((bx - 0.12, y, bz), (bx + 0.12, y, bz), (bx + lean + 0.03, y + h, bz + lean), (bx + lean - 0.03, y + h, bz + lean),
                                (0.10 * g, 0.50 * g, 0.22 * g, 1.0), None, None, False)
    for _ in range(300):                                                  # кораллы
        x, z, y = spot(10, 60)
        c = rng.choice(corals) + (1.0,)
        D = L_SEA.mb(x, z)
        if rng.random() < 0.5:
            for _b in range(rng.randint(3, 6)):
                bx, bz = x + rng.uniform(-0.6, 0.6), z + rng.uniform(-0.6, 0.6)
                h = rng.uniform(0.4, 1.3)
                D.cyl(bx, y + h / 2, bz, 0.13, 0.06, h, c, sides=5)
                D.sphere(bx, y + h, bz, 0.12, c, seg=5, rings=2)
        else:
            D.sphere(x, y + 0.25, z, rng.uniform(0.35, 0.8), c, seg=7, rings=3, sy=0.65, jitter=0.15, rng=rng)
    for _ in range(220):                                                  # подводные камни
        x, z, y = spot(10, 75)
        r = rng.uniform(0.5, 2.0)
        L_SEA.mb(x, z).sphere(x, y + r * 0.3, z, r, (0.36, 0.40, 0.40), seg=6, rings=3, sy=0.7, jitter=0.18, rng=rng)
        add_circle(x, z, r * 0.85, y + r * 0.9, y - 1.0)
    for _ in range(260):                                                  # морские звёзды и ракушки
        x, z, y = spot(8, 55)
        D = L_SEA.mb(x, z)
        if rng.random() < 0.55:
            c = rng.choice([(1.0, 0.45, 0.15, 1.0), (0.90, 0.20, 0.25, 1.0)])
            for i in range(5):
                a = math.tau * i / 5
                D.quad((x + math.cos(a - 1.0) * 0.12, y + 0.07, z + math.sin(a - 1.0) * 0.12),
                       (x + math.cos(a) * 0.45, y + 0.05, z + math.sin(a) * 0.45),
                       (x + math.cos(a + 1.0) * 0.12, y + 0.07, z + math.sin(a + 1.0) * 0.12), (x, y + 0.12, z), c, None, None, False)
        else:
            D.sphere(x, y + 0.08, z, 0.18, (0.95, 0.86, 0.80), seg=6, rings=2, sy=0.5)
    # затонувший корабль, сундук и античные колонны
    for (wx, wz) in ((315.0, -130.0), (-390.0, 200.0)):
        y = seabed_y(wx, wz)
        D = L_SEA.mb(wx, wz)
        wood, dark = (0.34, 0.24, 0.16, 1.0), (0.20, 0.15, 0.11, 1.0)
        D.box(wx, y + 0.4, wz, 5.0, 0.6, 16.0, dark)
        for sg in (-1, 1):
            D.box(wx + sg * 2.6, y + 1.4, wz, 0.35, 2.0, 15.0, wood)
            add_box_ob(wx + sg * 2.6, wz, 0.35, 15.0, y + 2.4, y - 1.0)
        for k in range(-3, 4):
            D.box(wx, y + 2.5, wz + k * 2.2, 5.4, 0.18, 0.25, wood)
        D.cyl(wx, y + 3.4, wz + 2.0, 0.28, 0.18, 6.0, wood, sides=7)
        D.box(wx, y + 5.4, wz + 2.0, 4.2, 0.18, 0.18, wood)
        D.box(wx + 5.0, y + 0.45, wz - 3.0, 1.5, 0.9, 1.0, (0.40, 0.24, 0.10, 1.0))
        D.box(wx + 5.0, y + 1.0, wz - 3.0, 1.3, 0.25, 0.8, (1.0, 0.82, 0.15, 1.0), lit=False)
        add_box_ob(wx + 5.0, wz - 3.0, 1.5, 1.0, y + 1.1, y - 1.0)
    for i in range(7):
        x, z = 310.0 + (i % 4) * 4.0, 90.0 + (i // 4) * 6.0
        y = seabed_y(x, z) - 0.2
        h = rng.uniform(1.5, 4.5)
        L_SEA.mb(x, z).cyl(x, y + h / 2, z, 0.55, 0.48, h, (0.78, 0.80, 0.70, 1.0), sides=9, cap1=True)
        add_circle(x, z, 0.6, y + h, y - 1.0)


build_seabed()
sea_ents = L_SEA.finalize()

# рыбы: стайки, плавающие по кругу
fish_schools = []


def build_fish():
    rng = random.Random(8)
    cols = [(1.0, 0.60, 0.10, 1.0), (0.20, 0.75, 1.0, 1.0), (0.95, 0.90, 0.25, 1.0), (0.80, 0.82, 0.88, 1.0)]
    spots = [(315, -130), (-390, 200), (315, 95), (300, -60), (305, 60), (330, -255), (325, 215), (-385, 120), (-440, 180), (0, 355), (0, -355), (-352, 0)]
    for (sx, sz) in spots:
        mb = MeshBuilder()
        col = rng.choice(cols)
        for _ in range(14):
            x, y, z = rng.uniform(-2.5, 2.5), rng.uniform(-1.0, 1.0), rng.uniform(-2.5, 2.5)
            mb.box(x, y, z, 0.10, 0.18, 0.42, col, lit=False)
            mb.quad((x, y, z - 0.2), (x, y + 0.16, z - 0.45), (x, y - 0.16, z - 0.45), (x, y, z - 0.2), col, None, None, False)
        e = Entity(model=mb.build(), unlit=True)
        e.setTwoSided(True)
        e.home = Vec3(sx, max(seabed_y(sx, sz) + 2.5, -7.0), sz)
        e.phase = rng.uniform(0, 6.28)
        fish_schools.append(e)


build_fish()

# вода (две полупрозрачные плоскости дают блики) и дальнее дно за краем карты
_sb = MeshBuilder()
_sb.rect(-1600, 1600, -1600, 1600, SEA_MAX - 1.0, (0.10, 0.28, 0.36, 1.0))
seabed_entity = Entity(model=_sb.build(), unlit=True)
seabed_entity.setTwoSided(True)


def _water_plane(y, tile, alpha):
    mb = MeshBuilder()
    mb.rect(-1600, 1600, -1600, 1600, y, (1, 1, 1, 1), uv=lambda x, z: (x / tile, z / tile))
    e = Entity(model=mb.build(), texture=WATER_PATH, color=Vec4(1, 1, 1, alpha), unlit=True)
    e.setTwoSided(True)
    e.setTransparency(TransparencyAttrib.M_alpha)
    return e


water_entity = _water_plane(-0.15, 18.0, 0.80)
water_entity2 = _water_plane(-0.13, 9.0, 0.22)

# чайки
gulls = []
for _i in range(18):
    _mb = MeshBuilder()
    for _sg in (-1, 1):
        _mb.quad((0, 0, 0.18), (_sg * 0.9, 0.22, 0.0), (_sg * 0.85, 0.20, -0.12), (0, 0, -0.16), (0.97, 0.97, 1.0, 1.0), None, None, False)
    _g = Entity(model=_mb.build(), unlit=True)
    _g.setTwoSided(True)
    _g.center = random.choice([(245, -150), (245, 150), (-440, 120), (400, 230), (420, -240), (0, 0)])
    _g.rad, _g.alt, _g.phase = random.uniform(10, 35), random.uniform(14, 36), random.uniform(0, 6.28)
    gulls.append(_g)

# луч маяка
_lb = MeshBuilder()
for _sg in (-1, 1):
    _lb.quad((0, -0.4, _sg * 2.6), (0, 0.4, _sg * 2.6), (0, 3.0, _sg * 70), (0, -3.0, _sg * 70), (1, 1, 1, 1), None, None, False)
lamp_beam = Entity(model=_lb.build(), position=(-440, 28.4, 120), color=Vec4(1.0, 0.95, 0.6, 0.14), unlit=True)
lamp_beam.setTwoSided(True)
lamp_beam.setTransparency(TransparencyAttrib.M_alpha)
lamp_beam.setDepthWrite(False)

# небо
_smb = MeshBuilder()
_R, _SEG, _RINGS, _E0, _E1 = 500.0, 36, 14, -25.0, 90.0
for _ri in range(_RINGS):
    _ea, _eb = math.radians(_E0 + (_E1 - _E0) * _ri / _RINGS), math.radians(_E0 + (_E1 - _E0) * (_ri + 1) / _RINGS)
    _va, _vb = _ri / _RINGS, (_ri + 1) / _RINGS
    for _si in range(_SEG):
        _a0, _a1 = math.tau * _si / _SEG, math.tau * (_si + 1) / _SEG
        _u0, _u1 = _si / _SEG, (_si + 1) / _SEG

        def _sp(a, e):
            return (_R * math.cos(e) * math.cos(a), _R * math.sin(e), _R * math.cos(e) * math.sin(a))
        _smb.quad(_sp(_a0, _ea), _sp(_a1, _ea), _sp(_a1, _eb), _sp(_a0, _eb), (1, 1, 1, 1), ((_u0, _va), (_u1, _va), (_u1, _vb), (_u0, _vb)), None, False)
sky_entity = Entity(model=_smb.build(), texture=SKY_PATH, color=Vec4(1, 1, 1, 1), unlit=True)
sky_entity.setTwoSided(True)
sky_entity.setFogOff()
sky_entity.setDepthWrite(False)
sky_entity.setBin('background', 0)

# =====================================================================================
#  9. ПОМОЩНИКИ ДВИЖЕНИЯ
# =====================================================================================
def hits_building(x, z, margin=1.5):
    for (bx, bz, hw, hd, top) in building_boxes:
        if abs(x - bx) < hw + margin and abs(z - bz) < hd + margin:
            return True
    return False


def building_top_at(x, z):
    for (bx, bz, hw, hd, top) in building_boxes:
        if abs(x - bx) < hw and abs(z - bz) < hd:
            return top
    return 0.0


def walk_ok(x, z, margin):
    return ground_y(x, z) > -0.2 and not hits_building(x, z, margin)


def slide_move(ent, dx, dz, margin=1.0):
    nx = ent.x + dx
    if walk_ok(nx, ent.z, margin):
        ent.x = nx
    nz = ent.z + dz
    if walk_ok(ent.x, nz, margin):
        ent.z = nz


def look_xz(ent, target):
    dx, dz = target.x - ent.x, target.z - ent.z
    if abs(dx) + abs(dz) > 1e-4:
        ent.rotation_y = math.degrees(math.atan2(dx, dz))


# =====================================================================================
#  10. ЛЮДИ: две ноги с коленями, руки с локтями, одежда и причёски
# =====================================================================================
SKINS = [(0.80, 0.64, 0.52, 1.0), (0.66, 0.49, 0.37, 1.0), (0.42, 0.29, 0.21, 1.0), (0.90, 0.74, 0.62, 1.0)]
SHIRTS = [(0.88, 0.25, 0.50, 1.0), (0.16, 0.68, 0.80, 1.0), (0.86, 0.72, 0.18, 1.0), (0.88, 0.44, 0.18, 1.0),
          (0.82, 0.82, 0.86, 1.0), (0.45, 0.25, 0.80, 1.0), (0.22, 0.30, 0.22, 1.0), (0.55, 0.15, 0.15, 1.0)]
PANTS = [(0.12, 0.17, 0.30, 1.0), (0.17, 0.17, 0.20, 1.0), (0.60, 0.54, 0.44, 1.0), (0.30, 0.22, 0.16, 1.0)]
HAIRS = [(0.10, 0.07, 0.05, 1.0), (0.30, 0.18, 0.10, 1.0), (0.68, 0.56, 0.30, 1.0), (0.45, 0.20, 0.10, 1.0)]
_SHOE = (0.08, 0.08, 0.10, 1.0)
_dark = (0.05, 0.05, 0.06, 1.0)
_person_cache = {}


def person_builders(shirt, pants, skin, hair, style):
    key = (shirt, pants, skin, hair, style)
    if key in _person_cache:
        return _person_cache[key]
    short = 'short' in style
    shorts = 'shorts' in style
    cap = (0.10, 0.14, 0.34, 1.0) if 'cop' in style else None
    chest, thigh, shin, upper, fore, gun = (MeshBuilder() for _ in range(6))
    chest.box(0, 1.22, 0, 0.40, 0.60, 0.22, shirt)
    chest.box(0, 1.48, 0, 0.56, 0.10, 0.20, shirt)
    chest.box(0, 0.95, 0, 0.38, 0.16, 0.21, pants)
    chest.box(0, 1.57, 0, 0.10, 0.10, 0.10, skin)
    chest.box(0, 1.73, 0, 0.20, 0.24, 0.22, skin)
    chest.box(0, 1.70, 0.12, 0.04, 0.05, 0.04, jit_c(skin, -0.08))
    for sx in (-0.05, 0.05):
        chest.box(sx, 1.75, 0.112, 0.035, 0.025, 0.012, _dark, lit=False)
    chest.box(0, 1.87, -0.01, 0.22, 0.07, 0.24, hair)
    chest.box(0, 1.76, -0.11, 0.22, 0.20, 0.05, hair)
    if 'long' in style:
        chest.box(0, 1.60, -0.12, 0.20, 0.34, 0.05, hair)
    if cap:
        chest.box(0, 1.89, 0.0, 0.24, 0.08, 0.26, cap)
        chest.box(0, 1.86, 0.15, 0.20, 0.02, 0.12, cap)
        chest.box(0.10, 1.3, 0.12, 0.08, 0.06, 0.02, (0.9, 0.8, 0.2, 1.0), lit=False)
    if shorts:
        thigh.box(0, -0.12, 0, 0.19, 0.24, 0.21, pants)
        thigh.box(0, -0.34, 0, 0.15, 0.20, 0.17, skin)
        shin.box(0, -0.215, 0, 0.13, 0.43, 0.15, skin)
    else:
        thigh.box(0, -0.225, 0, 0.17, 0.45, 0.19, pants)
        shin.box(0, -0.215, 0, 0.14, 0.43, 0.16, pants)
    shin.box(0, -0.43, 0.05, 0.15, 0.08, 0.28, _SHOE)
    if short:
        upper.box(0, -0.08, 0, 0.13, 0.17, 0.14, shirt)
        upper.box(0, -0.22, 0, 0.11, 0.14, 0.12, skin)
        fore.box(0, -0.14, 0, 0.10, 0.28, 0.11, skin)
    else:
        upper.box(0, -0.15, 0, 0.12, 0.30, 0.13, shirt)
        fore.box(0, -0.14, 0, 0.10, 0.28, 0.11, shirt)
    fore.box(0, -0.31, 0, 0.09, 0.10, 0.09, skin)
    gun.box(0, -0.42, 0.02, 0.06, 0.26, 0.08, (0.16, 0.16, 0.20, 1.0))
    gun.box(0, -0.34, -0.05, 0.05, 0.12, 0.06, (0.10, 0.10, 0.13, 1.0))
    res = (chest, thigh, shin, upper, fore, gun)
    _person_cache[key] = res
    return res


def jit_c(c, d):
    return (max(0, c[0] + d), max(0, c[1] + d), max(0, c[2] + d), 1.0)


class Person(Entity):
    def __init__(self, shirt, pants, skin, hair, style='', position=(0, 0, 0)):
        super().__init__(position=position)
        ch, th, sh, up, fo, gu = person_builders(shirt, pants, skin, hair, style)
        mk = lambda b, **kw: Entity(model=b.build(), unlit=True, **kw)      # у каждой части СВОЯ Mesh
        self.body = mk(ch, parent=self)
        self.l_th = mk(th, parent=self, position=(-0.10, 0.92, 0))
        self.r_th = mk(th, parent=self, position=(0.10, 0.92, 0))
        self.l_sh = mk(sh, parent=self.l_th, position=(0, -0.45, 0))
        self.r_sh = mk(sh, parent=self.r_th, position=(0, -0.45, 0))
        self.l_up = mk(up, parent=self, position=(-0.30, 1.46, 0))
        self.r_up = mk(up, parent=self, position=(0.30, 1.46, 0))
        self.l_fo = mk(fo, parent=self.l_up, position=(0, -0.30, 0))
        self.r_fo = mk(fo, parent=self.r_up, position=(0, -0.30, 0))
        self.gun = mk(gu, parent=self.r_fo)
        self.parts = [self.body, self.l_th, self.r_th, self.l_sh, self.r_sh, self.l_up, self.r_up, self.l_fo, self.r_fo, self.gun]
        for p in self.parts:
            p.setTwoSided(True)
        self.gun.enabled = False
        self.walk_phase = random.uniform(0, 6.28)

    def pose(self, moving, run=False, swim=False, armed=False):
        p = self.walk_phase
        if swim:
            st = math.sin(p * 1.2) * 38
            self.l_up.rotation_x, self.r_up.rotation_x = -150 + st, -150 - st
            self.l_fo.rotation_x = self.r_fo.rotation_x = -10
            self.l_th.rotation_x, self.r_th.rotation_x = st * 0.4, -st * 0.4
            self.l_sh.rotation_x = self.r_sh.rotation_x = 15
            self.gun.enabled = False
            return
        if moving:
            A = 34 if run else 26
            B = 55 if run else 40
            lt = math.sin(p) * A
            self.l_th.rotation_x, self.r_th.rotation_x = lt, -lt
            self.l_sh.rotation_x = max(0.0, -math.cos(p)) * B
            self.r_sh.rotation_x = max(0.0, math.cos(p)) * B
            self.l_up.rotation_x, self.r_up.rotation_x = lt * 0.9, -lt * 0.9
            el = -(14 + (34 if run else 10) * abs(math.sin(p)))
            self.l_fo.rotation_x = self.r_fo.rotation_x = el
        else:
            self.l_th.rotation_x = self.r_th.rotation_x = 0
            self.l_sh.rotation_x = self.r_sh.rotation_x = 0
            self.l_up.rotation_x = self.r_up.rotation_x = 0
            self.l_fo.rotation_x = self.r_fo.rotation_x = -8
        if armed:
            self.r_up.rotation_x = -80
            self.r_fo.rotation_x = 0
        self.gun.enabled = armed


def random_style(beach=False):
    st = ''
    if beach:
        st += 'short shorts '
    elif random.random() < 0.3:
        st += 'short '
    if random.random() < 0.4:
        st += 'long '
    return st


# =====================================================================================
#  11. МАШИНЫ И ЯХТЫ
# =====================================================================================
def build_car_mesh(ctype, paint, police=False):
    mb = MeshBuilder()
    if ctype == 'sport':
        W, L, bh, cab_h, cab_len, cab_off, wr = 2.25, 4.75, 0.50, 0.50, 1.8, -0.2, 0.40
    elif ctype == 'suv':
        W, L, bh, cab_h, cab_len, cab_off, wr = 2.42, 4.95, 0.95, 0.78, 2.7, -0.2, 0.50
    else:
        W, L, bh, cab_h, cab_len, cab_off, wr = 2.2, 4.6, 0.72, 0.58, 2.2, -0.25, 0.42
    hw, hl = W / 2, L / 2
    y0 = 0.34
    glass, dark = (0.10, 0.16, 0.24, 1.0), (0.10, 0.10, 0.13, 1.0)
    mb.quad((-hw - 0.1, 0.05, -hl - 0.1), (hw + 0.1, 0.05, -hl - 0.1), (hw + 0.1, 0.05, hl + 0.1), (-hw - 0.1, 0.05, hl + 0.1), (0.10, 0.10, 0.12, 1.0), None, None, False)
    mb.hexa([(-hw, y0, -hl), (hw, y0, -hl), (hw, y0, hl), (-hw, y0, hl)],
            [(-hw + 0.04, y0 + bh, -hl + 0.1), (hw - 0.04, y0 + bh, -hl + 0.1), (hw - 0.12, y0 + bh * 0.9, hl), (-hw + 0.12, y0 + bh * 0.9, hl)], paint)
    ct = y0 + bh
    cb0, cb1 = cab_off - cab_len / 2, cab_off + cab_len / 2
    tz0, tz1, cw = cb0 + 0.35, cb1 - 0.55, hw - 0.14
    mb.hexa([(-cw, ct, cb0), (cw, ct, cb0), (cw, ct, cb1), (-cw, ct, cb1)],
            [(-cw + 0.16, ct + cab_h, tz0), (cw - 0.16, ct + cab_h, tz0), (cw - 0.16, ct + cab_h, tz1), (-cw + 0.16, ct + cab_h, tz1)], glass)
    mb.box(0, ct + cab_h + 0.03, (tz0 + tz1) / 2, 2 * (cw - 0.16) + 0.04, 0.07, tz1 - tz0 + 0.04, paint)
    mb.box(0, y0 + 0.12, hl + 0.04, W + 0.06, 0.24, 0.20, dark)
    mb.box(0, y0 + 0.12, -hl - 0.04, W + 0.06, 0.24, 0.20, dark)
    mb.box(0, y0 + 0.36, hl + 0.02, 1.0, 0.22, 0.06, dark)
    for k in range(3):
        mb.box(0, y0 + 0.28 + k * 0.07, hl + 0.055, 0.9, 0.025, 0.02, (0.78, 0.80, 0.85, 1.0), lit=False)
    for sx in (-hw - 0.006, hw + 0.006):                                                             # швы дверей, ручки, хром, пороги
        for zz in (cab_off + 0.2, cab_off - 0.85):
            mb.box(sx, y0 + bh * 0.55, zz, 0.02, bh * 0.85, 0.02, (0.04, 0.04, 0.05, 1.0), lit=False)
        mb.box(sx, y0 + bh * 0.75, cab_off - 0.3, 0.03, 0.04, 0.22, (0.80, 0.82, 0.86, 1.0), lit=False)
        mb.box(sx, y0 + bh * 0.45, 0.0, 0.02, 0.03, L * 0.72, (0.78, 0.80, 0.85, 1.0), lit=False)
        mb.box(sx * 0.995, y0 + 0.08, 0.0, 0.05, 0.16, L * 0.55, dark)
    for zz, sg in ((hl + 0.16, 1), (-hl - 0.16, -1)):                                                # номера
        mb.box(0, y0 + 0.14, zz, 0.52, 0.16, 0.02, (0.95, 0.95, 0.85, 1.0), lit=False)
    for sx in (-0.55, 0.55):                                                                         # выхлоп
        mb.cyl(sx, 0.26, -hl - 0.14, 0.07, 0.07, 0.25, (0.55, 0.55, 0.60, 1.0), axis='z', sides=6, cap0=True)
    for sx in (-0.72, 0.72):
        mb.box(sx, y0 + 0.40, hl + 0.03, 0.46, 0.18, 0.08, (1.0, 0.97, 0.78, 1.0), lit=False)
        mb.box(sx, y0 + 0.40, -hl - 0.03, 0.46, 0.16, 0.08, (0.95, 0.08, 0.14, 1.0), lit=False)
    for sx in (-hw - 0.08, hw + 0.08):
        mb.box(sx, ct + 0.1, cab_off + cab_len * 0.2, 0.2, 0.14, 0.2, dark)
    for wx in (-hw + 0.02, hw - 0.02):
        for wz in (-hl * 0.62, hl * 0.62):
            mb.cyl(wx, wr, wz, wr, wr, 0.30, (0.06, 0.06, 0.08, 1.0), axis='x', sides=10, cap0=True, cap1=True)
            mb.cyl(wx + (0.17 if wx > 0 else -0.17), wr, wz, wr * 0.55, wr * 0.55, 0.05, (0.72, 0.74, 0.80, 1.0), axis='x', sides=8, cap0=True, cap1=True)
    if ctype == 'sport':
        mb.box(0, ct + cab_h + 0.12, -hl + 0.3, 1.9, 0.08, 0.5, dark)
        for sx in (-0.7, 0.7):
            mb.box(sx, ct + 0.15, -hl + 0.3, 0.08, 0.3, 0.1, dark)
        mb.box(0, ct + 0.03, 0.6, 0.45, 0.04, hl * 1.1, (0.95, 0.95, 0.98, 1.0))
    if ctype == 'suv':
        mb.box(0, ct + cab_h + 0.14, (tz0 + tz1) / 2, 1.5, 0.06, tz1 - tz0 - 0.3, dark)
    if police:
        for sx in (-hw - 0.01, hw + 0.01):
            mb.box(sx, y0 + 0.5, 0.1, 0.05, 0.42, 1.9, (0.92, 0.92, 0.96, 1.0))
        mb.box(0, y0 + bh * 0.95, hl * 0.55, 1.6, 0.04, 1.2, (0.92, 0.92, 0.96, 1.0))
    return mb.build()


def build_boat_mesh(kind, accent):
    mb = MeshBuilder()
    white, teak, glass = (0.96, 0.96, 0.98, 1.0), (0.55, 0.40, 0.26, 1.0), (0.10, 0.18, 0.26, 1.0)
    if kind == 'yacht':
        mb.hexa([(-1.3, -0.6, -6), (1.3, -0.6, -6), (1.3, -0.6, 4), (-1.3, -0.6, 4)],
                [(-2.0, 1.0, -6), (2.0, 1.0, -6), (2.0, 1.0, 4.5), (-2.0, 1.0, 4.5)], white)
        mb.hexa([(-1.3, -0.6, 4), (1.3, -0.6, 4), (0.1, -0.6, 7), (-0.1, -0.6, 7)],
                [(-2.0, 1.0, 4.5), (2.0, 1.0, 4.5), (0.1, 1.0, 7.4), (-0.1, 1.0, 7.4)], white)
        mb.box(0, -0.2, 0, 4.06, 0.28, 10.0, accent, lit=True)
        mb.box(0, 1.05, -0.5, 3.9, 0.1, 10.0, teak)
        mb.box(0, 1.9, -1.5, 3.2, 1.6, 5.0, white)
        for sx in (-1.62, 1.62):
            mb.box(sx, 2.0, -1.5, 0.05, 0.6, 4.2, glass, lit=False)
        mb.box(0, 2.3, 1.1, 2.8, 0.8, 0.08, glass, lit=False)
        mb.box(0, 3.0, -2.5, 2.6, 0.9, 3.0, white)
        mb.box(0, 3.55, -2.5, 3.0, 0.12, 3.4, accent)
        mb.cyl(0, 5.0, -2.5, 0.07, 0.05, 3.0, (0.8, 0.8, 0.85, 1.0), sides=4, cap1=False)
        mb.box(0, 0.1, -6.4, 3.0, 0.12, 1.2, teak)
        mb.box(0, 1.35, -4.0, 3.0, 0.5, 1.2, (0.9, 0.88, 0.80, 1.0))
    else:
        mb.hexa([(-0.8, -0.4, -3), (0.8, -0.4, -3), (0.8, -0.4, 2), (-0.8, -0.4, 2)],
                [(-1.1, 0.5, -3), (1.1, 0.5, -3), (1.1, 0.5, 2.2), (-1.1, 0.5, 2.2)], accent)
        mb.hexa([(-0.8, -0.4, 2), (0.8, -0.4, 2), (0.1, -0.4, 3.8), (-0.1, -0.4, 3.8)],
                [(-1.1, 0.5, 2.2), (1.1, 0.5, 2.2), (0.1, 0.5, 4.0), (-0.1, 0.5, 4.0)], accent)
        mb.box(0, 0.55, -0.5, 2.0, 0.08, 4.6, teak)
        mb.box(0, 0.95, 0.9, 1.8, 0.6, 0.08, glass, lit=False)
        mb.box(0, 0.8, -1.2, 1.4, 0.5, 1.2, white)
        mb.box(0, 0.5, -3.2, 0.5, 0.8, 0.5, (0.15, 0.15, 0.18, 1.0))
    return mb.build()


CAR_SPEC = {'sedan': (38.0, 4.2, 2.8), 'sport': (48.0, 7.0, 2.6), 'suv': (34.0, 3.6, 3.0),
            'yacht': (17.0, 2.2, 8.0), 'speedboat': (28.0, 4.5, 5.0)}
BOAT_CAM = {'yacht': (5.2, 19.0, 7.0), 'speedboat': (2.3, 11.0, 4.0)}
BOAT_FP_FWD = {'yacht': 4.5, 'speedboat': 2.2}


class Car(Entity):
    def __init__(self, position, paint, car_type='sedan', traffic=False, lane_dir=1, police=False, kind='car'):
        super().__init__(position=position)
        self.car_type, self.paint, self.police, self.kind = car_type, paint, police, kind
        mesh = build_boat_mesh(car_type, paint) if kind == 'boat' else build_car_mesh(car_type, paint, police)
        self.body = Entity(parent=self, model=mesh, unlit=True)
        self.body.setTwoSided(True)
        top, acc, wb = CAR_SPEC[car_type]
        self.base_top, self.base_accel = top, acc
        self.max_speed, self.accel, self.wheelbase = top, acc, wb
        self.speed, self.steer, self.throttle, self.acc_now = 0.0, 0.0, 0.0, 0.0
        self.is_traffic, self.lane_dir, self.beam = traffic, lane_dir, None
        self.bob = random.uniform(0, 6.28)
        self.cam_h, self.chase_d, self.chase_h = (1.45, 9.5, 3.6) if kind == 'car' else BOAT_CAM[car_type]
        self.fp_forward = 0.2 if kind == 'car' else BOAT_FP_FWD[car_type]
        if traffic and lane_dir == -1:
            self.rotation_y = 180

    def repaint(self, paint):
        self.paint = paint
        self.body.model = build_boat_mesh(self.car_type, paint) if self.kind == 'boat' else build_car_mesh(self.car_type, paint, self.police)

    def set_beam(self, on):
        if self.kind == 'boat':
            return
        if self.beam is None:
            mb = MeshBuilder()
            mb.quad((-0.9, 0.08, 2.5), (0.9, 0.08, 2.5), (3.6, 0.08, 24), (-3.6, 0.08, 24), (1, 1, 1, 1), None, None, False)
            self.beam = Entity(parent=self, model=mb.build(), color=Vec4(1, 0.95, 0.72, 0.15), unlit=True)
            self.beam.setTwoSided(True)
            self.beam.setTransparency(TransparencyAttrib.M_alpha)
            self.beam.setDepthWrite(False)
        self.beam.enabled = on

    def tick_traffic(self, dt, others):
        fwd = self.forward
        blocked = False
        for p in others:
            dx, dz = p.x - self.x, p.z - self.z
            ahead = dx * fwd.x + dz * fwd.z
            if 0 < ahead < 14 and abs(dx * fwd.z - dz * fwd.x) < 2.6:
                blocked = True
                break
        target = 0.0 if blocked else 12.5
        self.speed += clampf(target - self.speed, -9.0 * dt, 3.0 * dt)
        self.position += fwd * self.speed * dt
        if self.z > 326:
            self.z = -326
        elif self.z < -326:
            self.z = 326


def vehicle_dims_ok(car, x, z):
    if car.kind == 'boat':
        return ground_y(x, z) < -0.7
    return ground_y(x, z) > -0.3 and not hits_building(x, z, 2.0)


# =====================================================================================
#  12. ИГРОК, ОРУЖИЕ, ПОЛИЦИЯ, ПРОХОЖИЕ
# =====================================================================================
START_POS = Vec3(12.5, 2, -22)
player = FirstPersonController(position=START_POS, speed=9, enabled=False)
player.traverse_target = world_col
player.camera_pivot.y = 1.7
mouse.locked = False
try:
    player.cursor.color = color.clear
    player.cursor.scale = 0
except Exception:
    pass
DEFAULT_SENS = Vec2(player.mouse_sensitivity[0], player.mouse_sensitivity[1])
player_base_speed = 9.0

avatar = Person((0.95, 0.25, 0.55, 1.0), (0.14, 0.22, 0.42, 1.0), SKINS[0], HAIRS[0], 'short', position=player.position)
avatar.enabled = False
handcuffs_prop = Entity(parent=avatar, model='cube', position=(0, 1.0, 0.15), scale=(0.4, 0.08, 0.1), color=Vec4(0.82, 0.85, 0.90, 1.0), unlit=True, enabled=False)

_M = (0.20, 0.20, 0.26, 1.0)       # металл
_MD = (0.12, 0.12, 0.16, 1.0)      # тёмный металл
_WD = (0.36, 0.22, 0.12, 1.0)      # дерево
# Каждая деталь: (x, y_вверх, z_вперёд, размер x, y, z, цвет) в системе камеры
WEAPONS = [
    {'name': 'Без оружия', 'parts': [], 'muzzle': 0.0, 'cd': 0.0, 'dmg': 0, 'pellets': 0, 'spread': 0.0,
     'auto': False, 'speed': 0, 'life': 0, 'sound': None},
    {'name': 'Пистолет', 'cd': 0.25, 'dmg': 30, 'pellets': 1, 'spread': 0.004, 'auto': False, 'speed': 95.0, 'life': 1.2,
     'sound': 'shot.wav', 'muzzle': 0.45,
     'parts': [(0, 0, 0.15, 0.07, 0.09, 0.42, _M), (0, -0.10, -0.03, 0.06, 0.16, 0.08, _MD)]},
    {'name': 'Пистолет-пулемёт', 'cd': 0.08, 'dmg': 13, 'pellets': 1, 'spread': 0.030, 'auto': True, 'speed': 100.0, 'life': 1.0,
     'sound': 'shot_smg.wav', 'muzzle': 0.68,
     'parts': [(0, 0, 0.22, 0.07, 0.10, 0.55, _M), (0, 0.01, 0.56, 0.03, 0.03, 0.2, _MD),
               (0, -0.11, 0.05, 0.06, 0.17, 0.08, _MD), (0, -0.14, 0.22, 0.05, 0.20, 0.07, _MD)]},
    {'name': 'Дробовик', 'cd': 0.85, 'dmg': 14, 'pellets': 8, 'spread': 0.070, 'auto': False, 'speed': 90.0, 'life': 0.45,
     'sound': 'shot_shotgun.wav', 'muzzle': 0.68,
     'parts': [(0, 0.0, 0.32, 0.05, 0.05, 0.72, _M), (0, -0.045, 0.24, 0.07, 0.06, 0.26, _WD),
               (0, -0.03, -0.12, 0.06, 0.10, 0.30, _WD), (0, -0.10, -0.02, 0.05, 0.12, 0.07, _MD)]},
    {'name': 'Автомат', 'cd': 0.12, 'dmg': 24, 'pellets': 1, 'spread': 0.012, 'auto': True, 'speed': 125.0, 'life': 1.5,
     'sound': 'shot_rifle.wav', 'muzzle': 0.80,
     'parts': [(0, 0, 0.20, 0.07, 0.10, 0.62, _M), (0, 0.01, 0.62, 0.03, 0.03, 0.30, _MD),
               (0, -0.14, 0.20, 0.06, 0.22, 0.10, _MD), (0, -0.02, -0.17, 0.06, 0.12, 0.30, _WD),
               (0, 0.07, 0.22, 0.02, 0.04, 0.10, _MD)]},
]


def build_weapon_mesh(w, third=False):
    """third=True: в руке персонажа (ствол смотрит вдоль -Y предплечья, вверх это +Z)."""
    mb = MeshBuilder()
    for (x, y, z, sx, sy, sz, col) in w['parts']:
        if third:
            mb.box(x * 0.8, -0.26 - z * 0.7, y * 0.8, sx * 0.8, sz * 0.7, sy * 0.8, col)
        else:
            mb.box(x, y, z, sx, sy, sz, col)
    return mb.build()


gun_viewmodel = Entity(parent=camera, model=build_weapon_mesh(WEAPONS[1]), position=(0.34, -0.26, 0.58), unlit=True, enabled=False)
gun_viewmodel.setTwoSided(True)
muzzle_flash = Entity(parent=gun_viewmodel, model='cube', position=(0, 0.02, 0.45), scale=(0.1, 0.1, 0.12), color=Vec4(1.0, 0.85, 0.3, 1.0), unlit=True, enabled=False)
crosshair = Entity(parent=camera.ui, model='quad', scale=0.012, rotation_z=45, color=color.cyan, enabled=False)
for _i, _w in enumerate(WEAPONS):
    _w['mesh_fp'] = build_weapon_mesh(_w) if _w['parts'] else None
    _w['mesh_tp'] = build_weapon_mesh(_w, third=True) if _w['parts'] else None
    _w['sfx'] = Audio(_w['sound'], autoplay=False, loop=False) if _w['sound'] else None
shot_sfx = WEAPONS[1]['sfx']
hit_sfx = Audio('hit.wav', autoplay=False, loop=False)
click_sfx = Audio('click.wav', autoplay=False, loop=False)
cop_shot_sfx = Audio('shot_smg.wav', autoplay=False, loop=False)
bullets = []
enemy_bullets = []


def fire_weapon():
    w = WEAPONS[gs['weapon']]
    if not w['parts']:
        return
    if not gs['started'] or gs['shop_open'] or gs['paused'] or gs['wheel_open'] or gs['handcuffed_timer'] > 0 or gs['shoot_cooldown'] > 0:
        return
    gs['shoot_cooldown'] = w['cd']
    if gs['in_car'] and gs['current_car']:
        car = gs['current_car']
        origin = car.position + Vec3(0, car.cam_h * 0.8, 0) + car.forward * 3.0
        direction = Vec3(car.forward)
    else:
        origin = player.world_position + Vec3(0, 1.6, 0) + camera.forward * 0.8
        direction = Vec3(camera.forward)
    sp = w['spread']
    for _ in range(w['pellets']):
        d = (direction + Vec3(random.uniform(-sp, sp), random.uniform(-sp, sp), random.uniform(-sp, sp))).normalized()
        b = Entity(model='cube', position=origin, scale=(0.08, 0.08, 0.9), color=Vec4(1.0, 0.92, 0.35, 1.0), unlit=True)
        b.look_at(origin + d)
        b.velocity = d * w['speed']
        b.life = w['life']
        b.dmg = w['dmg']
        bullets.append(b)
    gun_viewmodel.z = 0.46 if w['pellets'] == 1 else 0.38
    gs['muzzle_timer'] = 0.05
    try:
        w['sfx'].play()
    except Exception:
        pass


def set_text(t, value):
    if getattr(t, '_last', None) != value:
        t.text = value
        t._last = value


money_text = Text(text="", position=(-0.565, 0.47), scale=1.3, color=color.lime)
story_text = Text(text="", position=(-0.565, 0.425), scale=0.85, color=color.magenta)
mission_text = Text(text="Заказ [M]: нажмите [M]", position=(-0.565, 0.385), scale=0.85, color=color.yellow)
camera_text = Text(text="", position=(-0.565, 0.345), scale=0.85, color=color.orange)
gps_text = Text(text="GPS [G]: Выкл", position=(-0.565, 0.305), scale=0.85, color=color.azure)
net_status_text = Text(text="Сеть: Одиночная", position=(-0.565, 0.265), scale=0.8, color=color.light_gray)
wanted_text = Text(text="", position=(0.50, 0.47), scale=1.3, color=color.white)
radio_text = Text(text="Радио: Выкл", position=(0.50, 0.425), scale=1.0, color=color.cyan)
speed_text = Text(text="", position=(0.60, -0.38), scale=1.4, color=color.white)
cuffs_text = Text(text="", position=(0, 0.20), origin=(0, 0), scale=1.5, color=color.red)
hint_text = Text(text="", position=(0, -0.34), origin=(0, 0), scale=1.15, color=color.white)
Text(text="WASD - Движение | Shift - Бег | Пробел - Прыжок/Ручник | ЛКМ - Огонь | F (зажать) / 1-5 - Оружие | E - Авто/Яхта/Дом | V - Камера | G - GPS | K - Сюжет | M - Заказ | R - Радио | B - Магазин | P - Пауза",
     position=(-0.86, -0.46), scale=0.55, color=color.light_gray)
glasses_overlay = Entity(parent=camera.ui, model='quad', scale=(2.4, 1.4), color=Vec4(0.0, 1.0, 1.0, 0.12), enabled=False)
weapon_text = Text(text="", position=(0.50, 0.385), scale=1.0, color=color.yellow)

# ---------- здоровье ----------
hp_bg = Entity(parent=camera.ui, model='quad', origin=(-0.5, 0), position=(-0.77, -0.41), scale=(0.30, 0.022), color=Vec4(0.0, 0.0, 0.0, 0.6))
hp_fill = Entity(parent=camera.ui, model='quad', origin=(-0.5, 0), position=(-0.77, -0.41), scale=(0.30, 0.016), color=Vec4(0.2, 0.85, 0.3, 1.0), z=-0.01)
hp_label = Text(text="HP", position=(-0.815, -0.395), scale=0.8, color=color.white)
hurt_overlay = Entity(parent=camera.ui, model='quad', scale=(2.4, 1.4), color=Vec4(0.9, 0.05, 0.05, 0.0), enabled=False)

# ---------- круговое меню оружия (зажать F) ----------
WHEEL_R = 0.215
wheel_root = Entity(parent=camera.ui, enabled=False, z=-2)
Entity(parent=wheel_root, model='quad', scale=(2.4, 1.4), color=Vec4(0.0, 0.0, 0.0, 0.38))
Entity(parent=wheel_root, model='circle', scale=0.64, color=Vec4(0.04, 0.05, 0.10, 0.78))
Entity(parent=wheel_root, model='circle', scale=0.17, color=Vec4(0.02, 0.02, 0.05, 0.9))
wheel_title = Text(parent=wheel_root, text="", position=(0, 0.012), origin=(0, 0), scale=0.9, color=color.white)
Text(parent=wheel_root, text="ОРУЖИЕ", position=(0, 0.355), origin=(0, 0), scale=1.3, color=color.cyan)
Text(parent=wheel_root, text="двигайте мышь, отпустите F", position=(0, -0.37), origin=(0, 0), scale=0.8, color=color.light_gray)
wheel_slots = []
for _i, _w in enumerate(WEAPONS):
    _a = math.radians(_i * 360.0 / len(WEAPONS))
    slot = Entity(parent=wheel_root, position=(math.sin(_a) * WHEEL_R, math.cos(_a) * WHEEL_R, -0.01))
    slot.bg = Entity(parent=slot, model='quad', scale=(0.17, 0.10), color=Vec4(0.15, 0.17, 0.25, 0.9))
    slot.icons = []
    if _w['parts']:
        zs = [p[2] for p in _w['parts']]
        zc = (min(zs) + max(zs)) / 2.0
        for (px, py, pz, psx, psy, psz, pcol) in _w['parts']:
            lt = lambda v: min(1.0, v * 2.4 + 0.25)
            slot.icons.append(Entity(parent=slot, model='quad', position=((pz - zc) * 0.11, py * 0.11 + 0.012, -0.01),
                                     scale=(psz * 0.11, max(0.006, psy * 0.11)), color=Vec4(lt(pcol[0]), lt(pcol[1]), lt(pcol[2]), 1.0)))
    else:
        slot.icons.append(Text(parent=slot, text="ПУСТО", position=(0, 0.01), origin=(0, 0), scale=0.9, color=Vec4(0.8, 0.8, 0.85, 1)))
    slot.label = Text(parent=slot, text=f"{_i + 1}. {_w['name']}", position=(0, -0.034), origin=(0, 0), scale=0.55, color=color.white)
    wheel_slots.append(slot)
wheel_cursor = Entity(parent=wheel_root, model='circle', scale=0.014, color=color.cyan, z=-0.05)
wheel_state = {'cur': Vec2(0, 0), 'hover': 1}


def _wheel_highlight(idx):
    for i, sl in enumerate(wheel_slots):
        on = (i == idx)
        sl.bg.color = Vec4(0.10, 0.55, 0.75, 0.95) if on else Vec4(0.15, 0.17, 0.25, 0.9)
        sl.scale = 1.18 if on else 1.0
    wheel_title.text = WEAPONS[idx]['name']


def set_weapon(i, quiet=False):
    i = int(clampf(i, 0, len(WEAPONS) - 1))
    gs['weapon'] = i
    w = WEAPONS[i]
    if w['parts']:
        gun_viewmodel.model = w['mesh_fp']
        gun_viewmodel.setTwoSided(True)
        avatar.gun.model = w['mesh_tp']
        avatar.gun.setTwoSided(True)
    muzzle_flash.z = w['muzzle']
    gun_viewmodel.z = 0.58
    set_text(weapon_text, f"Оружие [F]: {w['name']}")
    if not quiet:
        try:
            click_sfx.play()
        except Exception:
            pass
    if gs['started']:
        refresh_player_enabled()


def open_wheel():
    if gs['wheel_open'] or not gs['started'] or gs['paused'] or gs['shop_open'] or gs['handcuffed_timer'] > 0:
        return
    gs['wheel_open'] = True
    wheel_root.enabled = True
    a = math.radians(gs['weapon'] * 360.0 / len(WEAPONS))
    wheel_state['cur'] = Vec2(math.sin(a), math.cos(a)) * 0.13        # курсор сразу на текущем оружии
    wheel_state['hover'] = gs['weapon']
    wheel_cursor.position = (wheel_state['cur'].x, wheel_state['cur'].y)
    _wheel_highlight(gs['weapon'])
    player.mouse_sensitivity = Vec2(0, 0)                              # камера замирает, пока выбираем


def close_wheel(select=True):
    if not gs['wheel_open']:
        return
    gs['wheel_open'] = False
    wheel_root.enabled = False
    player.mouse_sensitivity = Vec2(0, 0) if gs['camera_mode'] == 2 else DEFAULT_SENS
    if select and wheel_state['hover'] != gs['weapon']:
        set_weapon(wheel_state['hover'])


def update_wheel():
    v = mouse.velocity
    c = wheel_state['cur'] + Vec2(v[0], v[1]) * 1.1
    if c.length() > 0.30:
        c = c.normalized() * 0.30
    wheel_state['cur'] = c
    wheel_cursor.position = (c.x, c.y)
    if c.length() > 0.07:
        ang = math.degrees(math.atan2(c.x, c.y)) % 360.0
        idx = int(round(ang / (360.0 / len(WEAPONS)))) % len(WEAPONS)
        if idx != wheel_state['hover']:
            wheel_state['hover'] = idx
            _wheel_highlight(idx)
            try:
                click_sfx.play()
            except Exception:
                pass


def set_hp_ui():
    frac = clampf(gs['hp'] / 100.0, 0.0, 1.0)
    hp_fill.scale_x = 0.30 * frac
    hp_fill.color = Vec4(0.85 - 0.65 * frac, 0.15 + 0.7 * frac, 0.2, 1.0)




def update_hud():
    set_text(money_text, f"Баланс: ${gs['money']}")


def update_wanted_ui():
    n = gs['wanted_level']
    set_text(wanted_text, "Розыск: " + "[*]" * n + "[ ]" * (3 - n))
    wanted_text.color = color.red if n > 0 else color.white


def show_hint(msg, dur=3.0):
    gs['hint_timer'] = dur
    set_text(hint_text, msg)


def set_wanted(n):
    n = int(clampf(n, 0, 3))
    if n != gs['wanted_level']:
        gs['wanted_level'] = n
        gs['wanted_clear_timer'] = 0.0
        update_wanted_ui()


update_hud()
update_wanted_ui()
set_text(camera_text, f"Камера [V]: {camera_mode_names[0]}")


def cuff_player(fine_amount):
    fine = min(gs['money'], fine_amount)
    gs['money'] -= fine
    gs['handcuffed_timer'] = 3.0
    handcuffs_prop.enabled = True
    set_wanted(0)
    update_hud()
    save_game()
    set_text(cuffs_text, f"НАРУЧНИКИ! Штраф: -${fine}")
    show_hint("Полиция задержала вас", 3.0)
    if gs['in_car'] and gs['current_car']:
        gs['current_car'].speed = 0.0


def los_clear(a, b):
    """Есть ли прямая видимость между двумя точками (здания перекрывают)."""
    for k in range(1, 8):
        t = k / 8.0
        p = a + (b - a) * t
        if building_top_at(p.x, p.z) > p.y:
            return False
    return True


def enemy_fire(origin, target, tvel, acc, dmg, speed=58.0, volume=0.5):
    """Выстрел полиции в игрока: упреждение по скорости цели + разброс."""
    dist = distance(origin, target)
    aim = target + tvel * (dist / speed) * 0.8
    aim += Vec3(random.uniform(-1, 1), random.uniform(-0.5, 0.5), random.uniform(-1, 1)) * (dist * acc)
    d = (aim - origin).normalized()
    b = Entity(model='cube', position=origin, scale=(0.09, 0.09, 1.0), color=Vec4(1.0, 0.35, 0.2, 1.0), unlit=True)
    b.look_at(origin + d)
    b.velocity = d * speed
    b.life = 1.6
    b.dmg = dmg
    enemy_bullets.append(b)
    try:
        cop_shot_sfx.volume = clampf(volume * (1.0 - dist / 90.0), 0.05, 0.6)
        cop_shot_sfx.play()
    except Exception:
        pass


def damage_player(dmg):
    if gs['handcuffed_timer'] > 0 or not gs['started']:
        return
    gs['hp'] = max(0.0, gs['hp'] - dmg)
    gs['hp_timer'] = 6.0
    gs['hurt_flash'] = 0.35
    try:
        hit_sfx.play()
    except Exception:
        pass
    if gs['hp'] <= 0:
        gs['hp'] = 100.0
        for eb in enemy_bullets:
            destroy(eb)
        enemy_bullets.clear()
        cuff_player(150 * max(1, gs['wanted_level']))
        show_hint("Вы ранены — полиция задержала вас", 3.0)
    set_hp_ui()


class PoliceOfficer(Person):
    def __init__(self, position):
        super().__init__((0.16, 0.28, 0.62, 1.0), (0.10, 0.14, 0.28, 1.0), random.choice(SKINS), HAIRS[0], 'cop short', position=position)
        self.hp, self.respawn_timer, self.speed, self.alive = 60, 0.0, 6.2, True
        self.fire_cd = random.uniform(0.8, 1.6)
        self.patrol_dir = random.choice([1, -1])
        self.lane_x = position[0]

    def take_damage(self, dmg):
        if not self.alive:
            return
        self.hp -= dmg
        if gs['wanted_level'] < 2:
            set_wanted(2)
        if self.hp <= 0:
            self.alive, self.enabled, self.respawn_timer = False, False, 12.0
            gs['money'] += 50
            update_hud()
            show_hint("Полицейский нейтрализован! +$50")

    def tick(self, dt, target, near):
        if not self.alive:
            self.respawn_timer -= dt
            if self.respawn_timer <= 0:
                self.hp, self.alive = 60, True
                self.position = Vec3(self.lane_x, 0.14, random.uniform(-140, 140))
            return
        if near != self.enabled:
            self.enabled = near
        if gs['inside_house']:
            return
        if ground_y(self.x, self.z) < -0.3 or hits_building(self.x, self.z, 0.3):       # защита: вода/здание
            self.position = Vec3(self.lane_x, 0.14, clampf(self.z, -300, 300))
        moving = False
        chase = gs['wanted_level'] > 0 and ground_y(target.x, target.z) > -0.3
        if chase:
            look_xz(self, target)
            d = dxz(self.position, target)
            if gs['wanted_level'] >= 2 and near and 5.0 < d < 45 and gs['handcuffed_timer'] <= 0:
                self.fire_cd -= dt
                if self.fire_cd <= 0:
                    self.fire_cd = random.uniform(0.7, 1.1) if gs['wanted_level'] >= 3 else random.uniform(1.1, 1.7)
                    src = self.position + Vec3(0, 1.4, 0) + self.forward * 0.7
                    tgt = Vec3(target.x, target.y + (0.9 if not gs['in_car'] else 0.8), target.z)
                    if los_clear(src, tgt):
                        enemy_fire(src, tgt, gs['pvel'], 0.045 if gs['wanted_level'] >= 3 else 0.07, 8)
            if d > 2.2:
                f = self.forward
                slide_move(self, f.x * self.speed * dt, f.z * self.speed * dt, 0.6)
                moving = True
            elif gs['handcuffed_timer'] <= 0:
                cuff_player(120 * gs['wanted_level'])
                self.position = self.position - self.forward * 6.0
        else:
            self.rotation_y = 0 if self.patrol_dir > 0 else 180
            self.z += self.patrol_dir * 2.4 * dt
            moving = True
            if abs(self.z) > 300:
                self.patrol_dir *= -1
        if near:
            self.walk_phase += dt * (9.0 if chase else 6.5)
            self.pose(moving, run=chase, armed=chase)


class PoliceCar(Car):
    def __init__(self, position):
        super().__init__(position, (0.07, 0.08, 0.12, 1.0), 'sedan', police=True)
        self.red = Entity(parent=self, model='cube', position=(-0.42, 1.68, -0.2), scale=(0.5, 0.16, 0.28), color=Vec4(1.0, 0.05, 0.05, 1.0), unlit=True)
        self.blue = Entity(parent=self, model='cube', position=(0.42, 1.68, -0.2), scale=(0.5, 0.16, 0.28), color=Vec4(0.05, 0.35, 1.0, 1.0), unlit=True)
        self.siren, self.hp, self.chase_speed = 0.0, 120, 25.0
        self.fire_cd = random.uniform(1.0, 2.0)
        self.siren_snd = Audio('siren.wav', loop=True, autoplay=True, volume=0.0)       # крутится всегда, громкость 0 пока тихо
        try:
            self.siren_snd.pitch = random.uniform(0.94, 1.08)                           # чтобы две сирены не звучали в унисон
        except Exception:
            pass

    def set_siren(self, vol):
        try:
            if abs(self.siren_snd.volume - vol) > 0.01:
                self.siren_snd.volume = vol
        except Exception:
            pass

    def respawn_on_road(self):
        """Вернуть машину на ближайшую полосу проспекта (если оказалась в воде/здании)."""
        xa = min(AVE_X, key=lambda a: abs(a - self.x))
        going_pos = self.forward.z >= 0
        self.position = Vec3(xa + (4.5 if going_pos else -4.5), 0.0, clampf(self.z, -300, 300))
        self.rotation_y = 0 if going_pos else 180
        self.speed = 0.0

    def take_damage(self, dmg):
        self.hp -= dmg
        if gs['wanted_level'] < 2:
            set_wanted(2)
        if self.hp <= 0:
            self.hp = 120
            self.position = Vec3(-5.0, 0.0, -300)
            self.speed = 0.0
            gs['money'] += 100
            update_hud()
            show_hint("Патрульная машина выведена из строя! +$100")

    def tick_police(self, dt, target, near):
        if near != self.enabled:
            self.enabled = near
        d_t = dxz(self.position, target)
        if gs['wanted_level'] > 0 and d_t < 210 and not gs['paused']:
            vol = (1.0 - d_t / 210.0) ** 1.6 * 0.7
            self.set_siren(vol * (0.3 if gs['inside_house'] else 1.0))
        else:
            self.set_siren(0.0)
        if near:
            self.siren += dt * (14 if gs['wanted_level'] > 0 else 10)
            if int(self.siren) % 2 == 0:
                self.red.color, self.blue.color = Vec4(1, 0.05, 0.05, 1), Vec4(0.05, 0.05, 0.25, 1)
            else:
                self.red.color, self.blue.color = Vec4(0.25, 0.05, 0.05, 1), Vec4(0.0, 0.9, 1.0, 1)
        if gs['inside_house']:
            return
        if ground_y(self.x, self.z) < -0.3 or hits_building(self.x, self.z, 0.5):       # защита: вода/здание
            self.respawn_on_road()
        chase = gs['wanted_level'] > 0 and ground_y(target.x, target.z) > -0.3
        if chase and gs['wanted_level'] >= 2 and near and 6.0 < d_t < 60 and gs['handcuffed_timer'] <= 0:
            self.fire_cd -= dt
            if self.fire_cd <= 0:
                self.fire_cd = random.uniform(1.0, 1.5) if gs['wanted_level'] >= 3 else random.uniform(1.5, 2.2)
                src = self.position + Vec3(0, 1.3, 0) + self.forward * 1.6
                tgt = Vec3(target.x, target.y + (0.9 if not gs['in_car'] else 0.8), target.z)
                if los_clear(src, tgt):
                    enemy_fire(src, tgt, gs['pvel'], 0.08, 7, volume=0.6)
        if chase:
            look_xz(self, target)
            want = self.chase_speed + gs['wanted_level'] * 3
            if dxz(self.position, target) > 4.2:
                self.speed += clampf(want - self.speed, -10 * dt, 6.0 * dt)
                f = self.forward
                slide_move(self, f.x * self.speed * dt, f.z * self.speed * dt, 2.2)
            else:
                self.speed *= 0.9
                if gs['handcuffed_timer'] <= 0:
                    cuff_player(150 * gs['wanted_level'])
                    self.position = Vec3(-5.0, 0.0, -290)
        else:                                                   # патруль строго по полосе проспекта
            going_pos = self.forward.z >= 0
            self.rotation_y = 0 if going_pos else 180
            xa = min(AVE_X, key=lambda a: abs(a - self.x))
            self.x = lerp(self.x, xa + (4.5 if going_pos else -4.5), min(1.0, dt * 1.5))
            self.speed += clampf(12 - self.speed, -10 * dt, 3.0 * dt)
            nz = self.z + self.forward.z * self.speed * dt
            if abs(nz) > 318 or not walk_ok(self.x, nz, 1.0):
                self.rotation_y += 180
                self.speed = 0.0
            else:
                self.z = nz


WALK_LANES = []
for _xa in AVE_X:
    for _sg in (-1, 1):
        WALK_LANES.append(('z', _xa + _sg * 12.5, -315.0, 315.0))
for _zs in ST_Z:
    for _sg in (-1, 1):
        WALK_LANES.append(('x', _zs + _sg * 12.5, -205.0, 205.0))


class Pedestrian(Person):
    def __init__(self, lane=None, area=None, look=None, beach=None, base_y=None):
        beach = (area is not None) if beach is None else beach
        if look is None:
            look = (random.choice(SHIRTS), random.choice(PANTS), random.choice(SKINS), random.choice(HAIRS), random_style(beach))
        super().__init__(*look)
        self.lane, self.area = lane, area
        self.speed = random.uniform(1.4, 2.4)
        self.dir = random.choice([1, -1])
        self.dir_timer = 0.0
        self.base_y = base_y if base_y is not None else (0.0 if area else 0.14)
        if area:
            x0, x1, z0, z1 = area
            self.position = Vec3(random.uniform(x0, x1), self.base_y, random.uniform(z0, z1))
        else:
            ax, c, lo, hi = lane
            t = random.uniform(lo, hi)
            self.position = Vec3(c, self.base_y, t) if ax == 'z' else Vec3(t, self.base_y, c)
        self.mvx = self.mvz = 0.0
        self.pick_direction()

    def pick_direction(self):
        if self.area:
            a = random.uniform(0, math.tau)
            self.mvx, self.mvz = math.cos(a), math.sin(a)
        else:
            if random.random() < 0.25:
                self.dir = -self.dir
            if self.lane[0] == 'z':
                self.mvx, self.mvz = random.uniform(-0.1, 0.1), float(self.dir)
            else:
                self.mvx, self.mvz = float(self.dir), random.uniform(-0.1, 0.1)
        self.rotation_y = math.degrees(math.atan2(self.mvx, self.mvz))
        self.dir_timer = random.uniform(3.0, 8.0)

    def tick(self, dt, near):
        self.x += self.mvx * self.speed * dt
        self.z += self.mvz * self.speed * dt
        self.dir_timer -= dt
        out = False
        if self.area:
            x0, x1, z0, z1 = self.area
            if not (x0 < self.x < x1 and z0 < self.z < z1):
                self.x, self.z = clampf(self.x, x0, x1), clampf(self.z, z0, z1)
                out = True
        else:
            ax, c, lo, hi = self.lane
            along = self.z if ax == 'z' else self.x
            lat = self.x if ax == 'z' else self.z
            if abs(lat - c) > 2.0:
                if ax == 'z':
                    self.x = clampf(self.x, c - 2.0, c + 2.0)
                else:
                    self.z = clampf(self.z, c - 2.0, c + 2.0)
                out = True
            if along < lo or along > hi:
                self.dir = -self.dir
                if ax == 'z':
                    self.z = clampf(self.z, lo, hi)
                else:
                    self.x = clampf(self.x, lo, hi)
                out = True
        if near:                                            # обходим столбы, деревья и стены
            nx, nz = obstacle_push(self.x, self.z, self.base_y, 0.3)
            if abs(nx - self.x) + abs(nz - self.z) > 1e-4:
                self.x, self.z = nx, nz
                self.dir_timer = min(self.dir_timer, 0.8)
        if out or self.dir_timer <= 0:
            self.pick_direction()
        if near != self.enabled:
            self.enabled = near
        if near:
            self.walk_phase += dt * self.speed * 4.0
            self.pose(True)
            self.y = self.base_y + abs(math.cos(self.walk_phase)) * 0.03


class Katyushko(Pedestrian):
    """Особый прохожий с надписью *катюшко*: гуляет по тротуарам всей карты, на перекрёстках сворачивает."""

    def __init__(self):
        super().__init__(lane=random.choice(WALK_LANES),
                         look=((0.96, 0.38, 0.68, 1.0), (0.95, 0.95, 0.98, 1.0), SKINS[3], HAIRS[3], 'long short'))
        self.speed = 2.0
        self.turn_cd = 4.0
        self.label = Text(text='*катюшко*', parent=self, position=(0, 2.45, 0), origin=(0, 0), scale=14,
                          billboard=True, color=Vec4(1.0, 0.45, 0.85, 1.0))

    def tick(self, dt, near):
        super().tick(dt, near)
        self.turn_cd -= dt
        if self.turn_cd > 0:
            return
        ax = self.lane[0]
        if ax == 'z' and abs(self.x) <= 204:
            for zs in ST_Z:
                for sg in (-1, 1):
                    if abs(self.z - (zs + sg * 12.5)) < 0.8 and random.random() < 0.7:
                        self.lane = ('x', zs + sg * 12.5, -205.0, 205.0)
                        self.dir = random.choice([1, -1])
                        self.pick_direction()
                        self.turn_cd = 8.0
                        return
        elif ax == 'x' and abs(self.z) <= 314:
            for xa in AVE_X:
                for sg in (-1, 1):
                    if abs(self.x - (xa + sg * 12.5)) < 0.8 and random.random() < 0.7:
                        self.lane = ('z', xa + sg * 12.5, -315.0, 315.0)
                        self.dir = random.choice([1, -1])
                        self.pick_direction()
                        self.turn_cd = 8.0
                        return


pedestrians = [Pedestrian(lane=random.choice(WALK_LANES)) for _ in range(70)]      # если тормозит - уменьшите числа
pedestrians += [Pedestrian(area=(226, 262, -300, 300)) for _ in range(28)]          # пляж
pedestrians += [Pedestrian(area=(350, 450, 185, 275)) for _ in range(12)]           # Пальмовый риф
pedestrians += [Pedestrian(area=(358, 383, -270, -210), beach=False) for _ in range(6)]    # двор особняка
pedestrians += [Pedestrian(area=(-466, -448, 95, 145), beach=False) for _ in range(3)]     # скала с маяком
pedestrians += [Pedestrian(area=(-182, -118, 113, 128), beach=False, base_y=0.15) for _ in range(10)]   # парк
katyushko = Katyushko()
pedestrians.append(katyushko)
police_officers = [PoliceOfficer((12.5, 0.14, -60)), PoliceOfficer((-12.5, 0.14, 40)), PoliceOfficer((87.5, 0.14, 85)), PoliceOfficer((-87.5, 0.14, -120))]

# ---------- транспорт ----------
PAINTS = [(0.88, 0.14, 0.32, 1.0), (0.75, 0.76, 0.80, 1.0), (0.86, 0.70, 0.12, 1.0), (0.14, 0.55, 0.82, 1.0), (0.85, 0.38, 0.12, 1.0),
          (0.30, 0.80, 0.45, 1.0), (0.62, 0.30, 0.85, 1.0), (0.95, 0.95, 0.98, 1.0), (0.12, 0.12, 0.14, 1.0)]
cars = [Car((4.5, 0.0, -30), (0.88, 0.14, 0.32, 1.0), 'sport')]                # машина игрока рядом со стартом
for _xa in (-100, 0, 100):
    for _ln in (1, -1):
        for _k in range(2):
            zc = random.uniform(-300, 300) if _k == 0 else random.uniform(-300, 300)
            if _xa == 0 and _ln == 1 and abs(zc + 30) < 40:
                zc += 90
            cars.append(Car((_xa + 4.5 * _ln, 0.0, zc), random.choice(PAINTS), random.choice(['sedan', 'sedan', 'sport', 'suv']), True, _ln))
for _i in range(16):                                                              # припаркованные
    xa = random.choice(AVE_X)
    sg = random.choice([-1, 1])
    for _t in range(10):
        zc = random.uniform(-300, 300)
        if all(abs(zc - zs) > 22 for zs in ST_Z):
            break
    pc = Car((xa + sg * 8.4, 0.0, zc), random.choice(PAINTS), random.choice(['sedan', 'sport', 'suv']))
    pc.rotation_y = 0 if sg > 0 else 180
    cars.append(pc)
# кортеж: тип лодки, краска, позиция, поворот
BOAT_SPOTS = [
    ('yacht', (0.12, 0.30, 0.60, 1.0), (305, -0.2, -64.2), 90), ('speedboat', (0.90, 0.20, 0.25, 1.0), (305, -0.2, -55.8), 90),
    ('yacht', (0.60, 0.12, 0.20, 1.0), (300, -0.2, 55.8), 90), ('speedboat', (0.95, 0.75, 0.15, 1.0), (300, -0.2, 64.2), 90),
    ('yacht', (0.10, 0.45, 0.40, 1.0), (344, -0.2, -245.0), 270), ('speedboat', (0.30, 0.30, 0.34, 1.0), (344, -0.2, -235.0), 270),
    ('yacht', (0.80, 0.50, 0.10, 1.0), (328, -0.2, 235.4), 270), ('speedboat', (0.15, 0.55, 0.85, 1.0), (328, -0.2, 194.6), 270),
    ('speedboat', (0.85, 0.85, 0.20, 1.0), (-394, -0.2, 110.2), 90),
]
boats = []
for (_k, _c, _p, _r) in BOAT_SPOTS:
    _b = Car(Vec3(*_p), _c, _k, kind='boat')
    _b.rotation_y = _r
    boats.append(_b)
# раздвигаем машины, случайно припаркованные одна в другой
for _i, _a in enumerate(cars):
    if _a.is_traffic:
        continue
    for _try in range(8):
        if not any(not _b.is_traffic and abs(_b.x - _a.x) < 2.4 and abs(_b.z - _a.z) < 5.2 for _b in cars[:_i]):
            break
        _a.z += 5.5
vehicles = cars + boats
police_cars = [PoliceCar((-5.0, 0.0, -190)), PoliceCar((5.0, 0.0, 210))]
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setblocking(False)

# =====================================================================================
#  13. ЗАДАНИЯ, GPS, СЮЖЕТ, МИНИКАРТА
# =====================================================================================
gps_locations = [
    ("Выкл", None), ("Даунтаун", Vec3(0, 0.2, 0)), ("Бруклин (север)", Vec3(-50, 0.2, -200)), ("Бруклин (юг)", Vec3(50, 0.2, 200)),
    ("Мидтаун", Vec3(-100, 0.2, 100)), ("Пляж", Vec3(245, 0.2, 20)), ("Лес и домик", Vec3(-260, 0.2, -30)),
    ("Магазин", Vec3(12, 0.2, 22)), ("Остров Особняка", Vec3(384, 0.2, -240)), ("Пальмовый риф", Vec3(400, 0.2, 230)),
    ("Маяк", Vec3(-440, 0.2, 120)), ("Яхт-пирс", Vec3(270, 0.2, -60)),
]
story_quests = [
    ("Глава 1: Первый ветер Майами", "Дойдите до магазина [B] на проспекте", Vec3(12, 0.2, 22), 150),
    ("Глава 2: Закат на побережье", "Доберитесь до пляжа у океана", Vec3(245, 0.2, 20), 250),
    ("Глава 3: Шёпот сосен", "Найдите домик в западном лесу", Vec3(-260, 0.2, -30), 350),
    ("Глава 4: Бруклинские улицы", "Доберитесь до перекрёстка на севере", Vec3(-100, 0.2, -200), 500),
    ("Глава 5: Сердце города", "Площадь в центре Даунтауна", Vec3(0, 0.2, 0), 800),
    ("Глава 6: Остров магната", "Возьмите яхту на пирсе и доплывите до особняка", Vec3(384, 0.2, -240), 2000),
]


def make_beam(col, w):
    e = Entity(model='cylinder', position=(0, -50, 0), scale=(w, 44, w), color=col, unlit=True, enabled=False)
    e.setTransparency(TransparencyAttrib.M_alpha)
    e.setDepthWrite(False)
    return e


mission_marker = make_beam(Vec4(1.0, 0.84, 0.0, 0.40), 4.5)
gps_marker = make_beam(Vec4(0.15, 0.75, 1.0, 0.38), 5.0)
story_marker = make_beam(Vec4(0.85, 0.20, 0.95, 0.42), 5.4)

MM_W = 0.30
MM_H = MM_W * (WORLD_Z1 - WORLD_Z0) / (WORLD_X1 - WORLD_X0)
MM_CX, MM_CY = -0.875 + MM_W / 2, 0.485 - MM_H / 2


def gen_minimap():
    S = 0.5
    W, H = int((WORLD_X1 - WORLD_X0) * S), int((WORLD_Z1 - WORLD_Z0) * S)
    img = Image.new('RGB', (W, H), (24, 100, 150))
    d = ImageDraw.Draw(img)

    def rect(x0, x1, z0, z1, col):
        d.rectangle([(x0 - WORLD_X0) * S, (WORLD_Z1 - z1) * S, (x1 - WORLD_X0) * S, (WORLD_Z1 - z0) * S], fill=col)
    for (x0, x1, z0, z1) in LAND_RECTS:
        rect(x0 - 3, x1 + 3, z0 - 3, z1 + 3, (60, 150, 190))
        rect(x0, x1, z0, z1, (214, 196, 140))
    for r in (MANSION_ISL, PALM_ISL, ROCK_ISL):
        rect(r[0] + 10, r[1] - 10, r[2] + 10, r[3] - 10, (60, 130, 56))
    rect(-330, -215, -330, 330, (48, 110, 50))
    rect(-215, 222, -330, 330, (92, 92, 100))
    cols = {'downtown': (236, 206, 120), 'midtown': (190, 176, 150), 'brooklyn': (176, 112, 84), 'park': (60, 150, 60)}
    xs = [(-200, -100), (-100, 0), (0, 100), (100, 200)]
    zs = [(-330, -200), (-200, -100), (-100, 0), (0, 100), (100, 200), (200, 330)]
    for ix, (xa, xb) in enumerate(xs):
        for iz, (za, zb) in enumerate(zs):
            rect(xa + 10, xb - 10, -326 if iz == 0 else za + 10, 326 if iz == 5 else zb - 10, cols[city_block_kind(ix, iz)])
    for (x0, x1, z0, z1) in PIERS:
        rect(x0, x1, z0, z1, (130, 96, 64))
    img.save(MINIMAP_PATH)


try:
    gen_minimap()
except Exception as ex:
    print('Миникарта не создана:', ex)

Entity(parent=camera.ui, model='quad', position=(MM_CX, MM_CY, 0.01), scale=(MM_W + 0.008, MM_H + 0.008), color=Vec4(0.0, 0.9, 1.0, 0.9))
Entity(parent=camera.ui, model='quad', texture=MINIMAP_PATH, position=(MM_CX, MM_CY, 0), scale=(MM_W, MM_H))


def world_to_minimap(pos):
    nx = clampf((pos.x - WORLD_X0) / (WORLD_X1 - WORLD_X0) - 0.5, -0.5, 0.5)
    ny = clampf((pos.z - WORLD_Z0) / (WORLD_Z1 - WORLD_Z0) - 0.5, -0.5, 0.5)
    return Vec3(MM_CX + nx * MM_W, MM_CY + ny * MM_H, -0.02)


def blip(col, size, enabled=True):
    return Entity(parent=camera.ui, model='circle', scale=size, color=col, position=(MM_CX, MM_CY, -0.02), enabled=enabled)


shop_pos = Vec3(12, 0.2, 22)
shop_blip = blip(color.lime, 0.012)
shop_blip.position = world_to_minimap(shop_pos)
mission_blip, gps_blip, story_blip = blip(color.yellow, 0.015, False), blip(color.azure, 0.014, False), blip(color.magenta, 0.016, False)
player_blip = blip(color.cyan, 0.014)
cop_blips = [blip(color.red, 0.011) for _ in police_cars]
mansion_blip = blip(Vec4(1, 0.8, 0.2, 1), 0.012)
mansion_blip.position = world_to_minimap(Vec3(384, 0, -240))
kat_blip = blip(Vec4(1.0, 0.4, 0.8, 1), 0.013)

shop_zone = Entity(model='cylinder', position=(12, 0.2, 22), scale=(3.4, 0.12, 3.4), color=Vec4(0.12, 0.92, 0.45, 0.55), unlit=True)
shop_zone.setTransparency(TransparencyAttrib.M_alpha)
shop_label = Text(text="МАГАЗИН [B]", parent=scene, position=(12, 5.5, 22), origin=(0, 0), scale=22, billboard=True, color=color.lime)


def sync_story_marker():
    idx = gs['story_index']
    if idx >= len(story_quests):
        story_marker.enabled = story_blip.enabled = False
        set_text(story_text, "Сюжет пройден! Вы легенда Майами")
        return
    title, desc, target, reward = story_quests[idx]
    if gs['story_active']:
        story_marker.position = Vec3(target.x, 22, target.z)
        story_marker.enabled = story_blip.enabled = True
        set_text(story_text, f"{title}: {desc} (${reward})")
    else:
        story_marker.enabled = story_blip.enabled = False
        set_text(story_text, f"Сюжет [K] ({title}): нажмите [K] для старта")


def advance_story():
    if gs['story_index'] >= len(story_quests):
        return
    if not gs['story_active']:
        gs['story_active'] = True
        sync_story_marker()
        show_hint("Сюжетная цель отмечена фиолетовым лучом")
    else:
        t = story_quests[gs['story_index']][2]
        show_hint(f"Цель: X={int(t.x)}, Z={int(t.z)}")


def random_free_point():
    for _ in range(60):
        x = random.choice(AVE_X) + random.choice([-12.5, 12.5])
        z = random.randint(-300, 300)
        return x, z
    return 12.5, 0


def start_new_mission():
    if gs['mission_active']:
        return
    x, z = random_free_point()
    mission_marker.position = Vec3(x, 22, z)
    mission_marker.enabled = True
    gs['mission_active'] = True
    gs['mission_reward'] = random.randint(100, 1000)
    set_text(mission_text, f"Заказ [M]: до луча (${gs['mission_reward']})")


def cycle_gps():
    gs['gps_index'] = (gs['gps_index'] + 1) % len(gps_locations)
    name, pos = gps_locations[gs['gps_index']]
    set_text(gps_text, f"GPS [G]: {name}")
    if pos is not None:
        gps_marker.position = Vec3(pos.x, 22, pos.z)
        gps_marker.enabled = gps_blip.enabled = True
    else:
        gps_marker.enabled = gps_blip.enabled = False


# =====================================================================================
#  14. РАДИО, МАГАЗИН, ПАУЗА
# =====================================================================================
radio_stations = [
    ("Выкл", None),
    ("Flash FM (80s Pop)", Audio('flash_fm.wav', loop=True, autoplay=False)),
    ("Vice Wave (Synthwave)", Audio('vice_wave.wav', loop=True, autoplay=False)),
    ("Ocean Lounge (Chill)", Audio('ocean_lounge.wav', loop=True, autoplay=False)),
    ("Neon Pulse (Electro)", Audio('neon_pulse.wav', loop=True, autoplay=False)),
]


def switch_radio():
    cur = radio_stations[gs['radio_index']][1]
    if cur:
        cur.stop()
    gs['radio_index'] = (gs['radio_index'] + 1) % len(radio_stations)
    name, new = radio_stations[gs['radio_index']]
    set_text(radio_text, f"Радио: {name}")
    if new and gs['in_car']:
        new.play()


shop_panel = Entity(parent=camera.ui, model='quad', scale=(0.76, 0.72), color=Vec4(0.06, 0.06, 0.11, 0.94), enabled=False)
Text(parent=shop_panel, text="МАГАЗИН МАЙАМИ", position=(0, 0.41), origin=(0, 0), scale=2, color=color.cyan)


def apply_upgrades():
    player.speed = player_base_speed * gs['speed_boost']
    glasses_overlay.enabled = gs['has_neon_glasses']
    for c in cars:
        c.max_speed = c.base_top + (16.0 if gs['turbo'] else 0.0)
        c.accel = c.base_accel * (1.25 if gs['turbo'] else 1.0)
        if gs['turbo'] and c.car_type in ('sedan', 'sport', 'suv') and not c.police:
            if getattr(c, '_gold', False) is False:
                c.repaint((0.88, 0.70, 0.12, 1.0))
                c._gold = True


def buy_sneakers():
    if gs['money'] >= 200 and gs['speed_boost'] == 1.0:
        gs['money'] -= 200
        gs['speed_boost'] = 1.6
        apply_upgrades(); update_hud(); save_game()
        btn_sneakers.text = "Куплено!"


def buy_glasses():
    if gs['money'] >= 450 and not gs['has_neon_glasses']:
        gs['money'] -= 450
        gs['has_neon_glasses'] = True
        apply_upgrades(); update_hud(); save_game()
        btn_glasses.text = "Куплено!"


def buy_turbo():
    if gs['money'] >= 800 and not gs['turbo']:
        gs['money'] -= 800
        gs['turbo'] = True
        apply_upgrades(); update_hud(); save_game()
        btn_turbo.text = "Установлено!"


def buy_bribe():
    if gs['money'] >= 100 and gs['wanted_level'] > 0:
        gs['money'] -= 100
        set_wanted(0); update_hud(); save_game()


btn_sneakers = Button(parent=shop_panel, text="Кроссовки для бега ($200)", position=(0, 0.22), scale=(0.76, 0.12), color=color.azure, on_click=buy_sneakers)
btn_glasses = Button(parent=shop_panel, text="Неоновые очки ($450)", position=(0, 0.06), scale=(0.76, 0.12), color=color.magenta, on_click=buy_glasses)
btn_turbo = Button(parent=shop_panel, text="Золотой тюнинг авто ($800)", position=(0, -0.10), scale=(0.76, 0.12), color=color.orange, on_click=buy_turbo)
btn_bribe = Button(parent=shop_panel, text="Подкупить полицию / Снять розыск ($100)", position=(0, -0.26), scale=(0.76, 0.12), color=color.red, on_click=buy_bribe)
if gs['speed_boost'] > 1.0:
    btn_sneakers.text = "Куплено!"
if gs['has_neon_glasses']:
    btn_glasses.text = "Куплено!"
if gs['turbo']:
    btn_turbo.text = "Установлено!"


def refresh_player_enabled():
    locked = gs['shop_open'] or gs['paused'] or not gs['started']
    player.enabled = (not locked) and (not gs['in_car'])
    mouse.locked = not (gs['shop_open'] or gs['paused']) and gs['started']
    crosshair.enabled = gs['started'] and not locked and gs['camera_mode'] != 2 and gs['weapon'] != 0


def toggle_shop():
    if gs['paused']:
        return
    close_wheel(False)
    gs['shop_open'] = not gs['shop_open']
    shop_panel.enabled = gs['shop_open']
    refresh_player_enabled()


pause_panel = Entity(parent=camera.ui, model='quad', scale=(0.5, 0.42), color=Vec4(0.05, 0.05, 0.10, 0.92), enabled=False)
Text(parent=pause_panel, text="ПАУЗА", position=(0, 0.36), origin=(0, 0), scale=3, color=color.cyan)


def toggle_pause():
    if not gs['started']:
        return
    gs['paused'] = not gs['paused']
    pause_panel.enabled = gs['paused']
    if gs['paused']:
        close_wheel(False)
        for _pc in police_cars:
            _pc.set_siren(0.0)
        save_game()
    refresh_player_enabled()


Button(parent=pause_panel, text="Продолжить", position=(0, 0.08), scale=(0.7, 0.2), color=color.azure, on_click=toggle_pause)
Button(parent=pause_panel, text="Выйти из игры", position=(0, -0.22), scale=(0.7, 0.2), color=color.red, on_click=lambda: (save_game(), application.quit()))

# =====================================================================================
#  15. СЕТЬ (UDP)
# =====================================================================================
known_peers = {}


class RemotePlayer(Person):
    def __init__(self, position):
        super().__init__((0.25, 0.75, 1.0, 1.0), (0.15, 0.85, 0.45, 1.0), SKINS[3], HAIRS[1], 'short', position=position)
        self.car_vis = Entity(parent=self, model=build_car_mesh('sport', (0.25, 0.75, 1.0, 1.0)), unlit=True, enabled=False)
        self.car_vis.setTwoSided(True)

    def set_in_car(self, v):
        self.car_vis.enabled = v
        for p in self.parts:
            p.enabled = not v
        if not v:
            self.gun.enabled = False


def current_pos_rot():
    if gs['in_car'] and gs['current_car']:
        c = gs['current_car']
        return c.position, c.rotation_y
    return player.position, player.rotation_y


def send_net_packet(addr):
    pos, rot = current_pos_rot()
    payload = {'id': gs['player_id'], 'x': round(float(pos.x), 2), 'y': round(float(pos.y), 2), 'z': round(float(pos.z), 2),
               'ry': round(float(rot), 1), 'in_car': bool(gs['in_car'])}
    try:
        sock.sendto(json.dumps(payload).encode('utf-8'), addr)
    except OSError:
        pass


def update_network(dt):
    role = gs['net_role']
    if role == 'solo' or not gs['started']:
        return
    now = time.time()
    gs['net_send_timer'] += dt
    if gs['net_send_timer'] >= 0.05:
        gs['net_send_timer'] = 0.0
        if role == 'host':
            for info in known_peers.values():
                if 'addr' in info:
                    send_net_packet(info['addr'])
        elif role == 'client':
            send_net_packet((gs['host_ip'], NET_PORT))
    for _ in range(32):
        try:
            raw, addr = sock.recvfrom(4096)
        except (BlockingIOError, OSError):
            break
        try:
            msg = json.loads(raw.decode('utf-8'))
        except Exception:
            continue
        pid = msg.get('id')
        if not pid or pid == gs['player_id']:
            continue
        if pid not in known_peers:
            known_peers[pid] = {'last_seen': now, 'body': RemotePlayer((0, 0, -15)), 'blip': blip(color.magenta, 0.014)}
        peer = known_peers[pid]
        peer['last_seen'] = now
        if role == 'host':
            peer['addr'] = addr
        body = peer['body']
        body.position = Vec3(msg.get('x', 0), msg.get('y', 0), msg.get('z', -15))
        body.rotation_y = msg.get('ry', 0)
        body.set_in_car(bool(msg.get('in_car', False)))
        body.walk_phase += dt * 8
        body.pose(not msg.get('in_car', False))
        peer['blip'].position = world_to_minimap(body.position)
        if role == 'host':
            for oid, info in known_peers.items():
                if oid != pid and 'addr' in info:
                    try:
                        sock.sendto(raw, info['addr'])
                    except OSError:
                        pass
    for k in [k for k, v in known_peers.items() if now - v['last_seen'] > 5.0]:
        destroy(known_peers[k]['body'])
        destroy(known_peers[k]['blip'])
        del known_peers[k]


# =====================================================================================
#  16. ЛОББИ
# =====================================================================================
lobby_panel = Entity(parent=camera.ui, model='quad', scale=(0.82, 0.80), color=Vec4(0.06, 0.06, 0.12, 0.88))
Text(parent=lobby_panel, text="MIAMI VICE", position=(0, 0.45), origin=(0, 0), scale=3.2, color=color.magenta)
Text(parent=lobby_panel, text="Сетевой режим", position=(0, 0.38), origin=(0, 0), scale=1.3, color=color.cyan)
ip_field = InputField(parent=lobby_panel, position=(0, 0.02), scale=(0.68, 0.09), default_value="127.0.0.1")
try:
    ip_field.text = "127.0.0.1"
except Exception:
    pass
Text(parent=lobby_panel, text="IP хоста (для входа друга):", position=(0, 0.10), origin=(0, 0), scale=1.05, color=color.light_gray)


def start_game(role):
    gs['net_role'] = role
    gs['started'] = True
    lobby_panel.enabled = False
    player.position = START_POS
    refresh_player_enabled()
    apply_upgrades()
    update_hud()
    sync_story_marker()
    camera.parent = player.camera_pivot
    apply_camera_mode()
    gs['cull_timer'] = 99
    if role == 'host':
        try:
            sock.bind(('0.0.0.0', NET_PORT))
            set_text(net_status_text, f"Сеть: Хост (порт {NET_PORT})")
            net_status_text.color = color.lime
        except OSError as ex:
            set_text(net_status_text, f"Ошибка порта: {ex}")
            net_status_text.color = color.red
    elif role == 'client':
        gs['host_ip'] = (ip_field.text or '').strip() or '127.0.0.1'
        set_text(net_status_text, f"Сеть: Клиент -> {gs['host_ip']}")
        net_status_text.color = color.cyan
    else:
        set_text(net_status_text, "Сеть: Одиночная")


def reset_save():
    gs.update({'money': 200, 'story_index': 0, 'speed_boost': 1.0, 'has_neon_glasses': False, 'turbo': False})
    save_game()
    update_hud()
    btn_sneakers.text, btn_glasses.text, btn_turbo.text = "Кроссовки для бега ($200)", "Неоновые очки ($450)", "Золотой тюнинг авто ($800)"


Button(parent=lobby_panel, text="Играть одному", position=(0, 0.26), scale=(0.68, 0.10), color=color.azure, on_click=lambda: start_game('solo'))
Button(parent=lobby_panel, text="Создать комнату (Хост)", position=(0, -0.12), scale=(0.68, 0.10), color=color.lime, on_click=lambda: start_game('host'))
Button(parent=lobby_panel, text="Войти по IP", position=(0, -0.25), scale=(0.68, 0.10), color=color.magenta, on_click=lambda: start_game('client'))
Button(parent=lobby_panel, text="Сбросить сохранение", position=(0, -0.38), scale=(0.68, 0.07), color=color.dark_gray, on_click=reset_save)

# =====================================================================================
#  17. КАМЕРА, ПЛАВАНИЕ, ДОМА, ТРАНСПОРТ
# =====================================================================================
def apply_camera_mode():
    mode = gs['camera_mode']
    if gs['in_car']:
        camera.parent = scene
    elif mode in (0, 1):
        camera.parent = player.camera_pivot
        camera.position = (0, 0, 0) if mode == 0 else (0.7, 0.4, -5.0)
        camera.rotation = (0, 0, 0)
    else:
        camera.parent = scene
    player.mouse_sensitivity = Vec2(0, 0) if (mode == 2 or gs['wheel_open']) else DEFAULT_SENS
    if mode == 2 and not gs['in_car']:
        player.rotation_y = 0
        player.camera_pivot.rotation_x = 0
    refresh_player_enabled()


def cycle_camera_mode():
    gs['camera_mode'] = (gs['camera_mode'] + 1) % len(camera_mode_names)
    set_text(camera_text, f"Камера [V]: {camera_mode_names[gs['camera_mode']]}")
    apply_camera_mode()


def toggle_fullscreen():
    new = not window.fullscreen
    window.fullscreen = new
    window.borderless = new


TOWER_X, TOWER_Z, TOWER_Y = -440.0, 120.0, 26.86
TOWER_DOOR = Vec3(-436.0, 1.0, 120.0)
WATER_Y = -0.15
water_tint = Entity(parent=camera.ui, model='quad', scale=(2.4, 1.4), color=Vec4(0.0, 0.35, 0.55, 0.22), enabled=False, z=1)
view_state = {'mode': 'normal'}


def set_view(mode):
    """Туман и дальность: обычные, с маяка (видно всю карту) или под водой."""
    if view_state['mode'] == mode:
        return
    view_state['mode'] = mode
    col, dens, far = {'normal': (FOG_COLOR, (150, 580), 620),
                      'tower': (FOG_COLOR, (900, 2200), 1800),
                      'water': ((0.04, 0.30, 0.42), (3, 48), 620)}[mode]
    v = Vec4(col[0], col[1], col[2], 1.0)
    window.color = v
    scene.fog_color = v
    scene.fog_density = dens
    camera.clip_plane_far = far
    sky_entity.enabled = mode != 'water'
    water_tint.enabled = mode == 'water'
    gs['cull_timer'] = 99


def toggle_lighthouse():
    if gs['in_car'] or gs['inside_house'] or gs['handcuffed_timer'] > 0:
        return False
    if gs.get('on_tower'):
        gs['on_tower'] = False
        player.position = Vec3(TOWER_DOOR.x + 0.5, 0.3, TOWER_DOOR.z)
        player.gravity = 1.0
        show_hint("Вы спустились с маяка")
        return True
    if dxz(player.position, TOWER_DOOR) < 3.0 and player.y < 3.0:
        gs['on_tower'] = True
        player.gravity = 0.0
        player.position = Vec3(TOWER_X + 4.2, TOWER_Y, TOWER_Z)
        player.rotation_y = 90
        show_hint("Вы на маяке! Правая кнопка мыши - бинокль, [E] - спуститься", 5.0)
        return True
    return False


def keep_on_tower():
    dx, dz = player.x - TOWER_X, player.z - TOWER_Z
    d = math.hypot(dx, dz) or 1.0
    r = clampf(d, 3.4, 4.8)
    player.x, player.z = TOWER_X + dx / d * r, TOWER_Z + dz / d * r
    player.y = TOWER_Y
    player.grounded = False


def update_swimming(dt):
    if gs['in_car'] or gs['inside_house'] or gs.get('on_tower'):
        gs['swimming'] = False
        return
    gy = ground_y(player.x, player.z)
    if player.y < -1.2 and shore_dist(player.x, player.z) > 0:        # под пирсом - всё ещё вода
        gy = min(gy, -SKIRT_DEPTH)
    if gy >= -0.001:
        gs['swimming'] = False
        if player.gravity == 0.0:
            player.gravity = 1.0
        return
    player.gravity = 0.0
    player.grounded = False                                           # пробел всплывает, а не прыгает
    deep = gy <= DEEP_Y
    gs['swimming'] = deep
    if not deep:
        player.y = lerp(player.y, gy, min(1.0, dt * 10))
        return
    floor = min(DEEP_Y, seabed_y(player.x, player.z))
    locked = gs['shop_open'] or gs['handcuffed_timer'] > 0
    up = 0 if locked else held_keys['space']
    down = 0 if locked else held_keys['c']
    vy = (up - down) * 3.5
    pitch = player.camera_pivot.rotation_x                            # плывём туда, куда смотрим
    if not locked and held_keys['w'] and gs['camera_mode'] != 2 and (pitch > 25 or player.y < -1.6):
        vy -= math.sin(math.radians(pitch)) * 4.0
    if abs(vy) < 0.05:
        if player.y > -1.5:
            target = DEEP_Y + math.sin(time.time() * 4.5) * 0.10     # покачиваемся на поверхности
            player.y = lerp(player.y, target, min(1.0, dt * 6))
        else:
            player.y += 0.25 * dt                                     # медленно всплываем
    else:
        player.y += vy * dt
    player.y = clampf(player.y, floor, DEEP_Y + 0.1)


def resolve_player_collisions():
    """Выталкиваем игрока из мелких объектов, людей и машин."""
    if gs['in_car'] or gs['inside_house'] or gs.get('on_tower'):
        return
    r = 0.4
    x, z = obstacle_push(player.x, player.z, player.y, r)
    for p in pedestrians + police_officers:
        if p.enabled and abs(p.y - player.y) < 1.5 and getattr(p, 'alive', True):
            dx, dz = circle_push(x, z, r, p.x, p.z, 0.3)
            x, z = x + dx, z + dz
    for c in cars + police_cars:
        if c.enabled and -0.8 < player.y < 1.4 and abs(c.x - x) < 5 and abs(c.z - z) < 5:
            f = c.forward
            for off in (-1.4, 0.0, 1.4):
                dx, dz = circle_push(x, z, r, c.x + f.x * off, c.z + f.z * off, 1.05)
                x, z = x + dx, z + dz
    player.x, player.z = x, z


def car_overlap(car, x, z):
    """Насколько кузов в точке (x, z) врезается в объекты и другой транспорт."""
    f = car.forward
    boat = car.kind == 'boat'
    offs, r = ((-3.0, 0.0, 3.0), 1.6) if boat else ((-1.4, 0.0, 1.4), 1.0)
    total = 0.0
    others = [o for o in vehicles + police_cars if o is not car and o.kind == car.kind and abs(o.x - x) < 14 and abs(o.z - z) < 14]
    for off in offs:
        px, pz = x + f.x * off, z + f.z * off
        if not boat:
            nx, nz = obstacle_push(px, pz, 0.2, r, 1.4)
            total += math.hypot(nx - px, nz - pz)
        for o in others:
            of = o.forward
            for oo in offs:
                dx, dz = circle_push(px, pz, r, o.x + of.x * oo, o.z + of.z * oo, r)
                total += math.hypot(dx, dz)
    return total


def update_scenery(dt, t, current_pos):
    under = camera.world_position.y < WATER_Y and not gs['inside_house']
    set_view('water' if under else 'tower' if gs.get('on_tower') else 'normal')
    for e in sea_ents:
        en = dxz(e.chunk_center, current_pos) < 220
        if e.enabled != en:
            e.enabled = en
    for e in fish_schools:
        en = dxz(e.home, current_pos) < 90
        if e.enabled != en:
            e.enabled = en
        if en:
            a = t * 0.35 + e.phase
            e.position = e.home + Vec3(math.cos(a) * 6.0, math.sin(a * 2.3) * 0.5, math.sin(a) * 6.0)
            e.rotation_y = -math.degrees(a)
    for g in gulls:
        a = t * 7.0 / g.rad + g.phase
        g.position = Vec3(g.center[0] + math.cos(a) * g.rad, g.alt + math.sin(a * 3) * 0.8, g.center[1] + math.sin(a) * g.rad)
        g.rotation_y = -math.degrees(a)
        g.scale_y = 1.0 + math.sin(t * 6 + g.phase) * 0.8
    lamp_beam.rotation_y += dt * 35


def update_camera_and_avatar(dt):
    mode = gs['camera_mode']
    on_foot = not gs['in_car']
    show_body = on_foot and mode in (1, 2)
    if avatar.enabled != show_body:
        avatar.enabled = show_body
    show_gun = on_foot and mode == 0 and gs['handcuffed_timer'] <= 0 and gs['weapon'] != 0
    if gun_viewmodel.enabled != show_gun:
        gun_viewmodel.enabled = show_gun
    gun_viewmodel.z = lerp(gun_viewmodel.z, 0.58, min(1.0, dt * 12))
    if gs['muzzle_timer'] > 0:
        gs['muzzle_timer'] -= dt
    muzzle_flash.enabled = gs['muzzle_timer'] > 0
    run = bool(held_keys['left shift'])
    if show_body:
        avatar.position = Vec3(player.x, player.y, player.z)
        avatar.rotation_y = player.rotation_y
        moving = held_keys['w'] or held_keys['a'] or held_keys['s'] or held_keys['d']
        avatar.walk_phase += dt * (10 if run else 7)
        avatar.pose(bool(moving), run=run, swim=gs['swimming'], armed=(gs['handcuffed_timer'] <= 0 and gs['weapon'] != 0))
    if gs['in_car'] and gs['current_car']:
        car = gs['current_car']
        hide_body = (mode == 0 and car.kind == 'car')
        if car.body.enabled == hide_body:
            car.body.enabled = not hide_body
        if mode == 0:
            camera.position = car.position + Vec3(0, car.cam_h, 0) + car.forward * (0.2 if car.kind == 'car' else car.fp_forward)
            camera.rotation_y = car.rotation_y
            camera.rotation_x = 4
            camera.rotation_z = 0
        elif mode == 1:
            camera.position = lerp(camera.position, car.position - car.forward * car.chase_d + Vec3(0, car.chase_h, 0), min(1.0, dt * 8))
            camera.look_at(car.position + Vec3(0, 1.2, 0))
        else:
            camera.position = lerp(camera.position, car.position + Vec3(0, 42, -6), min(1.0, dt * 8))
            camera.look_at(car.position)
        target_fov = 85 + min(25.0, abs(car.speed) * 0.5)
    else:
        if mode == 2:
            camera.position = lerp(camera.position, player.position + Vec3(0, 28, -3), min(1.0, dt * 8))
            camera.look_at(player.position)
        target_fov = 85 + (8 if run and not gs['swimming'] else 0)
        if gs.get('on_tower') and held_keys['right mouse']:
            target_fov = 25                                        # бинокль
    if abs(camera.fov - target_fov) > 0.2:
        camera.fov = lerp(camera.fov, target_fov, min(1.0, dt * 5))


def toggle_house_entry():
    if gs['in_car']:
        return False
    if not gs['inside_house']:
        for (pos, key) in enterable_doors:
            if dxz(player.position, pos) < 3.5:
                gs['saved_outside_pos'] = Vec3(player.x, max(player.y, 0.5) + 0.3, player.z)
                gs['inside_house'], gs['interior'] = True, key
                gs['swimming'] = False
                player.gravity = 1.0
                player.position = INTERIORS[key]['spawn']
                show_hint("Вы вошли в дом. Нажмите [E] у двери, чтобы выйти" if key == 'apartment' else "Добро пожаловать в особняк! [E] у двери - выйти", 4.0)
                return True
    else:
        it = INTERIORS[gs['interior']]
        if dxz(player.position, it['exit']) < 3.5:
            gs['inside_house'], gs['interior'] = False, None
            player.position = gs['saved_outside_pos']
            show_hint("Вы вышли на улицу")
            return True
    return False


def enter_or_exit_car():
    if not gs['in_car']:
        best, bd = None, 99.0
        for c in vehicles:
            lim = 9.0 if c.kind == 'boat' else 5.5
            d = distance(player.position, c.position)
            if d < lim and d < bd:
                best, bd = c, d
        if best is None:
            return
        gs['in_car'], gs['current_car'], gs['swimming'] = True, best, False
        player.gravity = 1.0
        best.is_traffic = False
        best.set_beam(True)
        player.position = Vec3(best.x, 0.3, best.z)
        cur = radio_stations[gs['radio_index']][1]
        if cur:
            cur.play()
        apply_camera_mode()
        camera.position = best.position - best.forward * best.chase_d + Vec3(0, best.chase_h, 0)
        if best.kind == 'boat':
            show_hint("Вы за штурвалом: W/S - ход, A/D - руль. [E] - выйти и поплавать", 4.0)
    else:
        car = gs['current_car']
        gs['in_car'], gs['current_car'] = False, None
        car.set_beam(False)
        car.body.enabled = True
        car.speed = 0.0
        cur = radio_stations[gs['radio_index']][1]
        if cur:
            cur.stop()
        side = 4.5 if car.kind == 'boat' else 2.8
        spot = car.position + car.left * side
        if car.kind == 'car' and hits_building(spot.x, spot.z, 0.8):          # слева стена - выходим справа
            spot = car.position - car.left * side
        player.position = Vec3(spot.x, 1.5 if car.kind == 'car' else 0.8, spot.z)
        apply_camera_mode()
        camera.fov = 85


def input(key):
    if key == 'f up':
        close_wheel(True)
        return
    if key == 'p':
        toggle_pause()
        return
    if not gs['started'] or gs['paused']:
        return
    if key == 'f' and not gs['shop_open']:
        open_wheel()
        return
    if key in ('1', '2', '3', '4', '5') and not gs['shop_open'] and gs['handcuffed_timer'] <= 0:
        set_weapon(int(key) - 1)
        if gs['wheel_open']:
            wheel_state['hover'] = gs['weapon']
            _wheel_highlight(gs['weapon'])
        return
    if key == 'f11':
        toggle_fullscreen()
    elif key == 'k':
        advance_story()
    elif key == 'm':
        start_new_mission()
    elif key == 'g':
        cycle_gps()
    elif key == 'b':
        toggle_shop()
    elif key == 'v':
        cycle_camera_mode()
    elif key == 'r' and gs['in_car']:
        switch_radio()
    elif key == 'e' and not gs['shop_open']:
        if not toggle_lighthouse() and not toggle_house_entry():
            enter_or_exit_car()


def drive(car, dt):
    """Физика: тяга падает с ростом скорости, плавная педаль, тормоз, ручник, руль зависит от скорости."""
    locked = gs['shop_open'] or gs['handcuffed_timer'] > 0
    w, s, a, d = (0, 0, 0, 0) if locked else (held_keys['w'], held_keys['s'], held_keys['a'], held_keys['d'])
    hb = held_keys['space'] and not locked and car.kind == 'car'
    boat = car.kind == 'boat'
    v = car.speed
    car.throttle += ((1.0 if w else 0.0) - car.throttle) * min(1.0, dt * 2.5)
    if w:
        acc = 12.0 if v < -0.3 else car.accel * max(0.15, car.throttle) * max(0.0, 1.0 - (v / car.max_speed) ** 2)
    elif s:
        acc = -(6.0 if boat else 14.0) if v > 0.3 else -3.0 * max(0.0, 1.0 - (abs(v) / 9.0) ** 2)
    else:
        acc = -math.copysign((2.4 if boat else 1.1) + 0.0007 * v * v, v) if abs(v) > 0.15 else 0.0
    if hb and abs(v) > 0.2:
        acc -= math.copysign(10.0, v)
    prev = v
    v += acc * dt
    if prev > 0 and v < 0 and (not s or hb) and not w:
        v = 0.0
    if not w and not s and abs(v) <= 0.15:
        v = 0.0
    v = clampf(v, -9.0, car.max_speed * 1.02)
    car.speed, car.acc_now = v, acc
    car.steer += ((1.0 if d else 0.0) - (1.0 if a else 0.0) - car.steer) * min(1.0, dt * 5)
    if boat:
        yaw = car.steer * 38.0 * min(1.0, abs(v) / 5.0) * (1 if v >= 0 else -1)
    else:
        delta = math.radians(32.0 + (7.0 - 32.0) * min(1.0, abs(v) / 40.0)) * car.steer
        yr = v / car.wheelbase * math.tan(delta)
        lim = 14.0 / max(abs(v), 0.5)
        yaw = math.degrees(clampf(yr, -lim, lim))
    car.rotation_y += yaw * dt
    if not boat:
        car.body.rotation_x = clampf(-acc * 0.25, -2.5, 2.5)
        car.body.rotation_z = clampf(-car.steer * abs(v) * 0.07, -4.0, 4.0)
    new = car.position + car.forward * v * dt
    bumped = car_overlap(car, new.x, new.z) > car_overlap(car, car.x, car.z) + 1e-3     # выехать из объекта можно
    if not bumped and vehicle_dims_ok(car, new.x, new.z):
        car.x, car.z = new.x, new.z
    else:
        car.speed *= -0.25
    car.x = clampf(car.x, WORLD_X0 + 3, WORLD_X1 - 3)
    car.z = clampf(car.z, WORLD_Z0 + 3, WORLD_Z1 - 3)
    for cop in police_cars:
        if dxz(car.position, cop.position) < 3.5 and abs(car.speed) > 8 and gs['wanted_level'] == 0:
            set_wanted(1)


def update():
    dt = time.dt
    t = time.time()
    sky_entity.position = camera.world_position
    water_entity.texture_offset = (t * 0.020, t * 0.012)
    water_entity2.texture_offset = (-t * 0.015, t * 0.021)
    if not gs['started']:
        gs['lobby_angle'] += dt * 0.10
        a = gs['lobby_angle']
        camera.position = Vec3(math.cos(a) * 210, 85, math.sin(a) * 210)
        camera.look_at(Vec3(0, 25, 0))
        return
    if gs['paused']:
        return
    if gs['shoot_cooldown'] > 0:
        gs['shoot_cooldown'] -= dt
    if gs['hit_cooldown'] > 0:
        gs['hit_cooldown'] -= dt

    cuffed = gs['handcuffed_timer'] > 0
    if cuffed:
        gs['handcuffed_timer'] -= dt
        player.speed = 0
        if gs['handcuffed_timer'] <= 0:
            handcuffs_prop.enabled = False
            set_text(cuffs_text, "")
            apply_upgrades()
    else:
        sp = player_base_speed * gs['speed_boost'] * (1.5 if held_keys['left shift'] else 1.0) * (0.6 if gs['swimming'] else 1.0)
        if abs(player.speed - sp) > 0.01:
            player.speed = sp
    fire_held = bool(held_keys['left mouse']) and mouse.locked and not gs['wheel_open']
    if fire_held and (WEAPONS[gs['weapon']]['auto'] or not gs['fire_prev']):
        fire_weapon()
    gs['fire_prev'] = fire_held
    if gs['wheel_open']:
        update_wheel()

    if not gs['inside_house'] and not gs['in_car']:
        player.x = clampf(player.x, WORLD_X0 + 2, WORLD_X1 - 2)
        player.z = clampf(player.z, WORLD_Z0 + 2, WORLD_Z1 - 2)
        if player.y > -0.05 and ground_y(player.x, player.z) >= 0.0:
            gs['last_safe'] = Vec3(player.x, 1.5, player.z)
        if player.y < -6 and shore_dist(player.x, player.z) == 0:
            player.position = gs.get('last_safe', START_POS)
            show_hint("Вы упали за карту: возвращаем на землю", 2.0)

    # подсказки
    if gs['hint_timer'] > 0:
        gs['hint_timer'] -= dt
        if gs['hint_timer'] <= 0:
            set_text(hint_text, "")
    elif not gs['in_car'] and not gs['shop_open']:
        msg = ""
        if gs.get('on_tower'):
            msg = "[E] - спуститься, правая кнопка мыши - бинокль"
        elif dxz(player.position, TOWER_DOOR) < 3.0:
            msg = "Нажмите [E], чтобы подняться на маяк"
        elif gs['inside_house']:
            if dxz(player.position, INTERIORS[gs['interior']]['exit']) < 3.5:
                msg = "Нажмите [E], чтобы выйти"
        elif any(dxz(player.position, p) < 3.5 for p, _k in enterable_doors):
            msg = "Нажмите [E], чтобы войти в дом"
        elif any(distance(player.position, c.position) < (9.0 if c.kind == 'boat' else 5.5) for c in vehicles):
            msg = "Нажмите [E], чтобы сесть (в машину или на яхту)"
        elif gs['swimming']:
            msg = "WASD - плыть, [C] - нырять, [Пробел] - всплывать"
        set_text(hint_text, msg)

    # транспорт
    cur = gs['current_car']
    if gs['in_car'] and cur:
        drive(cur, dt)
        set_text(speed_text, f"{int(abs(cur.speed) * 3.6)} км/ч")
    else:
        set_text(speed_text, "")
    current_pos = cur.position if (gs['in_car'] and cur) else player.position
    if gs['prev_pos'] is not None and dt > 0:                       # скорость игрока (для упреждения у полиции)
        gs['pvel'] = lerp(gs['pvel'], (current_pos - gs['prev_pos']) / dt, min(1.0, dt * 6))
    gs['prev_pos'] = Vec3(current_pos)
    if gs['hp'] < 100.0:                                            # медленная регенерация
        gs['hp_timer'] -= dt
        if gs['hp_timer'] <= 0:
            gs['hp'] = min(100.0, gs['hp'] + 4.0 * dt)
            set_hp_ui()
    if gs['hurt_flash'] > 0:
        gs['hurt_flash'] -= dt
        hurt_overlay.enabled = gs['hurt_flash'] > 0
        hurt_overlay.color = Vec4(0.9, 0.05, 0.05, max(0.0, gs['hurt_flash']) * 1.1)

    # чанки города: рисуем только ближние
    gs['cull_timer'] += dt
    if gs['cull_timer'] > 0.4:
        gs['cull_timer'] = 0.0
        for e in chunk_ents:
            en = dxz(e.chunk_center, current_pos) < (2000 if gs.get('on_tower') else 640)
            if e.enabled != en:
                e.enabled = en

    traffic_pts = None
    for c in vehicles:
        if c.kind == 'boat':
            c.bob += dt
            c.body.y = -0.25 + math.sin(c.bob * 1.3) * 0.07
            c.body.rotation_z = math.sin(c.bob * 0.9) * 1.5 + (c.body.rotation_z if c is cur else 0) * 0.0
        elif c.is_traffic and c is not cur:
            if traffic_pts is None:
                traffic_pts = [current_pos] + [o.position for o in cars]
            c.tick_traffic(dt, [p for p in traffic_pts if p is not c.position])
        near = distance(c.position, current_pos) < (1200 if gs.get('on_tower') else 240) or c is cur
        if near != c.enabled:
            c.enabled = near
    min_cop = 9999.0
    for p in pedestrians:
        near = dxz(p.position, current_pos) < 75
        p.tick(dt, near)
        if near and cur and cur.kind == 'car' and gs['hit_cooldown'] <= 0 and abs(cur.speed) > 6 and dxz(p.position, cur.position) < 2.6:
            set_wanted(gs['wanted_level'] + 1)
            gs['hit_cooldown'] = 1.5
            lane = random.choice(WALK_LANES)
            p.position = Vec3(lane[1], 0.14, random.uniform(-250, 250)) if lane[0] == 'z' else Vec3(random.uniform(-190, 190), 0.14, lane[1])
    for o in police_officers:
        o.tick(dt, current_pos, dxz(o.position, current_pos) < 90)
        if o.alive:
            min_cop = min(min_cop, dxz(o.position, current_pos))
    for pc in police_cars:
        pc.tick_police(dt, current_pos, dxz(pc.position, current_pos) < 220)
        min_cop = min(min_cop, dxz(pc.position, current_pos))

    if gs['wanted_level'] > 0 and not cuffed:
        if min_cop > 55 or gs['inside_house'] or ground_y(current_pos.x, current_pos.z) < -0.3:
            gs['wanted_clear_timer'] += dt
            if gs['wanted_clear_timer'] > 10.0:
                set_wanted(gs['wanted_level'] - 1)
        else:
            gs['wanted_clear_timer'] = 0.0

    for b in bullets[:]:
        b.position += b.velocity * dt
        b.life -= dt
        hit = False
        for o in police_officers:
            if o.alive and distance(b.position, o.position + Vec3(0, 1.2, 0)) < 1.35:
                o.take_damage(b.dmg)
                hit = True
                break
        if not hit:
            for pc in police_cars:
                if distance(b.position, pc.position + Vec3(0, 0.8, 0)) < 2.8:
                    pc.take_damage(b.dmg)
                    hit = True
                    break
        if not hit and b.y < building_top_at(b.x, b.z):
            hit = True
        if hit or b.life <= 0 or b.y < -0.5:
            bullets.remove(b)
            destroy(b)

    for b in enemy_bullets[:]:
        b.position += b.velocity * dt
        b.life -= dt
        hit = False
        if cur and gs['in_car']:
            if distance(b.position, cur.position + Vec3(0, 0.9, 0)) < 2.4:
                damage_player(b.dmg * 0.6)                          # кузов частично защищает
                hit = True
        elif distance(b.position, player.position + Vec3(0, 1.0, 0)) < 0.9:
            damage_player(b.dmg)
            hit = True
        if not hit and b.y < building_top_at(b.x, b.z):
            hit = True
        if hit or b.life <= 0 or b.y < -0.5:
            enemy_bullets.remove(b)
            destroy(b)

    if gs.get('on_tower'):
        keep_on_tower()
    update_swimming(dt)
    resolve_player_collisions()
    update_camera_and_avatar(dt)
    update_scenery(dt, t, current_pos)

    if gs['story_active'] and gs['story_index'] < len(story_quests):
        title, _, target, reward = story_quests[gs['story_index']]
        if dxz(current_pos, target) < 5.5:
            gs['money'] += reward
            gs['story_index'] += 1
            gs['story_active'] = False
            update_hud()
            save_game()
            show_hint(f"{title} выполнена! +${reward}. Нажмите [K] для следующей главы", 5.0)
            sync_story_marker()
    if gs['mission_active'] and dxz(current_pos, mission_marker.position) < 5.0:
        gs['money'] += gs['mission_reward']
        set_text(mission_text, f"Готово! +${gs['mission_reward']} ([M])")
        mission_marker.enabled = mission_blip.enabled = False
        gs['mission_active'] = False
        update_hud()
        save_game()

    for m in (mission_marker, gps_marker, story_marker):
        if m.enabled:
            m.rotation_y += dt * 40
    player_blip.position = world_to_minimap(current_pos)
    if gs['mission_active']:
        mission_blip.enabled = True
        mission_blip.position = world_to_minimap(mission_marker.position)
    if gps_marker.enabled:
        gps_blip.position = world_to_minimap(gps_marker.position)
    if story_marker.enabled:
        story_blip.position = world_to_minimap(story_marker.position)
    for i, cop in enumerate(police_cars):
        cop_blips[i].position = world_to_minimap(cop.position)
    kat_blip.position = world_to_minimap(katyushko.position)
    update_network(dt)


camera.parent = scene
apply_upgrades()
sync_story_marker()
set_weapon(1, quiet=True)
set_hp_ui()
app.run()
