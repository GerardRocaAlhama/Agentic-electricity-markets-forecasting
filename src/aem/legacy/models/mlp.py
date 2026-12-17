"""Small feed-forward neural network (MLP) with 24 outputs, a light version of the DNN of
Lago et al. (2021) (literature step 8).

Differences from the epftoolbox DNN, on purpose: scikit-learn instead of TensorFlow (the
daily job runs on free GitHub Actions), and **no hyperparameter search yet**. The
architecture is fixed a priori: two hidden layers (256, 128), ReLU, L2 penalty 1e-3,
Adam, early stopping on 15 % of the training window. Inputs are the same as ``lear_load``
(prices of D-1, D-2, D-3, D-7, load forecast for D and D-1, weekday dummies), asinh
transformed and standardised with training-window statistics only. An ensemble of
``n_seeds`` networks is averaged (epftoolbox also averages 4). Rolling window of 728
days, retrained every 7 days.
"""

from __future__ import annotations

import warnings

import numpy as np

from aem.legacy.features.daily_design import DailyDesign
from aem.legacy.models.daily_profile import DailyProfileModel
from aem.legacy.models.lear import _Asinh


class MLPForecaster(DailyProfileModel):
    """Averaged ensemble of scikit-learn MLPs, 24 outputs (one per local hour)."""

    def __init__(
        self,
        price_col: str = "price_es",
        load=None,
        hidden: tuple[int, ...] = (256, 128),
        alpha: float = 1e-3,
        n_seeds: int = 4,
        name: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(price_col=price_col, load=load, **kwargs)
        self.hidden = hidden
        self.alpha = alpha
        self.n_seeds = n_seeds
        self.name = name or ("mlp" if load is not None else "mlp_prices")

    def _transform(self, x: np.ndarray, design: DailyDesign) -> np.ndarray:
        x = np.atleast_2d(x).copy()
        for key, sl in design.blocks.items():
            if key.startswith("price_"):
                x[:, sl] = self._tf.forward(x[:, sl])
            elif key.startswith("load_"):
                x[:, sl] = self._tf_load.forward(x[:, sl])
        return (x - self._mu) / self._sd

    def _train(self, x: np.ndarray, y: np.ndarray, design: DailyDesign) -> None:
        from sklearn.exceptions import ConvergenceWarning
        from sklearn.neural_network import MLPRegressor

        self._tf = _Asinh(y.ravel())
        self._tf_load = None
        if "load_s0" in design.blocks:
            self._tf_load = _Asinh(x[:, design.blocks["load_s0"]].ravel())
        self._mu, self._sd = 0.0, 1.0
        xt = self._transform(x, design)
        self._mu = xt.mean(axis=0)
        self._sd = np.where(xt.std(axis=0) > 1e-9, xt.std(axis=0), 1.0)
        xt = (xt - self._mu) / self._sd
        yt = self._tf.forward(y)
        self._nets = []
        for seed in range(self.n_seeds):
            net = MLPRegressor(hidden_layer_sizes=self.hidden, alpha=self.alpha,
                               learning_rate_init=1e-3, max_iter=1000, early_stopping=True,
                               validation_fraction=0.15, n_iter_no_change=25,
                               random_state=seed)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                net.fit(xt, yt)
            self._nets.append(net)

    def _infer(self, x_target: np.ndarray, design: DailyDesign) -> np.ndarray:
        xt = self._transform(x_target, design)
        z = np.mean([net.predict(xt)[0] for net in self._nets], axis=0)
        return self._tf.inverse(z)
