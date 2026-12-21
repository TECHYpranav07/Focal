import unittest
from unittest.mock import Mock

import numpy as np

from app.services.matching import MemberIndex
from app.utils.similarity import embedding_to_bytes


def vector(*values):
    return embedding_to_bytes(np.pad(values, (0, 128 - len(values))))


def sample(key, *values, shirt=b"blue"):
    return Mock(id=key, user_id=key, embedding=vector(*values), clothing_hist=shirt)


def assign(selfies, faces):
    return MemberIndex(selfies).assign(faces, high=0.40, fallback=0.35, margin=0.04)


class MatchingTests(unittest.TestCase):
    def test_different_clothes_do_not_reduce_score(self):
        result = assign([sample(1, 1)], [sample(9, 3, 4, shirt=b"red")])
        self.assertEqual(result, {9: (1, 0.6)})

    def test_identical_clothes_do_not_rescue_wrong_face(self):
        self.assertEqual(assign([sample(1, 1)], [sample(9, 0, 1)]), {})
        self.assertEqual(assign([sample(1, 1)], [sample(9, .39, .92)]), {})

    def test_ambiguous_winner_is_rejected(self):
        self.assertEqual(assign([sample(1, 1), sample(2, 0, 1)], [sample(9, .71, .69)]), {})

    def test_one_to_one_keeps_highest_and_never_reassigns_loser(self):
        users = [sample(1, 1), sample(2, 0, 1)]
        faces = [sample(8, .8, .6), sample(9, 1), sample(10, .6, .8)]
        self.assertEqual(assign(users, faces), {9: (1, 1.0), 10: (2, .8)})

    def test_legacy_in_both_inputs(self):
        old = Mock(id=3, user_id=1, embedding=np.ones(512, np.float32).tobytes())
        with self.assertLogs("app.services.matching", level="WARNING") as logs:
            result = assign([old, sample(1, 1)], [old, sample(9, 1)])
        self.assertEqual(len(logs.output), 2)
        self.assertEqual(result, {9: (1, 1.0)})

    def test_exemplar_and_normalized_centroid(self):
        users = [sample(1, 1), sample(1, 0, 1)]
        self.assertEqual(assign(users, [sample(9, 1)]), {9: (1, .8975)})

    def test_borderline_requires_two_supporting_selfies(self):
        faces = [sample(9, .37, .929)]
        self.assertFalse(assign([sample(1, 1)], faces))
        self.assertIn(9, assign([sample(1, 1), sample(1, 1, 0, .1)], faces))
