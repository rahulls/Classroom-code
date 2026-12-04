"""Reads Radiance .hdr (RGBE) images, e.g. the CC0 Poly Haven environment maps in SAT_HOME/assets/hdri."""
import numpy as np


def read_hdr(path):
    """-> float32 array (H, W, 3), linear light."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 0
    while True:
        end = data.index(b"\n", pos)
        line = data[pos:end].strip()
        pos = end + 1
        if line.startswith(b"-Y") or line.startswith(b"+Y"):
            parts = line.split()
            H, W = int(parts[1]), int(parts[3])
            break
    out = np.zeros((H, W, 4), np.uint8)
    buf = np.frombuffer(data, np.uint8)
    for y in range(H):
        if buf[pos] == 2 and buf[pos + 1] == 2 and W >= 8:
            pos += 4
            for c in range(4):
                x = 0
                row = out[y, :, c]
                while x < W:
                    n = int(buf[pos])
                    pos += 1
                    if n > 128:
                        n -= 128
                        row[x:x + n] = buf[pos]
                        pos += 1
                    else:
                        row[x:x + n] = buf[pos:pos + n]
                        pos += n
                    x += n
        else:  # flat scanline
            out[y] = buf[pos:pos + W * 4].reshape(W, 4)
            pos += W * 4
    e = out[..., 3].astype(np.int32)
    scale = np.where(e > 0, np.ldexp(1.0, e - 136), 0.0).astype(np.float32)
    return out[..., :3].astype(np.float32) * scale[..., None]
