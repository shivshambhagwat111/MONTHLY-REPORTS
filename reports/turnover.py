"""Division turnover report: sales value (Rs crore) by zone, branch and field-force rep (FFR), by category,
this financial year against last year, with the Long Tail part shown next to the total.

Raw files (SAP "Depot Month Wise Sales Trend (Value)"): one row per zone / sales office / FFR / division with the
12 months of April-March, each month as "this year" and "last year" (rupees). Two financial years are needed:
  current   "FY 2026-27 vs 2025-26"   (Total file + Long Tail file)
  previous  "FY 2025-26 vs 2024-25"   (Total file + Long Tail file)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MONTHS = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
CRORE = 1e7

# category shown in the report -> SAP "Division" names that make it. "Stock Transfer" is not sales: left out.
CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Dairy", ("Milk Products",)),
    ("Fresh", ("Fresh Products",)),
    ("Frozen", ("Frozen Products",)),
    ("Cattle Feed", ("Cattle Feed",)),
    ("Other (Bakery+Organic+Protein)", ("Other Products",)),
    ("Edible Oil", ("Edible Oil",)),
)
ALL = "All Categories"
EXCLUDED_DIVISIONS = {"stock transfer"}
_DIV_TO_CAT = {d.lower(): c for c, ds in CATEGORIES for d in ds}

# Divisions of the company: name -> [(zone as written in SAP, zone number shown in the report)], in report order.
DIVISIONS: dict[str, tuple[tuple[str, int], ...]] = {
    "East Division": (("Kolkata", 3), ("Guwahati", 6), ("Patna", 12), ("Bhubaneswar", 13)),
}
DEFAULT_DIVISION = "East Division"

# the six periods of a financial year, in the order they are shown: (id, label, first month, last month)
BLOCKS = (("H1", 0, 6), ("H2", 6, 12), ("FY", 0, 12))
_COL = {"H1": (0, 1), "H2": (2, 3), "FY": (4, 5)}          # position of (this year, last year) in a cube row


def zone_label(zone: str, division: str = DEFAULT_DIVISION) -> str:
    for z, n in DIVISIONS[division]:
        if z.lower() == zone.lower():
            return f"{n}-{z} Zone"
    return zone


def period_labels(fy: int) -> dict:
    """fy = year the financial year starts (2026 for FY 2026-27). Labels of this year and last year per block."""
    def one(y):
        return {"H1": f"Apr-Sep {y}", "H2": f"Oct {y}-Mar {y + 1}", "FY": f"FY {y}-{str(y + 1)[2:]}"}
    return {"cy": one(fy), "ly": one(fy - 1)}


def block_sheet_name(block: str, fy: int) -> str:
    y = str(fy)[2:]
    n = str(fy + 1)[2:]
    p = str(fy - 1)[2:]
    return {"H1": f"APR {y} - SEP {y}", "H2": f"OCT {y} - MAR {n}", "FY": f"FY {y}-{n}"}[block]


# ---------------------------------------------------------------- reading the raw rows
def unknown_divisions(df: pd.DataFrame) -> list[str]:
    """Product divisions in the file that the report does not know (they are counted under 'Other')."""
    seen = {str(x).strip() for x in df["div"].dropna()}
    return sorted(x for x in seen if x.lower() not in _DIV_TO_CAT and x.lower() not in EXCLUDED_DIVISIONS)


def frame(df: pd.DataFrame, division: str = DEFAULT_DIVISION) -> pd.DataFrame:
    """Clean raw table (columns zone, so, ffr, div, then m0_cy, m0_ly ... m11_ly) -> rows of this division with a category."""
    zones = {z.lower() for z, _ in DIVISIONS[division]}
    d = df.rename(columns={"so": "office"})
    d = d[d["zone"].astype(str).str.strip().str.lower().isin(zones)].copy()
    for c in ("zone", "office", "ffr"):
        d[c] = d[c].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    d["div"] = d["div"].astype(str).str.strip()
    d = d[~d["div"].str.lower().isin(EXCLUDED_DIVISIONS)]
    d["cat"] = d["div"].str.lower().map(_DIV_TO_CAT).fillna("Other (Bakery+Organic+Protein)")
    return d


def _cube_rows(d: pd.DataFrame) -> pd.DataFrame:
    """One row per source line: zone, office, ffr, cat + the 6 numbers [H1 cy, H1 ly, H2 cy, H2 ly, FY cy, FY ly] in crore."""
    cy = d[[f"m{i}_cy" for i in range(12)]].to_numpy(float)
    ly = d[[f"m{i}_ly" for i in range(12)]].to_numpy(float)
    out = pd.DataFrame({"zone": d["zone"].to_numpy(), "office": d["office"].to_numpy(), "ffr": d["ffr"].to_numpy(),
                        "cat": d["cat"].to_numpy()})
    for name, a, b in BLOCKS:
        out[f"{name}_cy"] = cy[:, a:b].sum(1) / CRORE
        out[f"{name}_ly"] = ly[:, a:b].sum(1) / CRORE
    return out


VALUE_COLS = ["H1_cy", "H1_ly", "H2_cy", "H2_ly", "FY_cy", "FY_ly"]


class Cube:
    """Totals at every level for one set of raw rows: cube[(level key..., cat)] -> numpy[6]."""

    def __init__(self, d: pd.DataFrame):
        rows = _cube_rows(d)
        self.by = {}
        for level, keys in (("ffr", ["zone", "office", "ffr"]), ("branch", ["zone", "office"]), ("zone", ["zone"]), ("div", [])):
            g = rows.groupby(keys + ["cat"])[VALUE_COLS].sum() if keys else rows.groupby("cat")[VALUE_COLS].sum()
            tab = {}
            for idx, v in zip(g.index, g.to_numpy()):
                idx = idx if isinstance(idx, tuple) else (idx,)
                tab[idx] = v
            self.by[level] = tab
        self.keys = {lv: set(k[:-1] for k in self.by[lv]) for lv in ("ffr", "branch", "zone")}

    _ZERO = np.zeros(6)

    def get(self, level: str, key: tuple, cat: str) -> np.ndarray:
        if cat == ALL:
            memo = self.__dict__.setdefault("_all", {})
            k = (level, tuple(key))
            if k not in memo:
                tot = np.zeros(6)
                for c, _ in CATEGORIES:
                    tot += self.by[level].get(tuple(key) + (c,), self._ZERO)
                memo[k] = tot
            return memo[k]
        return self.by[level].get(tuple(key) + (cat,), self._ZERO)


class Turnover:
    """Everything the report needs: cubes for (current, previous) financial year x (total, long tail)."""

    def __init__(self, fy: int, total_cur, lt_cur, total_prev, lt_prev, division: str = DEFAULT_DIVISION):
        self.fy = fy
        self.division = division
        self.cube = {("total", "cur"): Cube(total_cur), ("lt", "cur"): Cube(lt_cur),
                     ("total", "prev"): Cube(total_prev), ("lt", "prev"): Cube(lt_prev)}
        self.zones = [(z, zone_label(z, division)) for z, _ in DIVISIONS[division]]

    # -- one number pair (this year, last year) for a block of the report
    def pair(self, side: str, level: str, key: tuple, cat: str, block: str, fyrel: str) -> tuple[float, float]:
        a, b = _COL[block]
        v = self.cube[(side, fyrel)].get(level, key, cat)
        return float(v[a]), float(v[b])

    # -- the rows (offices, FFRs) of each level, in the order of the report
    def _sort_value(self, level: str, key: tuple) -> float:
        # order = biggest first by total sales of this and last financial year together, the same in every block
        v = self.cube[("total", "cur")].get(level, key, ALL)
        return float(v[4] + v[5])

    def entities(self, level: str) -> list[tuple]:
        """Keys at `level` that occur in the data, in report order: zones as configured, then biggest first."""
        keys = set()
        for c in self.cube.values():
            keys |= c.keys[level]
        zone_order = {z.lower(): i for i, (z, _) in enumerate(DIVISIONS[self.division])}
        return sorted(keys, key=lambda k: (zone_order.get(k[0].lower(), 99), *self._parents_sort(level, k)))

    def _parents_sort(self, level: str, k: tuple):
        if level == "zone":
            return ()
        if level == "branch":
            return (-self._sort_value("branch", k), k[1].lower())
        return (-self._sort_value("branch", k[:2]), k[1].lower(), -self._sort_value("ffr", k), k[2].lower())

    def ffr_rows(self, block: str, rel: str) -> dict:
        """{(zone, office): [ffr names in order]} for the FFRs that sold anything (this or last year) in the block."""
        out: dict = {}
        for k in self.entities("ffr"):
            cy, ly = self.pair("total", "ffr", k, ALL, block, rel)
            if cy != 0 or ly != 0 or any(self.pair("total", "ffr", k, c, block, rel) != (0.0, 0.0) for c, _ in CATEGORIES):
                out.setdefault(k[:2], []).append(k[2])
        return out


def month_totals(df: pd.DataFrame) -> np.ndarray:
    """[12 x 2] totals (this year, last year) per month over every row of the file."""
    return np.array([[df[f"m{i}_cy"].sum(), df[f"m{i}_ly"].sum()] for i in range(12)])


def last_month_with_sales(df: pd.DataFrame) -> int | None:
    """Index 0-11 (April = 0) of the last month of this year that has any sales."""
    cy = [df[f"m{i}_cy"].abs().sum() for i in range(12)]
    return max((i for i, v in enumerate(cy) if v > 0), default=None)
