"""starlit_roses.py guldastasini brauzerda jonli ko'rsatadi.

Ishga tushirish:  .venv/bin/python starlit_roses_web.py
Python guldasta qismlarini tayyorlaydi, starlit_roses.html ularni WebGL bilan jonlantiradi.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import webbrowser
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"  # pygame oynasi kerak emas, faqat brauzer

import numpy as np
import pygame

import starlit_roses as art

PAGE = Path(__file__).with_name("starlit_roses.html")
BLOOM_STAGES = 9  # atirgul ochilishining nechta bosqichi tayyorlanadi
BUD_OPENING = 0.10
COLOR_RANGE = 1.5  # 1 dan yorqin ranglar ham sig'ishi uchun


class Pack:
    """Hamma rasmlarni bitta ikkilik faylga yig'adi, joylashuvini JSON'da saqlaydi."""

    def __init__(self):
        self.chunks: list[bytes] = []
        self.size = 0

    def add(self, array: np.ndarray) -> int:
        data, start = np.ascontiguousarray(array).tobytes(), self.size
        self.chunks.append(data)
        self.size += len(data)
        return start

    def sprite(self, sprite: art.Sprite) -> dict:
        shine, alpha = sprite.image[:, 3:6], sprite.image[:, 6:]
        color = np.concatenate([(sprite.image[:, :3] + shine) / COLOR_RANGE, alpha], axis=1)
        extra = np.stack([shine @ art.LUMA, sprite.kind / 255.0], axis=1)
        return {
            "w": sprite.width, "h": sprite.height,
            "low": [float(v) for v in sprite.low], "high": [float(v) for v in sprite.high],
            "color": self.add(np.rint(np.clip(color, 0, 1) * 255).astype(np.uint8)),
            "extra": self.add(np.rint(np.clip(extra, 0, 1) * 255).astype(np.uint8)),
        }


def recorded_petals(scene: art.Scene, petals, pack: Pack) -> list[dict]:
    found = []

    def stamp(sprite, spot, fade=1.0, **_):
        found.append({**pack.sprite(sprite), "at": [float(v) for v in spot], "fade": float(fade)})

    scene.stamp = stamp
    try:
        scene._petals(petals)
    finally:
        del scene.stamp
    return found


def rose_stage(number: int, opened: float, detail: float) -> art.Sprite:
    spec = art.ROSES[number]
    return art.build_rose((*spec[:6], opened, *spec[7:]), number, detail)


def build() -> tuple[bytes, bytes]:
    """Birinchi marta sekinroq ishlaydi, keyin tayyor natijani vaqtinchalik papkadan oladi."""
    source = Path(__file__).read_bytes() + Path(art.__file__).read_bytes()
    cache = Path(tempfile.gettempdir()) / f"starlit_roses_{hashlib.sha256(source).hexdigest()[:16]}.bin"
    if cache.exists():
        saved = cache.read_bytes()
        size = int.from_bytes(saved[:8], "little")
        return saved[8:8 + size], saved[8 + size:]
    meta, data = build_parts()
    fresh = cache.with_suffix(f".{os.getpid()}")
    fresh.write_bytes(len(meta).to_bytes(8, "little") + meta + data)
    fresh.replace(cache)
    return meta, data


def build_parts() -> tuple[bytes, bytes]:
    pygame.init()
    pygame.display.set_mode((1, 1))
    painter = art.Painter(art.WIDTH, art.HEIGHT)
    scene, pack = painter.scene, Pack()

    def placed(sprite, place, angle=0.0) -> dict:
        x, y = scene._posed(place)
        return {**pack.sprite(sprite), "at": [float(x), float(y)], "angle": angle + art.BOUQUET_TILT}

    openings = [np.linspace(BUD_OPENING, spec[6], BLOOM_STAGES)[:-1] for spec in art.ROSES]
    jobs = [(number, float(opened)) for number, row in enumerate(openings) for opened in row]
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        built = iter(list(pool.map(rose_stage, *zip(*jobs), [scene.detail] * len(jobs))))

    roses = []
    for number, spec in enumerate(art.ROSES):
        lift = 0.42 * spec[2] * art.unit((spec[3], spec[4], 1.0))[:2]
        stages = [placed(next(built), spec[:2] - lift, spec[8]) for _ in openings[number]]
        stages.append(placed(scene.roses[number], spec[:2] - lift, spec[8]))
        roses.append(stages)

    papers = [placed(p, art.KNOT, art.PAPER_TILTS[i]) for i, p in enumerate((*scene.back, *scene.front))]
    knot = scene._posed(art.KNOT)
    words = {int(kind): [painter.chars.index(c) for c in word] for kind, word in art.WORDS.items()}
    meta = {
        "range": COLOR_RANGE,
        "canvas": list(painter.grid_size), "cell": [painter.cell_w, painter.cell_h],
        "cols": painter.cols, "rows": painter.rows, "samples": list(art.CELL_SAMPLES),
        "view": [art.FRAME_WIDTH * art.VIEW_WIDTH, art.FRAME_WIDTH * art.VIEW_WIDTH * painter.grid_size[1] / painter.grid_size[0]],
        "camera": list(art.CAMERA_CENTER), "knot": [float(v) for v in knot],
        "chars": len(painter.chars), "blank": painter.blank,
        "atlas": pack.add((painter.atlas & 255).astype(np.uint8).transpose(2, 0, 1)),
        "words": words, "strokes": [painter.chars.index(c) for c in art.PAPER_STROKES],
        "edges": [int(v) for v in painter.edge_codes],
        "shapes": [round(float(v), 5) for v in painter.edge_shapes.T.ravel()],
        "roses": roses,
        "buds": [placed(s, spec[:2], spec[8]) for s, spec in zip(scene.buds, art.BUDS)],
        "leaves": [placed(s, spec[0], tilt) for s, spec, tilt in zip(scene.leaves, art.LEAVES, art.LEAF_TILTS)],
        "backPaper": papers[:len(scene.back)], "frontPaper": papers[len(scene.back):],
        "skirt": placed(scene.skirt, art.KNOT), "stems": placed(scene.stems, art.KNOT),
        "lowerStems": placed(scene.lower_stems, art.KNOT), "bow": placed(scene.bow, art.KNOT, art.BOW_TILT),
        "tails": [placed(s, art.KNOT) for s in scene.tails],
        "backPetals": recorded_petals(scene, art.BACK_PETALS, pack),
        "frontPetals": recorded_petals(scene, art.FRONT_PETALS, pack),
        "stars": [list(star) for star in art.SKY_STARS],
        "dots": np.column_stack([scene.dots, scene.dot_size, scene.dot_light, scene.dot_color]).round(4).tolist(),
        "sparkles": np.column_stack([scene.places[scene.sparkle_rose] + scene.sparkle_offset, scene.sparkle_reach]).round(3).tolist(),
        "username": art.USERNAME,
    }
    pygame.quit()
    return json.dumps(meta).encode(), b"".join(pack.chunks)


def serve(port: int, open_browser: bool) -> None:
    print("Guldasta tayyorlanmoqda (birinchi marta biroz kutasiz)...", flush=True)
    meta, data = build()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/":
                body, kind = PAGE.read_bytes(), "text/html; charset=utf-8"
            elif path == "/meta.json":
                body, kind = meta, "application/json"
            elif path == "/sprites.bin":
                body, kind = data, "application/octet-stream"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}"
    print(f"Tayyor: {url}  (to'xtatish: Ctrl+C)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nTo'xtatildi.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Atirgullar guldastasi brauzerda")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-open", action="store_true", help="brauzerni avtomatik ochmaslik")
    options = parser.parse_args()
    serve(options.port, not options.no_open)
