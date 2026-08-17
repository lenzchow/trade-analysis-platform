from __future__ import annotations

from typing import Any


PATTERN_LABELS = {
    "doji": "十字星",
    "dragonfly_doji": "蜻蜓十字",
    "gravestone_doji": "墓碑十字",
    "hammer": "锤头",
    "inverted_hammer": "倒锤头",
    "hanging_man": "上吊线",
    "shooting_star": "流星线",
    "bullish_engulfing": "看涨吞没",
    "bearish_engulfing": "看跌吞没",
    "morning_star": "启明星",
    "evening_star": "黄昏星",
    "piercing_line": "刺透形态",
    "dark_cloud_cover": "乌云盖顶",
    "three_white_soldiers": "三白兵",
    "three_black_crows": "三黑鸦",
}


def detect_patterns(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect conservative textbook candle patterns from normalized OHLC bars."""
    events: list[dict[str, Any]] = []
    for index, bar in enumerate(bars):
        o, h, low, c = float(bar["open"]), float(bar["high"]), float(bar["low"]), float(bar["close"])
        body = abs(c - o)
        upper = h - max(o, c)
        lower = min(o, c) - low
        candle_range = max(h - low, 1e-12)
        previous = bars[index - 1] if index else None

        names: list[tuple[str, str]] = []
        if body <= candle_range * 0.1:
            names.append(("doji", "neutral"))
            if upper <= candle_range * 0.1 and lower >= candle_range * 0.6:
                names.append(("dragonfly_doji", "bullish"))
            if lower <= candle_range * 0.1 and upper >= candle_range * 0.6:
                names.append(("gravestone_doji", "bearish"))
        if lower >= body * 2 and upper <= max(body, candle_range * 0.1) and c >= o:
            names.append(("hammer", "bullish"))
        if upper >= body * 2 and lower <= max(body, candle_range * 0.1) and c >= o:
            names.append(("inverted_hammer", "bullish"))
        if lower >= body * 2 and upper <= max(body, candle_range * 0.1) and c < o:
            names.append(("hanging_man", "bearish"))
        if upper >= body * 2 and lower <= max(body, candle_range * 0.1) and c < o:
            names.append(("shooting_star", "bearish"))
        if previous:
            po, pc = float(previous["open"]), float(previous["close"])
            if c > o and pc < po and o <= pc and c >= po:
                names.append(("bullish_engulfing", "bullish"))
            if c < o and pc > po and o >= pc and c <= po:
                names.append(("bearish_engulfing", "bearish"))
        if index >= 2:
            first, second = bars[index - 2], bars[index - 1]
            fo, fc = float(first["open"]), float(first["close"])
            so, sc = float(second["open"]), float(second["close"])
            if fc < fo and abs(sc - so) <= abs(fc - fo) * 0.45 and c > o and c >= (fo + fc) / 2:
                names.append(("morning_star", "bullish"))
            if fc > fo and abs(sc - so) <= abs(fc - fo) * 0.45 and c < o and c <= (fo + fc) / 2:
                names.append(("evening_star", "bearish"))
            if fc < fo and c > o and o < fc and c > (fo + fc) / 2 and c < fo:
                names.append(("piercing_line", "bullish"))
            if fc > fo and c < o and o > fc and c < (fo + fc) / 2 and c > fo:
                names.append(("dark_cloud_cover", "bearish"))
        if index >= 2:
            trio = bars[index - 2 : index + 1]
            if all(float(item["close"]) > float(item["open"]) for item in trio) and all(float(trio[j]["close"]) > float(trio[j - 1]["close"]) for j in (1, 2)):
                names.append(("three_white_soldiers", "bullish"))
            if all(float(item["close"]) < float(item["open"]) for item in trio) and all(float(trio[j]["close"]) < float(trio[j - 1]["close"]) for j in (1, 2)):
                names.append(("three_black_crows", "bearish"))
        for name, direction in names:
            events.append({"name": name, "label": PATTERN_LABELS[name], "date": bar.get("date"), "index": index, "direction": direction})
    return events
