"""Layer 1: Quantile Machine Learning Predictor for Inbound PO Arrival Delays.

Trains quantile gradient-boosted regression models (LightGBM or scikit-learn
GradientBoostingRegressor with Pinball Loss) on historical supplier shipment logs
(`supplier_history.csv`) to forecast arrival delay quantiles (P50, P80, P90)
for active Purchase Orders (`po_arrivals.csv`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import train_test_split

try:
    from lightgbm import LGBMRegressor

    HAS_LIGHTGBM = True
except ImportError:
    HAS_LIGHTGBM = False


QUANTILES: tuple[float, ...] = (0.50, 0.80, 0.90)

FEATURE_COLUMNS: list[str] = [
    "distance_km",
    "port_congestion_idx",
    "qty",
    "mode_ocean",
    "mode_air",
    "mode_truck",
    "is_panel_or_ic",
    "sup_mean_delay",
    "sup_p80_delay",
    "sup_on_time_rate",
]


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, quantile: float) -> float:
    """Compute exact Pinball (Quantile) Loss L_q(y, y_hat)."""
    residual = np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float)
    loss = np.maximum(quantile * residual, (quantile - 1.0) * residual)
    return float(np.mean(loss))


@dataclass
class DelayPredictionResult:
    """Container for Layer 1 Quantile ML predictions and validation diagnostics."""

    po_predictions: pd.DataFrame
    validation_metrics: pd.DataFrame
    feature_importances: pd.DataFrame
    backend_used: str


class QuantileDelayPredictor:
    """Quantile regression pipeline forecasting P50, P80, and P90 PO arrival delays."""

    def __init__(
        self,
        quantiles: tuple[float, ...] = QUANTILES,
        backend: Literal["auto", "lightgbm", "sklearn"] = "auto",
        random_state: int = 2027,
    ) -> None:
        self.quantiles = tuple(sorted(quantiles))
        if backend == "auto":
            self.backend = "lightgbm" if HAS_LIGHTGBM else "sklearn"
        elif backend == "lightgbm" and not HAS_LIGHTGBM:
            self.backend = "sklearn"
        else:
            self.backend = backend
        self.random_state = random_state
        self.models: dict[float, object] = {}
        self.supplier_stats_: pd.DataFrame | None = None
        self.global_stats_: dict[str, float] = {}

    def _fit_supplier_stats(self, history_df: pd.DataFrame) -> None:
        """Compute out-of-target supplier historical reliability statistics."""
        grouped = (
            history_df.groupby("supplier_id")["delay_days"]
            .agg(
                sup_mean_delay="mean",
                sup_p80_delay=lambda s: float(np.quantile(s, 0.80)),
                sup_on_time_rate=lambda s: float(np.mean(s <= 0)),
            )
            .reset_index()
        )
        self.supplier_stats_ = grouped
        self.global_stats_ = {
            "sup_mean_delay": float(history_df["delay_days"].mean()),
            "sup_p80_delay": float(np.quantile(history_df["delay_days"], 0.80)),
            "sup_on_time_rate": float(np.mean(history_df["delay_days"] <= 0)),
        }

    def _transform_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Transform raw PO / shipment records into numeric ML feature matrix."""
        if self.supplier_stats_ is None:
            raise RuntimeError("QuantileDelayPredictor must be fitted before transforming features.")

        merged = df.merge(self.supplier_stats_, on="supplier_id", how="left")
        for col, default_val in self.global_stats_.items():
            merged[col] = merged[col].fillna(default_val)

        mode_upper = merged["shipping_mode"].astype(str).str.lower()
        merged["mode_ocean"] = (mode_upper == "ocean").astype(float)
        merged["mode_air"] = (mode_upper == "air").astype(float)
        merged["mode_truck"] = (mode_upper == "truck").astype(float)
        merged["is_panel_or_ic"] = (
            merged["item_id"]
            .astype(str)
            .str.contains("DRV_IC|OC_PANEL|MAIN_SOC", regex=True)
            .astype(float)
        )

        return merged[FEATURE_COLUMNS].astype(float)

    def _make_estimator(self, quantile: float) -> object:
        """Instantiate quantile regressor for target quantile q."""
        if self.backend == "lightgbm":
            return LGBMRegressor(
                objective="quantile",
                alpha=quantile,
                n_estimators=140,
                learning_rate=0.05,
                num_leaves=15,
                min_child_samples=15,
                subsample=0.85,
                random_state=self.random_state,
                verbose=-1,
            )
        return GradientBoostingRegressor(
            loss="quantile",
            alpha=quantile,
            n_estimators=140,
            learning_rate=0.05,
            max_depth=3,
            min_samples_leaf=12,
            random_state=self.random_state,
        )

    def fit_and_predict(
        self,
        supplier_history: pd.DataFrame,
        po_arrivals: pd.DataFrame,
    ) -> DelayPredictionResult:
        """Validate on held-out split, refit on full history, and predict active POs."""
        train_df, val_df = train_test_split(
            supplier_history,
            test_size=0.20,
            random_state=self.random_state,
        )

        # 1. Out-of-sample validation (fit vendor stats strictly on train_df)
        self._fit_supplier_stats(train_df)
        x_train = self._transform_features(train_df)
        y_train = train_df["delay_days"].to_numpy(dtype=float)
        x_val = self._transform_features(val_df)
        y_val = val_df["delay_days"].to_numpy(dtype=float)

        val_preds_raw: dict[float, np.ndarray] = {}
        for q in self.quantiles:
            est = self._make_estimator(q)
            est.fit(x_train, y_train)
            val_preds_raw[q] = np.clip(est.predict(x_val), 0.0, None)

        # Enforce monotone non-crossing quantiles on validation predictions
        stacked_val = np.vstack([val_preds_raw[q] for q in self.quantiles])
        stacked_val = np.maximum.accumulate(stacked_val, axis=0)

        metric_rows = []
        for idx, q in enumerate(self.quantiles):
            q_pred = stacked_val[idx]
            metric_rows.append(
                {
                    "quantile": f"P{int(round(q * 100))}",
                    "target_alpha": q,
                    "pinball_loss": round(pinball_loss(y_val, q_pred, q), 4),
                    "empirical_coverage": round(float(np.mean(y_val <= np.ceil(q_pred))), 4),
                    "mean_predicted_delay_days": round(float(np.mean(q_pred)), 2),
                }
            )
        validation_metrics = pd.DataFrame(metric_rows)

        # 2. Refit on 100% of historical shipments for active PO inference
        self._fit_supplier_stats(supplier_history)
        x_full = self._transform_features(supplier_history)
        y_full = supplier_history["delay_days"].to_numpy(dtype=float)
        x_po = self._transform_features(po_arrivals)

        self.models = {}
        po_preds_raw: list[np.ndarray] = []
        for q in self.quantiles:
            est = self._make_estimator(q)
            est.fit(x_full, y_full)
            self.models[q] = est
            po_preds_raw.append(np.clip(est.predict(x_po), 0.0, None))

        stacked_po = np.maximum.accumulate(np.vstack(po_preds_raw), axis=0)

        out = po_arrivals.copy()
        for idx, q in enumerate(self.quantiles):
            label = f"p{int(round(q * 100))}"
            raw_q = np.round(stacked_po[idx], 2)
            ceil_q = np.ceil(raw_q - 1e-6).clip(min=0).astype(int)
            out[f"pred_delay_{label}"] = raw_q
            out[f"ceil_delay_{label}"] = ceil_q
            out[f"eff_arrival_{label}"] = out["planned_arrival_day"].astype(int) + ceil_q

        if "ceil_delay_p90" in out.columns:
            out["risk_tier"] = np.where(
                out["ceil_delay_p90"] >= 4,
                "HIGH",
                np.where(out["ceil_delay_p90"] >= 2, "MEDIUM", "LOW"),
            )

        # Extract feature importances from the P80 model for explainability
        ref_q = 0.80 if 0.80 in self.models else self.quantiles[-1]
        ref_model = self.models[ref_q]
        raw_imp = getattr(ref_model, "feature_importances_", np.zeros(len(FEATURE_COLUMNS)))
        imp_total = float(np.sum(raw_imp)) or 1.0
        feature_importances = (
            pd.DataFrame(
                {
                    "feature": FEATURE_COLUMNS,
                    "importance_pct": np.round(100.0 * np.asarray(raw_imp, dtype=float) / imp_total, 2),
                }
            )
            .sort_values("importance_pct", ascending=False)
            .reset_index(drop=True)
        )

        return DelayPredictionResult(
            po_predictions=out,
            validation_metrics=validation_metrics,
            feature_importances=feature_importances,
            backend_used=self.backend,
        )
