import sys
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from app.services.inference import Pipeline


class InferenceTests(unittest.TestCase):
    def test_orientation_scaling_filtering_and_normalization(self):
        source = Image.new("RGB", (1000, 2000))
        exif = Image.Exif()
        exif[274] = 6
        stream = BytesIO()
        source.save(stream, "JPEG", exif=exif)
        cv = Mock()
        cv.FaceDetectorYN.create.return_value.detect.return_value = (1, np.array([
            [8, 16, 80, 40, .9], [8, 16, 23, 40, .9], [8, 16, 80, 40, .54],
        ], dtype=np.float32))
        cv.FaceRecognizerSF.create.return_value.feature.return_value = np.ones((1, 128))
        with patch.dict(sys.modules, {"cv2": cv}):
            pipeline = Pipeline()
            faces = pipeline.faces(stream, False)
        pipeline.detector.setInputSize.assert_called_once_with((1600, 800))
        self.assertEqual(len(faces), 1)
        self.assertEqual(faces[0]["facial_area"], dict(x=10, y=20, w=100, h=50))
        self.assertAlmostEqual(np.linalg.norm(faces[0]["embedding"]), 1)
