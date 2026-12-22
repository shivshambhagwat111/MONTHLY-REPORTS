"""MFS + E-com "Branch x Player" matrix: what each branch sold to each customer ("player").

Two raw files are combined:
  * Primary   - branch sales to e-commerce / modern-format customers (value in LAKHS, customer in 'Customer group 4')
  * Secondary - branch sales to individual retailers by channel (value in THOUSAND rupees, retailer name only)

Result: for every branch x player the sales value (Rs crore) and the number of SKUs sold (distinct products with a
positive net value), this year (CY) and last year (LY), also split Dry / Wet / Frozen.

The rules below were reverse-engineered from a finished report and reproduce it cell by cell.
"""
from __future__ import annotations

import re
from collections import defaultdict

import pandas as pd

from .readers import clean_name, norm_key

# ---------------------------------------------------------------- layout of the report
LOCAL = "Local MFS/Others"
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Amul D2C", ("Amul D2C",)),
    ("ECOM", ("Flipkart", "Amazon", "Swiggy", "Blinkit", "Big Basket", "Zomato", "Zepto", "Milk Basket",
              "BB Daily", "Big Basket B2B")),
    ("National MFS", ("D-Mart", "Reliance Retails", "Metro C & C", "More Retail", "Spencer", "Trent Star",
                      "Walmart", "M15", "LULU", "SPAR")),
    (LOCAL, (LOCAL,)),
)
PLAYERS = tuple(p for _, ps in GROUPS for p in ps)

# customers in the Primary file that are not a named player: they go to "Local MFS/Others"
KNOWN_LOCAL_G4 = {"mfslocal", "notassigned", "ecomlocal", ""}

# Secondary file: the retailer's name decides the player. (player, pattern, channels or None = any channel)
_NAT = ("F01",)
RULES: tuple[tuple[str, str, tuple[str, ...] | None], ...] = (
    ("D-Mart", r"avenue\s*sup[ae]r\s*marts?|avenue\s*e\s*-?\s*commerce|\bdmart|\bd[- ]mart\b", ("F01", "H01")),
    ("Spencer", r"spencer", _NAT),
    ("Reliance Retails", r"reliance", _NAT),
    ("Metro C & C", r"metro", _NAT),
    ("More Retail", r"more\s+(retail|store)", _NAT),
    ("Walmart", r"walmart|best\s*price", _NAT),
    ("Trent Star", r"trent|star\s*bazaar", _NAT),
    ("LULU", r"lulu", _NAT),
    ("SPAR", r"\bspar\b", _NAT),
    ("Zomato", r"zomato|hyperpure", ("F01", "H01")),
    ("Flipkart", r"flipkart", None),
    ("Zepto", r"zepto|kiranakart", None),
    ("Blinkit", r"blinkit|grofers", None),
    ("Swiggy", r"swiggy|scootsy", None),
    ("Amazon", r"amazon", None),
    ("Big Basket", r"big\s*basket|bigbasket|innovative\s+retail\s+concepts?|supermarket grocery", None),
    ("Milk Basket", r"milk\s*basket", None),
)
_COMPILED = tuple((p, re.compile(rx, re.I), ch) for p, rx, ch in RULES)

# Offices that appear in the report even when they sold nothing (zone, office), as in the existing report.
MASTER_OFFICES: tuple[tuple[str, str], ...] = tuple(tuple(x) for x in [
    ("Ahmedabad", "Ahmedabad"), ("Ahmedabad", "Ahmedabad Zonal Hub"), ("Ahmedabad", "Anand"), ("Ahmedabad", "Bhavnagar"),
    ("Ahmedabad", "Kutch"), ("Ahmedabad", "Mehsana"), ("Ahmedabad", "Rajkot"), ("Ahmedabad", "Surat"),
    ("Ahmedabad", "Vadodara"), ("Bengaluru", "Bengaluru"), ("Bengaluru", "Bengaluru - MFS"),
    ("Bengaluru", "Bengaluru Zone Hub"), ("Bengaluru", "Cochin"), ("Bengaluru", "Hubballi"), ("Bengaluru", "Kozhikode"),
    ("Bengaluru", "Mangaluru"), ("Bengaluru", "Mysuru"), ("Bhopal", "Bhopal"), ("Bhopal", "Bhopal Zonal Hub"),
    ("Bhopal", "Bilaspur"), ("Bhopal", "Gwalior"), ("Bhopal", "Indore"), ("Bhopal", "Jabalpur"), ("Bhopal", "Nagpur"),
    ("Bhopal", "Raipur"), ("Bhubaneswar", "Bhubaneswar"), ("Bhubaneswar", "Bhubaneswar Zonal Hub"),
    ("Bhubaneswar", "Brahmapur"), ("Bhubaneswar", "Cuttack"), ("Bhubaneswar", "Sambalpur"), ("Chandigarh", "Bathinda"),
    ("Chandigarh", "Chandigarh Zone HUB"), ("Chandigarh", "Chandigarh(Z)"), ("Chandigarh", "Dehradun"),
    ("Chandigarh", "Jammu"), ("Chandigarh", "Ludhiana"), ("Chandigarh", "Ludhiana-FPO"), ("Chandigarh", "Srinagar"),
    ("Chennai", "Chennai"), ("Chennai", "Chennai Zone Hub"), ("Chennai", "Coimbatore"),
    ("Chennai", "GCMMF LTD, Chennai FPO"), ("Chennai", "Hyderabad"), ("Chennai", "Hyderabad FPO"),
    ("Chennai", "Madurai"), ("Chennai", "Portblair"), ("Chennai", "Vijayawada"), ("Chennai", "Vizag"),
    ("Delhi", "Ghaziabad FPO"), ("Delhi", "Gurugram Branch"), ("Delhi", "Gurugram FPO"), ("Delhi", "Kundli"),
    ("Delhi", "Noida FPO"), ("Delhi", "North Delhi"), ("Delhi", "North Delhi FPO"), ("Delhi", "Rohtak"),
    ("Delhi", "Rohtak FPO"), ("Delhi", "South Delhi"), ("Delhi", "South Delhi FPO"), ("Delhi", "West Delhi FPO"),
    ("Guwahati", "Agartala"), ("Guwahati", "Bongaigaon"), ("Guwahati", "Guwahati"), ("Guwahati", "Imphal"),
    ("Guwahati", "Jorhat"), ("Guwahati", "Shillong"), ("Guwahati", "Silchar"), ("Guwahati", "Tezpur"),
    ("Jaipur", "Bikaner"), ("Jaipur", "Jaipur"), ("Jaipur", "Jaipur Zonal Hub"), ("Jaipur", "Jodhpur"),
    ("Jaipur", "Kota"), ("Jaipur", "Udaipur"), ("Kolkata", "Coochbehar"), ("Kolkata", "Durgapur"),
    ("Kolkata", "Howrah"), ("Kolkata", "Kalyani"), ("Kolkata", "Kharagpur"), ("Kolkata", "Kolkata"),
    ("Kolkata", "KOLKATA ZONAL HUB"), ("Kolkata", "MFS - Kolkata"), ("Kolkata", "North Kolkata FPO"),
    ("Kolkata", "Siliguri"), ("Kolkata", "South Kolkata FPO"), ("Lucknow", "Agra"), ("Lucknow", "Bareilly"),
    ("Lucknow", "Ghaziabad"), ("Lucknow", "Gorakhpur"), ("Lucknow", "Kanpur"), ("Lucknow", "Lucknow"),
    ("Lucknow", "Lucknow Zone Hub"), ("Lucknow", "Meerut"), ("Lucknow", "Prayagraj"), ("Lucknow", "Varanasi"),
    ("Mumbai", "Boisar FPO"), ("Mumbai", "Mumbai - MFS"), ("Mumbai", "Mumbai Branch"), ("Mumbai", "Mumbai Zonal Hub"),
    ("Mumbai", "Navi Mumbai FPO"), ("Mumbai", "South Mumbai FPO"), ("Mumbai", "Thane"), ("Mumbai", "Thane FPO"),
    ("Mumbai", "Virar"), ("Mumbai", "West Mumbai"), ("Mumbai", "West Mumbai FPO"), ("Patna", "Bhagalpur"),
    ("Patna", "Jamshedpur"), ("Patna", "Muzaffarpur"), ("Patna", "Patna"), ("Patna", "PATNA ZONE HUB"),
    ("Patna", "Ranchi"), ("Pune", "Aurangabad"), ("Pune", "Goa"), ("Pune", "Nashik"), ("Pune", "Pune"),
    ("Pune", "Pune FPO"), ("Pune", "Pune Zonal Hub"), ("Pune", "Pune-II"), ("Pune", "Solapur"),
])

LG_COLS = ("Dry", "Wet", "Frozen")


def lg_class(name: str) -> str:
    n = str(name).lower()
    if "wet" in n or "refrig" in n:
        return "Wet"
    if "frozen" in n or "forzen" in n or "icecream" in n or "ice cream" in n:
        return "Frozen"
    return "Dry"              # "General (Dry&others)" and anything unassigned


def _pick_player(name: str, channel: str) -> str:
    for player, rx, channels in _COMPILED:
        if (channels is None or channel in channels) and rx.search(name):
            return player
    return LOCAL


# ---------------------------------------------------------------- aggregation
def records(primary: pd.DataFrame, secondary: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One row per source line with: zone, office, player, lg, mk (product key), cy, ly (Rs crore)."""
    notes: dict = {"unmapped_primary": defaultdict(float), "others_retailers": defaultdict(float)}
    p = pd.DataFrame({
        "zone": primary["zone"], "office": primary["branch"],
        "g4": primary["g4"].astype(str).map(clean_name),
        "lg": primary["lg"].map(lg_class), "mat": primary["mat"],
        # the SAP figures are in lakhs and shown to 2 decimals; the finished report adds up these shown values
        "cy": primary["cy"].round(2) / 100.0, "ly": primary["ly"].round(2) / 100.0,
    })
    known = {x.lower() for x in PLAYERS if x != LOCAL}
    names = {x.lower(): x for x in PLAYERS}
    p["player"] = [names[g.lower()] if g.lower() in known else LOCAL for g in p["g4"]]
    for g, v in zip(p["g4"], p["cy"]):
        if norm_key(g) not in KNOWN_LOCAL_G4 and g.lower() not in known:
            notes["unmapped_primary"][g] += float(v)

    ch = secondary["chc"].astype(str).str.strip()
    ret = secondary["ret"].astype(str).map(clean_name)
    s = pd.DataFrame({
        "zone": secondary["zone"], "office": secondary["so"],
        "lg": secondary["lg"].map(lg_class), "mat": secondary["mat"],
        "cy": secondary["cy"] / 1e4, "ly": secondary["ly"] / 1e4,       # thousand rupees -> crore
    })
    s["player"] = [_pick_player(r, c) for r, c in zip(ret, ch)]
    for r, pl, v in zip(ret, s["player"], s["cy"]):
        if pl == LOCAL:
            notes["others_retailers"][r] += float(v)

    rec = pd.concat([p[["zone", "office", "player", "lg", "mat", "cy", "ly"]],
                     s[["zone", "office", "player", "lg", "mat", "cy", "ly"]]], ignore_index=True)
    rec["mk"] = rec["mat"].map(lambda x: norm_key(clean_name(x)))
    rec["zk"] = rec["zone"].map(lambda x: norm_key(clean_name(x)))
    rec["_all"] = 0
    rec["bk"] = rec["office"].map(lambda x: norm_key(clean_name(x)))
    return rec, notes


def _agg(rec: pd.DataFrame, scope: list[str], by_player: bool, by_lg: bool, year: str):
    """Value = plain sum. SKU count = distinct products that have a positive net value in at least one
    branch x player (x loading group) cell - a product netting to zero in one branch does not cancel another's."""
    keys = scope + (["player"] if by_player else []) + (["lg"] if by_lg else [])
    val = rec.groupby(keys)[year].sum()
    fine = list(dict.fromkeys(["zk", "bk", "player"] + keys))
    net = rec.groupby(fine + ["mk"], as_index=False)[year].sum()
    pos = net[net[year] > 0].drop_duplicates(keys + ["mk"])
    sku = pos.groupby(keys).size()
    return val, sku


def build(primary: pd.DataFrame, secondary: pd.DataFrame) -> dict:
    """Returns {'offices': [(zone, office)...ordered], 'value': {...}, 'sku': {...}, 'notes': {...}}.

    value[year][(scope, player, lg)] / sku[year][...] where scope = ('b', zk, bk) | ('z', zk) | ('a',),
    player = a player name or None (all players), lg = Dry/Wet/Frozen or None (all).
    """
    rec, notes = records(primary, secondary)
    value = {"cy": {}, "ly": {}}
    sku = {"cy": {}, "ly": {}}
    scopes = {"b": ["zk", "bk"], "z": ["zk"], "a": []}
    for year in ("cy", "ly"):
        for tag, cols in scopes.items():
            for by_p in (True, False):
                for by_l in (True, False):
                    v, k = _agg(rec, cols or ["_all"], by_p, by_l, year)     # "_all" = whole country
                    for tgt, ser in ((value[year], v), (sku[year], k)):
                        for idx, x in ser.items():
                            idx = idx if isinstance(idx, tuple) else (idx,)
                            n = len(cols) if cols else 1
                            sc = (tag,) + (tuple(idx[:n]) if cols else ())
                            rest = list(idx[n:])
                            pl = rest.pop(0) if by_p else None
                            lg = rest.pop(0) if by_l else None
                            tgt[(sc, pl, lg)] = float(x)

    # the offices: the ones of the existing report first, plus any new one found in the files
    master = {}
    for z, o in MASTER_OFFICES:
        master[(norm_key(z), norm_key(o))] = (z, o)
    seen = rec.drop_duplicates(["zk", "bk"])
    new = []
    for z, o, zk, bk in zip(seen["zone"], seen["office"], seen["zk"], seen["bk"]):
        if (zk, bk) not in master:
            master[(zk, bk)] = (clean_name(z), clean_name(o))
            new.append((clean_name(z), clean_name(o)))
    offices = sorted(master.items(), key=lambda kv: (kv[1][0].lower(), kv[1][1].lower()))
    notes["new_offices"] = new
    notes["unmapped_primary"] = dict(notes["unmapped_primary"])
    top = sorted(notes["others_retailers"].items(), key=lambda kv: -kv[1])[:8]
    notes["top_others"] = [(n, round(v, 3)) for n, v in top]
    del notes["others_retailers"]
    return {"offices": [(k, v[0], v[1]) for k, v in offices], "value": value, "sku": sku, "notes": notes,
            "total_value": value["cy"].get((("a", ), None, None), 0.0)}
