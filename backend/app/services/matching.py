"""NumPy-only SFace scoring. Clothing never participates in identity decisions."""
import logging
from collections import defaultdict

import numpy as np

from app.utils.similarity import bytes_to_embedding

logger = logging.getLogger(__name__)
EMBEDDING_BYTES = 128 * np.dtype(np.float32).itemsize


def unit_vector(data: bytes) -> np.ndarray | None:
    if len(data) != EMBEDDING_BYTES:
        logger.warning("Skipping incompatible embedding (%d bytes, expected 512)", len(data))
        return None
    vector = bytes_to_embedding(data)
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm <= 0:
        logger.warning("Skipping invalid SFace embedding")
        return None
    return vector / norm


class MemberIndex:
    def __init__(self, selfies):
        grouped = defaultdict(list)
        for selfie in selfies:
            vector = unit_vector(selfie.embedding)
            if vector is not None:
                grouped[selfie.user_id].append(vector)
        self.users = sorted(grouped)
        if not self.users:
            return

        groups = [grouped[user] for user in self.users]
        self.exemplars = np.vstack(groups)
        self.starts = np.cumsum([0] + [len(group) for group in groups[:-1]])
        sums = np.add.reduceat(self.exemplars, self.starts, axis=0)
        self.centroids = sums / np.maximum(np.linalg.norm(sums, axis=1, keepdims=True), 1e-8)

    def assign(self, faces, *, high: float, fallback: float, margin: float) -> dict[int, tuple[int, float]]:
        """Return face ID -> (user ID, cosine score) for one photo."""
        valid = [(face.id, v) for face in faces if (v := unit_vector(face.embedding)) is not None]
        if not valid or not self.users:
            return {}
        ids, vectors = zip(*valid)
        matrix = np.stack(vectors)
        similarities = matrix @ self.exemplars.T
        best = np.maximum.reduceat(similarities, self.starts, axis=1)
        scores = 0.65 * best + 0.35 * (matrix @ self.centroids.T)
        winners = scores.argmax(axis=1)
        rows = np.arange(len(ids))
        top = scores[rows, winners]
        # Borderline scores need independent support from at least two selfie rows.
        support = np.add.reduceat(similarities >= fallback, self.starts, axis=1)
        eligible = (top >= high) | ((top >= fallback) & (support[rows, winners] >= 2))
        if len(self.users) > 1:
            second = np.partition(scores, -2, axis=1)[:, -2]
            eligible &= top - second >= margin

        used = set()
        matches = {}
        for row in np.argsort(-top, kind="stable"):
            user = self.users[winners[row]]
            if eligible[row] and user not in used:
                matches[ids[row]] = (user, round(min(1.0, float(top[row])), 4))
                used.add(user)
        return matches
