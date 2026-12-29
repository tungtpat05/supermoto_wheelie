"""Decode the packed rider + motorcycle scan in bike coordinates (millimetres)."""
from pathlib import Path
import io
import json
import struct

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/rider-v2"
OUT.mkdir(parents=True, exist_ok=True)
ASSETS = ROOT / "src/assets/glbmodel"


def read_scan():
    data = (ASSETS / "bike/human_sample.glb").read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20+n])

    def read(i, dtype, cols):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        step = np.dtype(dtype).itemsize
        return np.ndarray((a["count"], cols), dtype, data,
                          n+28+v["byteOffset"]+a.get("byteOffset", 0),
                          (v.get("byteStride", step*cols), step))

    node = g["nodes"][0]
    p = (read(0, "<u2", 3)*node["scale"] + node["translation"])*1000
    p[:, 1] += 806.352019
    normal = read(1, "i1", 3)/127.
    tex = g["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
    t = tex["extensions"]["KHR_texture_transform"]
    uv = read(2, "<u2", 2)/65535.*t["scale"] + t["offset"]
    view = g["bufferViews"][g["images"][0]["bufferView"]]
    start = n+28+view["byteOffset"]
    image = np.array(Image.open(io.BytesIO(data[start:start+view["byteLength"]])).convert("RGB"))
    rgb = image[tuple(((uv[:, ::-1] % 1)*image.shape[:2]).astype(int).T)]
    return p, normal, rgb, uv, image, read(3, "<u4", 1).reshape(-1, 3)

