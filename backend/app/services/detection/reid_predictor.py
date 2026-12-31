"""Reuse YOLO11 detection features for BoT-SORT without a second model."""

from ultralytics.models.yolo.detect import DetectionPredictor


class ReIDPredictor(DetectionPredictor):
    def inference(self, im, *args, **kwargs):
        # Ultralytics 8.4.244 pools these maps using the indices kept by NMS.
        self._embed = self.model.model.model[-1].nl
        predictions = super().inference(im, *args, **kwargs)
        self._feats = self.model.feats
        if not self._feats:
            raise RuntimeError("BoT-SORT ReID requires native YOLO detection features")
        return predictions
