"""Checksums of many raw MODE2 sectors in one go (numpy): the same result as apply.seal, some hundred times faster. Used by disc.py."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply import BACK, EDC, FWD, RAW  # noqa: E402

EDC_, FWD_, BACK_ = np.array(EDC, np.uint32), np.array(FWD, np.uint8), np.array(BACK, np.uint8)
MANY = 4096                                                               # sectors at a time: about 40 MB of memory


def edc(columns):
    c = np.zeros(columns.shape[1], np.uint32)
    for x in columns:
        c = (c >> 8) ^ EDC_[(c ^ x) & 255]
    return c.astype("<u4").view(np.uint8).reshape(-1, 4).T


def ecc(s, major, minor, mul, inc):
    k = np.array([(m >> 1) * mul + (m & 1) for m in range(major)])
    a = np.zeros((major, s.shape[1]), np.uint8)
    b = a.copy()
    for _ in range(minor):
        t = s[k]
        a, b = FWD_[a ^ t], b ^ t
        k = (k + inc) % (major * minor)
    a = BACK_[FWD_[a] ^ b]
    return np.concatenate([a, a ^ b])


def seal(raw):
    """bytes of whole sectors -> the same with right checksums"""
    out = np.frombuffer(raw, np.uint8).reshape(-1, RAW).copy()
    for at in range(0, len(out), MANY):
        part = out[at:at + MANY]
        two = part[:, 18] & 0x20 != 0
        if two.any():
            s = part[two].T.copy()
            s[2348:2352] = edc(s[16:2348])
            part[two] = s.T
        if not two.all():
            s = part[~two].T.copy()
            s[2072:2076] = edc(s[16:2072])
            head = s[12:16].copy()
            s[12:16] = 0
            s[2076:2248] = ecc(s[12:], 86, 24, 2, 86)
            s[2248:2352] = ecc(s[12:], 52, 43, 86, 88)
            s[12:16] = head
            part[~two] = s.T
    return out.tobytes()


def damaged(raw):
    """Numbers of the sectors with wrong checksums; form 2 may leave its checksum empty"""
    a, b = np.frombuffer(raw, np.uint8).reshape(-1, RAW), np.frombuffer(seal(raw), np.uint8).reshape(-1, RAW)
    bad = (a != b).any(1) & ~((a[:, 18] & 0x20 != 0) & (a[:, 2348:] == 0).all(1))
    return np.flatnonzero(bad).tolist()
