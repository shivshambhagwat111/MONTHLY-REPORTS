"""Business rules that turn the three raw files of one month into per-branch SKU counts.

Rules (confirmed against the existing Sep-Nov 2026 reports, and the earlier chat):
  * Only loading groups "General (Dry&others)" = Dry and "Wet (Refrigerated)" = Chilled count.
    Frozen and "Not assigned" are dropped everywhere.
  * A SKU "sold" in a branch = positive total sales value (INR) in that branch.
  * Long Tail Dry / Chilled  : SKUs in the Longtail file, by loading group.
  * Total Long Tail          : Dry + Chilled.  (A long-tail SKU with no positive sale in the
                               Pareto + Longtail file is dropped, so Pareto never goes off by one.)
  * Total SKUs Sold          : SKUs in the Pareto + Longtail file.
  * Pareto SKUs Sold         : Total SKUs - Total Long Tail.
  * Potential Pareto         : long-tail SKUs whose sales quantity (TO = tonnes) is >= 3.
  * Plan / Receipts          : SKUs in the Dispatch file with Plan > 0 / Receipts > 0.
                               The Dispatch file has no loading group, so it is looked up by material
                               code (then name) from the Longtail / Pareto files. Materials confirmed as
                               Frozen / "Not assigned" are dropped; materials not found anywhere are KEPT.
  * Long Tail Sales (report 3) = Total Long Tail of the same month.
  * Hubs, FPOs, HO are not branches and are left out.
"""
from __future__ import annotations

import re

import pandas as pd

from .readers import norm_key

DRY = "General (Dry&others)"
WET = "Wet (Refrigerated)"
OK_GROUPS = (DRY, WET)

DEFAULT_CONFIG = {
    "potential_pareto_min_tonnes": 3.0,
    "window_months": 3,
    "exclude_name_regex": r"(zone|zonal)\s*hub|\bfpo\b",
    "exclude_zones": ["HO"],
}


def is_excluded(zone: str, name: str, cfg: dict) -> bool:
    if zone.strip().upper() in {z.upper() for z in cfg["exclude_zones"]}:
        return True
    return bool(re.search(cfg["exclude_name_regex"], name, re.I))


# ---------------------------------------------------------------- loading-group lookup
def update_lookup(lookup: dict, kind: str, df: pd.DataFrame) -> None:
    """Remember material -> loading group (newest upload wins; first row wins inside one file)."""
    code, name = lookup.setdefault("code", {}), lookup.setdefault("name", {})
    if kind == "longtail":
        for k, v in df.groupby("matc").lg.first().items():
            code[k] = v
    if kind in ("longtail", "pareto"):
        for k, v in df.assign(k=df.mat.map(norm_key)).groupby("k").lg.first().items():
            name[k] = v


def _lg_of(matc: str, mat: str, lookup: dict):
    return lookup.get("code", {}).get(matc) or lookup.get("name", {}).get(norm_key(mat))


# ---------------------------------------------------------------- month computation
def dispatch_counts(dp: pd.DataFrame, lookup: dict):
    """SKUs planned / received per sales office. Frozen and Not-assigned materials are left out; unknown ones are kept."""
    d = dp.copy()
    d["lg"] = [_lg_of(c, m, lookup) for c, m in zip(d.matc, d.mat)]
    unknown = int(d[d.lg.isna()].matc.nunique())
    d = d[d.lg.isna() | d.lg.isin(OK_GROUPS)]
    g = d.groupby(["so", "matc"], as_index=False).agg(plan=("plan", "sum"), rec=("rec", "sum"))
    return g[g.plan > 0].groupby("so").size(), g[g.rec > 0].groupby("so").size(), unknown


def compute_month(files: dict[str, pd.DataFrame], lookup: dict, cfg: dict | None = None) -> dict:
    cfg = {**DEFAULT_CONFIG, **(cfg or {})}
    lt, pa, dp = files["longtail"], files.get("pareto"), files.get("dispatch")   # Pareto and Dispatch are optional
    notes: list[str] = []

    # ---- Pareto + Longtail (when supplied): distinct SKUs with positive total sales value
    A = None
    if pa is not None:
        a = pa[pa.lg.isin(OK_GROUPS)]
        A = a.groupby(["so", "mat", "lg"], as_index=False).inr.sum()
        A = A[A.inr > 0].drop_duplicates(["so", "mat"])

    # ---- Longtail: positive-value SKUs by loading group, only those also sold per Pareto file
    l = lt[lt.lg.isin(OK_GROUPS)]
    L = l.groupby(["so", "mat", "lg"], as_index=False).agg(inr=("inr", "sum"), to=("to", "sum"))
    L = L[L.inr > 0]
    dropped_lt = 0
    if A is not None:      # safeguard: a long-tail SKU must also show a positive sale in the Pareto file
        in_pareto = pd.MultiIndex.from_frame(L[["so", "mat"]]).isin(pd.MultiIndex.from_frame(A[["so", "mat"]]))
        dropped_lt = int((~in_pareto).sum())
        L = L[in_pareto]

    tot = None if A is None else A.groupby("so").size()
    dry = L[L.lg == DRY].groupby("so").size()
    chill = L[L.lg == WET].groupby("so").size()
    per_sku = L.groupby(["so", "mat"], as_index=False).to.sum()
    pot = per_sku[per_sku.to >= cfg["potential_pareto_min_tonnes"] - 1e-9].groupby("so").size()

    # ---- Dispatch: plan / receipts (only when a Dispatch file was supplied)
    plan = rec = None
    unknown_mats = 0
    if dp is not None:
        plan, rec, unknown_mats = dispatch_counts(dp, lookup)

    # ---- branch universe: every office in Pareto / Dispatch / Longtail that is not a hub / FPO / HO
    names: dict[str, tuple[str, str]] = {}
    for df in ([pa] if pa is not None else []) + ([dp] if dp is not None else []) + [lt]:  # Longtail last, so its (cleaner) names win
        for so, zone, branch in df[["so", "zone", "branch"]].drop_duplicates("so").itertuples(index=False):
            names[so] = (zone, branch)
    excluded = {so: zb for so, zb in names.items() if is_excluded(zb[0], zb[1], cfg)}
    branches = {}
    for so, (zone, branch) in names.items():
        if so in excluded:
            continue
        gi = lambda s: int(s.get(so, 0))
        dr, ch = gi(dry), gi(chill)
        tt = None if tot is None else gi(tot)         # None = not known (no Pareto + Longtail file given)
        branches[so] = dict(zone=zone, name=branch, dry=dr, chilled=ch, lt=dr + ch, total=tt,
                            pareto=None if tt is None else tt - dr - ch, potential=gi(pot),
                            plan=None if plan is None else gi(plan), receipts=None if rec is None else gi(rec))

    warnings = []
    neg = [b["name"] for b in branches.values() if b["pareto"] is not None and b["pareto"] < 0]
    if neg:
        warnings.append(f"Total SKUs is lower than Long Tail SKUs for: {', '.join(sorted(neg))}. "
                        "Check that the Pareto + Longtail file is for the same month.")
    if dropped_lt:
        notes.append(f"{dropped_lt} long-tail SKU rows had no positive sale in the Pareto + Longtail file and were dropped.")
    if unknown_mats:
        notes.append(f"{unknown_mats} dispatch materials have no loading group in any file; they are counted in Plan.")
    return {
        "branches": branches,
        "excluded": sorted(f"{zb[1]} ({so})" for so, zb in excluded.items()),
        "notes": notes,
        "warnings": warnings,
    }
