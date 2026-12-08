# -*- coding: utf-8 -*-
"""
Module: FinBERT & Gold-Aligned Financial NLP Sentiment Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Upgrades:
- Macro Surprise Direction Engine for structured economic releases
  (Actual vs Forecast for NFP, CPI, Retail Sales, GDP, PMI, Unemployment...).
- Gold (XAU/USD) inverse-USD alignment so strong USD macro beats correctly map
  to bearish Gold sentiment (negative score) instead of naive positive equity polarity.
- Supports ProsusAI/finbert when transformers is installed, with microsecond
  Financial VADER fallback.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from transformers import pipeline  # type: ignore
    HAS_TRANSFORMERS = True
except (ImportError, Exception):
    HAS_TRANSFORMERS = False

try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer  # type: ignore
    HAS_VADER = True
except (ImportError, Exception):
    HAS_VADER = False

from src.core.logger import get_logger

logger = get_logger("data.nlp_finbert")


# Economic indicators where ACTUAL > FORECAST strengthens USD -> BEARISH for Gold (-1)
USD_STRENGTH_ON_BEAT_INDICATORS = (
    "non-farm",
    "nonfarm",
    "nfp",
    "adp",
    "payroll",
    "cpi",
    "pce",
    "ppi",
    "inflation",
    "retail sales",
    "gdp",
    "pmi",
    "ism",
    "durable goods",
    "consumer confidence",
    "jolts",
    "average hourly earnings",
    "employment change",
    "interest rate",
    "federal funds rate",
    "home sales",
    "building permits",
)

# Economic indicators where ACTUAL > FORECAST weakens USD -> BULLISH for Gold (+1)
USD_WEAKNESS_ON_BEAT_INDICATORS = (
    "unemployment rate",
    "unemployment claims",
    "initial jobless",
    "continuing claims",
    "jobless claims",
    "trade deficit",
)


def parse_macro_number(raw: Any) -> Optional[float]:
    """Parse economic string values like '256K', '3.4%', '-0.2M', '$1.5B' into float."""
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "").replace("$", "").replace("%", "")
    if not s:
        return None
    mult = 1.0
    upper = s.upper()
    if upper.endswith("K"):
        mult = 1e3
        s = s[:-1]
    elif upper.endswith("M"):
        mult = 1e6
        s = s[:-1]
    elif upper.endswith("B"):
        mult = 1e9
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return None


class FinBERT_Analyzer:
    """
    Gold-aligned Financial Sentiment Analyzer.
    Combines Macro Surprise evaluation + Transformer FinBERT + Financial VADER lexicon.
    """

    def __init__(self, force_vader: bool = False):
        self.nlp = None
        self.vader = None
        self.model_name = "Failsafe"
        self.phrase_weights: Dict[str, float] = {}

        if HAS_TRANSFORMERS and not force_vader:
            try:
                self.nlp = pipeline("sentiment-analysis", model="ProsusAI/finbert")
                self.model_name = "ProsusAI/finbert"
                logger.info("Initialized Transformers FinBERT pipeline.")
            except Exception as e:
                logger.warning("Could not load FinBERT (%s); falling back to Financial VADER.", e)
                self.nlp = None

        if self.nlp is None and HAS_VADER:
            try:
                self.vader = SentimentIntensityAnalyzer()
                self.model_name = "VADER_Financial_Lexicon"
                self.vader.lexicon.update({
                    "dovish": 2.2, "hawkish": -2.2, "easing": 1.8, "tightening": -1.8,
                    "inflation": 1.0, "deflation": -1.2, "unemployment": 1.2,
                    "bullish": 2.0, "bearish": -2.0,
                    "surge": 2.0, "surges": 2.0, "surging": 2.0,
                    "plunge": -2.0, "plunges": -2.0, "plunging": -2.0,
                    "rally": 1.8, "rallies": 1.8, "rallying": 1.8,
                    "slump": -1.8, "slumps": -1.8, "rebound": 1.5, "rebounds": 1.5,
                    "escalates": 1.8, "tension": 1.5, "tensions": 1.5,
                    "crisis": 2.0, "war": 2.5, "conflict": 1.8, "recession": 2.0,
                    "stimulus": 1.8, "growth": 1.2, "slowdown": 1.4,
                    "crash": -2.5, "collapse": -2.5, "bailout": 1.8,
                    "sanctions": 1.2,
                })
                self.phrase_weights = {
                    "rate cut": 2.5, "rate cuts": 2.5,
                    "rate hike": -2.5, "rate hikes": -2.5,
                    "safe haven": 2.2, "safe-haven": 2.2,
                    "geopolitical tension": 2.2, "geopolitical risk": 2.2,
                    "non-farm payrolls": -1.5, "unemployment drops": -1.8,
                    "unemployment rises": 1.8, "unemployment jumps": 2.0,
                    "middle east": 1.2, "debt ceiling": 1.2,
                    "treasury yields rise": -1.8, "all-time high": 2.0,
                    "quantitative easing": 2.0, "quantitative tightening": -2.0,
                }
            except Exception as e:
                logger.error("Failed to initialize VADER: %s", e)
                self.vader = None

    @staticmethod
    def evaluate_macro_surprise(
        title: str, actual: Any, forecast: Any, impact: str = "High"
    ) -> Optional[Dict[str, Any]]:
        """
        Deterministic macroeconomic surprise scoring for Gold (XAU/USD).
        Returns None if actual/forecast cannot be numerically compared.
        """
        a_val = parse_macro_number(actual)
        f_val = parse_macro_number(forecast)
        if a_val is None or f_val is None:
            return None

        title_lower = title.lower()
        is_weak_usd_on_beat = any(k in title_lower for k in USD_WEAKNESS_ON_BEAT_INDICATORS)
        is_strong_usd_on_beat = any(k in title_lower for k in USD_STRENGTH_ON_BEAT_INDICATORS)

        if not (is_weak_usd_on_beat or is_strong_usd_on_beat):
            # Default USD macro assumption: stronger US data -> stronger USD -> bearish Gold
            is_strong_usd_on_beat = True

        denom = max(abs(f_val), 1e-6)
        rel_surprise = (a_val - f_val) / denom
        if abs(rel_surprise) < 1e-4:
            score = 0.0
        else:
            # Map relative surprise smoothly into [-1, +1] via saturating magnitude
            magnitude = min(1.0, 0.35 + min(abs(rel_surprise), 1.0) * 0.65)
            if impact == "Medium":
                magnitude *= 0.75
            direction = 1.0 if rel_surprise > 0 else -1.0
            gold_direction = direction if is_weak_usd_on_beat else -direction
            score = round(max(-1.0, min(1.0, gold_direction * magnitude)), 3)

        label = "positive" if score >= 0.15 else ("negative" if score <= -0.15 else "neutral")
        return {
            "text": f"{title}: Actual {actual} vs Forecast {forecast}",
            "label": label,
            "confidence": round(abs(score), 3),
            "sentiment_value": score,
            "engine": "Macro_Surprise_Engine",
        }

    @staticmethod
    def _align_sentiment_to_gold(clean_text: str, raw_score: float) -> Tuple[float, str]:
        """Orient headline polarity toward Gold (XAU/USD), inverting USD/yield strength."""
        text_lower = clean_text.lower()

        # Check structured "beats/misses forecast" wording if passed as plain text
        if "beats forecast" in text_lower or "misses forecast" in text_lower:
            beat = "beats forecast" in text_lower
            is_weak_usd_on_beat = any(k in text_lower for k in USD_WEAKNESS_ON_BEAT_INDICATORS)
            gold_dir = (1.0 if beat else -1.0) if is_weak_usd_on_beat else (-1.0 if beat else 1.0)
            score = round(gold_dir * 0.65, 3)
            label = "positive" if score >= 0.15 else ("negative" if score <= -0.15 else "neutral")
            return score, label

        direct_bullish_phrases = [
            "rate cut", "rate cuts", "fed cuts", "cutting rates", "monetary easing",
            "dovish", "safe haven", "safe-haven", "gold surges", "gold rallies",
            "gold gains", "gold jumps", "gold climbs", "gold rises", "record high",
            "all-time high", "geopolitical tension", "war escalates", "crisis",
            "recession risk", "recession warning", "dollar plunges", "dollar drops",
            "dollar weakens", "dollar slides", "dollar slumps", "usd drops",
            "usd plunges", "usd weakens", "yields drop", "yields tumble",
            "rate pause", "rate cut cycle", "economic slowdown", "gold purchases",
            "gold purchase", "gold buying", "buy gold", "buys gold",
            "central banks report record", "unemployment rate jumps",
            "unemployment jumps", "unemployment rises", "cpi inflation cools",
        ]
        direct_bearish_phrases = [
            "rate hike", "rate hikes", "fed hikes", "hiking rates", "monetary tightening",
            "hawkish", "gold drops", "gold plunges", "gold slumps", "gold tumbles",
            "gold falls", "gold slides", "dollar rallies", "dollar surges",
            "dollar strengthens", "dollar gains", "dollar jumps", "dollar climbs",
            "dollar index breaks out", "dollar index rebounds",
            "usd rallies", "usd surges", "usd strengthens", "usd gains",
            "yields rise", "yields surge", "treasury yields rise", "higher yields",
            "strong employment", "strong jobs", "payrolls surge", "payrolls beat",
            "non-farm payrolls surge", "non-farm payrolls significantly exceed",
        ]

        bull_score = sum(0.5 for p in direct_bullish_phrases if p in text_lower)
        bear_score = sum(0.5 for p in direct_bearish_phrases if p in text_lower)

        usd_subject = bool(re.search(r"\b(usd|dollar|greenback|treasury yields?|yields?|dxy)\b", text_lower))
        gold_subject = bool(re.search(r"\b(gold|xau|xauusd)\b", text_lower))

        score = raw_score
        if bull_score > 0 or bear_score > 0:
            phrase_diff = bull_score - bear_score
            score = max(-1.0, min(1.0, phrase_diff * 0.75 + raw_score * 0.25))
        elif usd_subject and not gold_subject:
            score = -raw_score

        score = round(max(-1.0, min(1.0, score)), 3)
        if score >= 0.15:
            label = "positive"
        elif score <= -0.15:
            label = "negative"
        else:
            label = "neutral"
        return score, label

    def analyze_headline(self, text: Optional[str]) -> Dict[str, Any]:
        """Analyze a financial headline and return Gold-aligned polarity in [-1.0, +1.0]."""
        if not text or not isinstance(text, str) or not text.strip():
            return {
                "text": "",
                "label": "neutral",
                "confidence": 0.0,
                "sentiment_value": 0.0,
                "engine": self.model_name,
            }

        clean_text = text.strip()
        # Guard: skip non-English internal Vietnamese status strings
        low = clean_text.lower()
        if any(vn in low for vn in ("thi truong binh yen", "khong the lay tin", "tin sap ra:")):
            return {
                "text": clean_text,
                "label": "neutral",
                "confidence": 0.0,
                "sentiment_value": 0.0,
                "engine": self.model_name,
            }

        if self.nlp is not None:
            try:
                result = self.nlp(clean_text[:512])[0]
                raw_label = str(result.get("label", "neutral")).lower()
                confidence = float(result.get("score", 0.0))
                raw_val = confidence if raw_label == "positive" else (-confidence if raw_label == "negative" else 0.0)
                gold_val, gold_label = self._align_sentiment_to_gold(clean_text, raw_val)
                return {
                    "text": clean_text,
                    "label": gold_label,
                    "confidence": round(confidence, 3),
                    "sentiment_value": float(gold_val),
                    "engine": "FinBERT",
                }
            except Exception as e:
                logging.warning("[NLP] FinBERT error: %s — falling back to VADER.", e)

        if self.vader is not None:
            try:
                scores = self.vader.polarity_scores(clean_text)
                compound = float(scores.get("compound", 0.0))
                phrase_bonus = sum(
                    weight * 0.25 for phrase, weight in self.phrase_weights.items() if phrase in low
                )
                combined = max(-1.0, min(1.0, compound + phrase_bonus))
                gold_val, gold_label = self._align_sentiment_to_gold(clean_text, combined)
                return {
                    "text": clean_text,
                    "label": gold_label,
                    "confidence": round(abs(gold_val), 3),
                    "sentiment_value": round(gold_val, 3),
                    "engine": "VADER_Financial",
                }
            except Exception as e:
                logging.error("[NLP] VADER error: %s", e)

        # Pure rule-based fallback if neither transformers nor vaderSentiment is installed
        gold_val, gold_label = self._align_sentiment_to_gold(clean_text, 0.0)
        return {
            "text": clean_text,
            "label": gold_label,
            "confidence": round(abs(gold_val), 3),
            "sentiment_value": round(gold_val, 3),
            "engine": "Rule_Lexicon",
        }

    def analyze_batch(self, headlines: List[str]) -> List[Dict[str, Any]]:
        if not headlines:
            return []
        return [self.analyze_headline(h) for h in headlines if h]
