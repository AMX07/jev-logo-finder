# /// script
# dependencies = ["pillow>=10"]
# ///
import json, os, sys
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from http.client import HTTPSConnection, HTTPException
from io import BytesIO
from itertools import product
from queue import Queue
from threading import local
from urllib.request import urlopen
from PIL import Image

SIZE, WORKERS = 40, 12
LOGO = "https://framerusercontent.com/images/kcuF2BEp5XaVfkmFB634IPRKQH0.png"
QUESTION = {
    "type": "choice",
    "instructions": ("Does the box contain TypeSafe's logo shown in the reference? "
                     "Compare shape, ignoring color, contrast inversion and size. "
                     "Judge only the box, not the reference."),
    "criteria": {"yes": "The TypeSafe logo is identifiable in the box.",
                 "no": "The box does not contain the TypeSafe logo.",
                 "uncertain": "A possible TypeSafe logo is cut off, so I cannot tell."},
}

def image_part(image):
    buf = BytesIO()
    image.resize((512, 512), Image.Resampling.LANCZOS).save(buf, "PNG")
    url = "data:image/png;base64," + b64encode(buf.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}

def scan(path):
    image = Image.open(path).convert("RGB")
    key = (os.getenv("OPENROUTER_API_KEY") or getpass("OpenRouter API key: ")).strip()
    if not key: sys.exit("Missing API key")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with urlopen(LOGO, timeout=60) as response:
        ref = image_part(Image.open(BytesIO(response.read())).convert("RGB"))
    worker = local()

    def score(x, y):
        tile = image_part(image.crop((x, y, x + SIZE, y + SIZE)))
        state = ["Official TypeSafe logo (reference only):", ref, "Box to examine:", tile]
        body = json.dumps({"model": "typesafe/jev-1.14", "state": state, "questions": {"logo": QUESTION}})
        if not hasattr(worker, "conn"): worker.conn = HTTPSConnection("openrouter.ai", timeout=60)
        for attempt in range(2):
            try:
                worker.conn.request("POST", "/api/v1/decisions", body, headers)
                res = worker.conn.getresponse()
                data = res.read()
                break
            except (OSError, HTTPException):
                worker.conn.close()
                if attempt: raise
        if res.status != 200: raise RuntimeError(f"OpenRouter HTTP {res.status} at {(x, y)}")
        result = json.loads(data)
        answer = result["answers"]["logo"]
        return answer["probabilities"]["yes"], (x, y), answer["choice"], result["usage"]["cost"]

    boxes = [(x, y) for y in range(0, image.height, SIZE) for x in range(0, image.width, SIZE)]
    pool, done = ThreadPoolExecutor(WORKERS), Queue()
    seen, cost = set(), 0
    try:
        while boxes:
            hits, retry = [], set()
            for xy in boxes[:WORKERS]:
                pool.submit(score, *xy).add_done_callback(done.put)
            for i in range(len(boxes)):
                p, (x, y), choice, charge = done.get().result()
                cost += charge
                seen.add((x, y))
                if p > .80: return [(p, (x, y))]
                if p > .60: hits.append((p, (x, y)))
                elif choice == "uncertain": retry.update(product((x-1, x+1), (y-1, y+1)))
                if i + WORKERS < len(boxes):
                    pool.submit(score, *boxes[i + WORKERS]).add_done_callback(done.put)
            if hits: return sorted(hits, reverse=True)
            boxes = [(x, y) for x, y in retry - seen if 0 <= x < image.width and 0 <= y < image.height]
        return []
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        print(f"{len(seen)} responses, cost so far ${cost:.9f}")

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit("Usage: uv run jev_logo.py puzzle.jpeg")
    print("Matches (probability, top-left pixel):", scan(sys.argv[1]))
