"""The catalogue of the website: which raw files exist and which reports can be made from them.

TO ADD A NEW REPORT
  1. If it needs a raw file the app does not know yet, add an InputSpec to INPUTS
     (how to recognise the file, which columns, what the template looks like).
  2. Add a ReportSpec to REPORTS (title, which inputs it needs).
  3. Add its Excel writer to reports/excel.py and register it in excel.WRITERS.
The home page, the "files you need" list, the template downloads, the upload boxes and the
month picker are all generated from this file.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class InputSpec:
    kind: str                       # internal id
    label: str                      # shown to the user
    sap_title: str                  # text in cell A1 of the real export
    short: str                      # 5-8 words shown on the upload card
    what: str                       # one plain sentence: what the file contains
    how: str                        # where the user gets it
    detect: tuple[str, ...]         # lower-case phrases; the file is this kind if ANY appears in its header
    layout: tuple[str, ...]         # internal column names, in order, of the data rows
    numeric: tuple[str, ...]        # which of those columns are numbers
    group_row: tuple                # template header row 1 (month placeholders use {MON})
    header_row: tuple               # template header row 2 (None = continuation of the cell to its left)
    columns: tuple[tuple[str, str], ...]   # (column heading, what it holds) for the Read-me sheet
    samples: tuple[tuple, ...]      # three made-up rows
    title: str = ""                 # phrase in the rows above the headings that identifies this file (checked first)
    has_month: bool = True          # False: the export carries no month; the report month is chosen on the page
    require: tuple[str, ...] = ()   # columns that must be filled, otherwise the row is a subtotal line and is dropped
    filename_hint: str = ""        # example file name; {MON} / {YY} become the month of the row, e.g. SEP / 26


@dataclass(frozen=True)
class ReportSpec:
    id: str
    title: str
    tagline: str                    # one line under the title on the card
    description: str                # a few plain sentences on the report page
    inputs: tuple[str, ...]         # raw files it needs (keys of INPUTS)
    months: int = 1                 # how many consecutive months of data the report shows (and therefore needs)
    fields: tuple[str, ...] = ()    # per-branch numbers the report needs (it is available for a month only if all exist)
    accent: str = "#1f4e78"         # card colour
    stats: tuple[tuple[str, str], ...] = ()   # (field, label) headline numbers shown for a month
    notes: tuple[str, ...] = field(default_factory=tuple)
    engine: str = "months"          # how the report is made: "months" (reports/compute.py), "mfs" or "turnover"
    period: str = "month"           # "month": the page picks a month; "fy": it picks a financial year (files are per year)


INPUTS: dict[str, InputSpec] = {
    "longtail": InputSpec(
        kind="longtail",
        label="Longtail file",
        sap_title="Branch MSS/LSS With Sales History-Long Tail SKU (With UNIT)",
        short="Long-tail SKUs sold, in tonnes and value",
        what="Every long-tail SKU each branch sold this month, with its quantity (tonnes) and sales value (lakhs).",
        how="SAP export 'Branch MSS/LSS With Sales History - Long Tail SKU (With UNIT)' for the month. Usually saved as e.g. \"NOV 26 Longtail.xls\".",
        detect=("net weight",),
        layout=("zone", "so", "branch", "div", "divname", "matc", "mat", "netwt", "lg", "to", "inr"),
        numeric=("to", "inr"),
        group_row=("", None, None, None, None, None, None, None, "", "Sales Qty\nCMCY\n{MON}", "Sales value\nCMCY (Lks)\n{MON}"),
        header_row=("Zone", "Sales Office (AR)", None, "Division", None, "Material", None, "Net Weight", "Loading Group", "TO", "INR"),
        columns=(
            ("Zone", "Zone name, e.g. Ahmedabad"),
            ("Sales Office (AR)", "Two columns: office code (GF01) and branch name (Ahmedabad)"),
            ("Division", "Two columns: division code (10) and name (Milk Products)"),
            ("Material", "Two columns: material code and product name"),
            ("Net Weight", "Pack weight, e.g. 0.200 KG"),
            ("Loading Group", "Must be 'General (Dry&others)' or 'Wet (Refrigerated)'. Anything else (e.g. Frozen) is ignored."),
            ("TO", "Sales quantity in tonnes. Use the exact value, not a rounded one."),
            ("INR", "Sales value in lakhs. Use the exact value, not a rounded one."),
        ),
        samples=(
            ("Sample Zone", "GF01", "Sample Branch", "10", "Milk Products", "SAMPLE01", "Sample Product A 24x200 Gm", "0.200 KG", "Wet (Refrigerated)", 3.25, 12.5),
            ("Sample Zone", "GF01", "Sample Branch", "10", "Milk Products", "SAMPLE02", "Sample Product B 12x1 Ltr", "1.000 KG", "General (Dry&others)", 0.42, 1.8),
            ("Sample Zone", "GF02", "Sample Branch 2", "70", "Edible Oil", "SAMPLE03", "Sample Product C 4x5 L", "5.000 KG", "General (Dry&others)", 1.1, 4.2),
        ),
        filename_hint="{MON} {YY} Longtail.xls",
    ),
    "pareto": InputSpec(
        kind="pareto",
        label="Pareto + Longtail file",
        sap_title="Depot MSS/LSS( With Sales History) With Unit",
        short="All SKUs sold, Pareto and long tail",
        what="Every SKU each branch sold this month (Pareto and long tail together), with its sales value (lakhs).",
        how="SAP export 'Depot MSS/LSS (With Sales History) With Unit' for the month. Usually saved as e.g. \"NOV 26 Pareto + Longtail.xls\".",
        detect=("loading group",),
        layout=("zone", "so", "branch", "divname", "mat", "lg", "inr"),
        numeric=("inr",),
        group_row=("", None, None, None, None, "", "Sales value\nCMCY (Lks)\n{MON}"),
        header_row=("Zone", "Sales Office (AR)", None, "Division", "Material", "Loading Group", "INR"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office (AR)", "Two columns: office code and branch name"),
            ("Division", "Division name, e.g. Milk Products"),
            ("Material", "Product name"),
            ("Loading Group", "'General (Dry&others)' or 'Wet (Refrigerated)'; others are ignored"),
            ("INR", "Sales value in lakhs (exact value)"),
        ),
        samples=(
            ("Sample Zone", "GF01", "Sample Branch", "Milk Products", "Sample Product A 24x200 Gm", "Wet (Refrigerated)", 12.5),
            ("Sample Zone", "GF01", "Sample Branch", "Milk Products", "Sample Product B 12x1 Ltr", "General (Dry&others)", 80.2),
            ("Sample Zone", "GF02", "Sample Branch 2", "Edible Oil", "Sample Product C 4x5 L", "General (Dry&others)", 4.2),
        ),
        filename_hint="{MON} {YY} Pareto + Longtail.xls",
    ),
    "dispatch": InputSpec(
        kind="dispatch",
        label="Dispatch file",
        sap_title="New Sales Stock Dispatch Long Tail SKU - Month End Stock",
        short="Plan, dispatch, receipts and sales per SKU",
        what="For every long-tail SKU in each branch: the sales plan, what was dispatched, what was received and what was sold.",
        how="SAP export 'New Sales Stock Dispatch Long Tail SKU - Month End Stock' for the month. Usually saved as e.g. \"DISPATCH_LONGTAIL_NOV.xls\".",
        detect=("branch sales plan", "receipts"),
        layout=("zone", "so", "branch", "matc", "mat", "plan", "disp", "rec", "sales"),
        numeric=("plan", "disp", "rec", "sales"),
        group_row=("", None, None, None, "", "Branch Sales Plan\n{MON}", "Dispatch\nCMCY", "Receipts\nCMCY", "Sales\nCMCY\n{MON}"),
        header_row=("Zone", "Sales Office (AR)", None, "Material", "", "ST", "", "EA", "EA"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office (AR)", "Two columns: office code and branch name"),
            ("Material", "Two columns: material code and product name"),
            ("Branch Sales Plan", "Planned quantity for the month. A SKU counts as planned when this is above 0."),
            ("Dispatch", "Quantity dispatched to the branch"),
            ("Receipts", "Quantity received by the branch. A SKU counts as received when this is above 0."),
            ("Sales", "Quantity sold"),
        ),
        samples=(
            ("Sample Zone", "GF01", "Sample Branch", "SAMPLE01", "Sample Product A 24x200 Gm", 47, 408, 408, 359),
            ("Sample Zone", "GF01", "Sample Branch", "SAMPLE02", "Sample Product B 12x1 Ltr", 65, 318, 318, 282),
            ("Sample Zone", "GF02", "Sample Branch 2", "SAMPLE03", "Sample Product C 4x5 L", 12, "", "", ""),
        ),
        filename_hint="DISPATCH_LONGTAIL_{MON}.xls",
    ),
    "mfs_primary": InputSpec(
        kind="mfs_primary",
        label="Primary file",
        sap_title="Depot MSS/LSS( With Sales History) With Unit",
        short="Branch sales to e-commerce and modern-format customers",
        what="Every product each branch sold to its e-commerce / modern-format customers (April up to the report month), "
             "with the customer name (Blinkit, D-Mart...) in 'Customer group 4'.",
        how="SAP export 'Depot MSS/LSS (With Sales History) With Unit' for your product group, April up to the report month. "
            "Usually saved as e.g. \"primary sweets.xls\".",
        detect=("depot mss",),
        layout=("zone", "so", "branch", "cgc", "cg", "g4c", "g4", "divc", "divname", "mat", "lg", "cy", "ly"),
        numeric=("cy", "ly"),
        group_row=("", None, None, None, None, None, None, None, None, None, "", "Cum Sales\nValue CY\n(Lks)", "Cum Sales\nValue LY\n(Lks)"),
        header_row=("Zone", "Sales Office (AR)", None, "Customer Group", None, "Customer group 4", None, "Material Division", None,
                    "Material", "Loading Group", "INR", "INR"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office (AR)", "Two columns: office code (GF01) and branch name (Ahmedabad)"),
            ("Customer Group", "Two columns: code and name, e.g. e-commerce, Modern Format stores"),
            ("Customer group 4", "Two columns: code and the customer's name (Blinkit, Zepto, D-Mart...). This decides the column in the report."),
            ("Material Division", "Two columns: code and name"),
            ("Material", "Product name"),
            ("Loading Group", "Dry = General (Dry&others), Wet = Wet (Refrigerated), Frozen"),
            ("INR (this year)", "Sales value from April to the report month, in lakhs"),
            ("INR (last year)", "The same period last year, in lakhs"),
        ),
        samples=(
            ("Sample Zone", "GF01", "Sample Branch", "04", "Modern Format stores", "M06", "D-Mart", "10", "Milk Products",
             "Sample Product A 24x200 Gm", "General (Dry&others)", 12.5, 10.1),
            ("Sample Zone", "GF01", "Sample Branch", "30", "e-commerce", "E08", "Blinkit", "10", "Milk Products",
             "Sample Product B 12x1 Kg", "Wet (Refrigerated)", 33.25, ""),
            ("Sample Zone", "GF02", "Sample Branch 2", "30", "e-commerce", "E18", "Zepto", "30", "Frozen Products",
             "Sample Product C 4x5 L", "Forzen (IceCreamDiv)", 4.0, 2.5),
        ),
        title="customer group 4",
        has_month=False,
        require=("mat",),
        filename_hint="primary file.xls",
    ),
    "mfs_secondary": InputSpec(
        kind="mfs_secondary",
        label="Secondary file",
        sap_title="Retailer's Sales Data with Unit",
        short="Branch sales to individual retailers, by channel",
        what="Every product each branch sold to each retailer (April up to the report month), grouped by channel "
             "(MFS National, MFS Local, MFS Online). The retailer's name decides which player it belongs to.",
        how="SAP export 'Retailer's Sales Data with Unit' for your product group, April up to the report month. "
            "Usually saved as e.g. \"Secondary sweets.xls\".",
        detect=("retailer's sales data", "retailers sales data"),
        layout=("zone", "so", "chc", "chn", "retc", "ret", "divc", "divname", "matc", "mat", "lg", "cy", "ly"),
        numeric=("cy", "ly"),
        group_row=("", None, None, None, None, None, None, None, None, None, "", "Cum Sales\nValue CY", "Cum Sales\nValue LY"),
        header_row=("Zone", "Sales Office", "Channel", None, "Retailer", None, "Material Division", None, "Material", None,
                    "Loading Group", "* 1,000 INR", "* 1,000 INR"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office", "Branch name"),
            ("Channel", "Two columns: code and name (MFS National, MFS Local, MFS Online)"),
            ("Retailer", "Two columns: retailer code and retailer name"),
            ("Material Division", "Two columns: code and name"),
            ("Material", "Two columns: material code and product name"),
            ("Loading Group", "Dry = General (Dry&others), Wet = Wet (Refrigerated), Frozen"),
            ("* 1,000 INR (this year)", "Sales value from April to the report month, in thousands of rupees"),
            ("* 1,000 INR (last year)", "The same period last year, in thousands of rupees"),
        ),
        samples=(
            ("Sample Zone", "Sample Branch", "F01", "MFS National", "2000001/200000100001", "AVENUE SUPERMARTS LTD (SAMPLE)",
             "10", "Milk Products", "SAMPLE01", "Sample Product A 24x200 Gm", "General (Dry&others)", 28.5, 31.2),
            ("Sample Zone", "Sample Branch", "G01", "MFS Local", "2000002/200000200001", "Sample General Store",
             "10", "Milk Products", "SAMPLE02", "Sample Product B 12x1 Kg", "Wet (Refrigerated)", 4.2, ""),
            ("Sample Zone", "Sample Branch 2", "H01", "MFS Online", "2000003/200000300001", "ZOMATO HYPERPURE PVT LTD",
             "30", "Frozen Products", "SAMPLE03", "Sample Product C 4x5 L", "Forzen (IceCreamDiv)", 51.0, 40.0),
        ),
        title="retailer's sales data",
        has_month=False,
        require=("mat",),
        filename_hint="secondary file.xls",
    ),
    "turnover_longtail": InputSpec(
        kind="turnover_longtail",
        label="Long Tail file",
        sap_title="Depot Month Wise Sales Trend(Value) - Long Tail",
        short="Long tail sales by month, this year and last year",
        what="Sales value of the long tail products for each rep and division, month by month, this year and last year.",
        how="SAP report 'Depot Month Wise Sales Trend (Value) - Long Tail', one file per financial year, e.g. 'LONGTAIL 2026 and 2025.xls' (this year = 2026-27).",
        detect=("depot month wise sales trend(value) - long tail",),
        layout=("zone", "so", "ffr", "div", "m0_cy", "m0_ly", "m1_cy", "m1_ly", "m2_cy", "m2_ly", "m3_cy", "m3_ly", "m4_cy", "m4_ly", "m5_cy", "m5_ly", "m6_cy", "m6_ly", "m7_cy", "m7_ly", "m8_cy", "m8_ly", "m9_cy", "m9_ly", "m10_cy", "m10_ly", "m11_cy", "m11_ly", "tot_cy", "tot_ly"),
        numeric=("m0_cy", "m0_ly", "m1_cy", "m1_ly", "m2_cy", "m2_ly", "m3_cy", "m3_ly", "m4_cy", "m4_ly", "m5_cy", "m5_ly", "m6_cy", "m6_ly", "m7_cy", "m7_ly", "m8_cy", "m8_ly", "m9_cy", "m9_ly", "m10_cy", "m10_ly", "m11_cy", "m11_ly", "tot_cy", "tot_ly"),
        group_row=("", None, None, "Posting period", "Apr", "Apr", "May", "May", "Jun", "Jun", "Jul", "Jul", "Aug", "Aug", "Sep", "Sep", "Oct", "Oct", "Nov", "Nov", "Dec", "Dec", "Jan", "Jan", "Feb", "Feb", "Mar", "Mar", "Overall Result", "Overall Result"),
        header_row=("Zone", "Sales Office", "Field Force Rep (FFR)", "Division", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office", "Branch name"),
            ("Field Force Rep (FFR)", "The sales representative"),
            ("Division", "Product division: Milk Products, Fresh Products, Frozen Products, Cattle Feed, Edible Oil, Other Products (Stock Transfer is ignored)"),
            ("Apr ... Mar (this year)", "Sales value in rupees for each month, April to March, this year"),
            ("Apr ... Mar (last year)", "The same months last year (each month has two columns: this year, then last year)"),
        ),
        samples=(
            ("Kolkata", "Sample Branch", "SAMPLE REP ONE", "Milk Products", 1250000.0, 1125000.0, 1312500.0, 1170000.0, 1375000.0, 1215000.0, 1437500.0, 1260000.0, 1500000.0, 1305000.0, 1562500.0, 1350000.0, 1625000.0, 1395000.0, '', 1440000.0, '', 1485000.0, '', 1530000.0, '', 1575000.0, '', 1620000.0, 10062500.0, 16470000.0),
            ("Kolkata", "Sample Branch", "SAMPLE REP ONE", "Fresh Products", 830000.0, 747000.0, 871500.0, 776880.0, 913000.0, 806760.0, 954500.0, 836640.0, 996000.0, 866520.0, 1037500.0, 896400.0, 1079000.0, 926280.0, '', 956160.0, '', 986040.0, '', 1015920.0, '', 1045800.0, '', 1075680.0, 6681500.0, 10936080.0),
            ("Guwahati", "Sample Branch 2", "SAMPLE REP TWO", "Frozen Products", 410000.0, 369000.0, 430500.0, 383760.0, 451000.0, 398520.0, 471500.0, 413280.0, 492000.0, 428040.0, 512500.0, 442800.0, 533000.0, 457560.0, '', 472320.0, '', 487080.0, '', 501840.0, '', 516600.0, '', 531360.0, 3300500.0, 5402160.0),
        ),
        title="depot month wise sales trend(value) - long tail",
        has_month=False,
        require=("div",),
        filename_hint="LONGTAIL {FY} and {PFY}.xls",
    ),
    "turnover_total": InputSpec(
        kind="turnover_total",
        label="Total file",
        sap_title="Depot Month Wise Sales Trend(Value)",
        short="All sales by month, this year and last year",
        what="Sales value of all products for each rep and division, month by month, this year and last year.",
        how="SAP report 'Depot Month Wise Sales Trend (Value)', one file per financial year, e.g. 'TOTAL 2026 and 2025.xls' (this year = 2026-27).",
        detect=("depot month wise sales trend(value)",),
        layout=("zone", "so", "ffr", "div", "m0_cy", "m0_ly", "m1_cy", "m1_ly", "m2_cy", "m2_ly", "m3_cy", "m3_ly", "m4_cy", "m4_ly", "m5_cy", "m5_ly", "m6_cy", "m6_ly", "m7_cy", "m7_ly", "m8_cy", "m8_ly", "m9_cy", "m9_ly", "m10_cy", "m10_ly", "m11_cy", "m11_ly", "tot_cy", "tot_ly"),
        numeric=("m0_cy", "m0_ly", "m1_cy", "m1_ly", "m2_cy", "m2_ly", "m3_cy", "m3_ly", "m4_cy", "m4_ly", "m5_cy", "m5_ly", "m6_cy", "m6_ly", "m7_cy", "m7_ly", "m8_cy", "m8_ly", "m9_cy", "m9_ly", "m10_cy", "m10_ly", "m11_cy", "m11_ly", "tot_cy", "tot_ly"),
        group_row=("", None, None, "Posting period", "Apr", "Apr", "May", "May", "Jun", "Jun", "Jul", "Jul", "Aug", "Aug", "Sep", "Sep", "Oct", "Oct", "Nov", "Nov", "Dec", "Dec", "Jan", "Jan", "Feb", "Feb", "Mar", "Mar", "Overall Result", "Overall Result"),
        header_row=("Zone", "Sales Office", "Field Force Rep (FFR)", "Division", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR", "INR"),
        columns=(
            ("Zone", "Zone name"),
            ("Sales Office", "Branch name"),
            ("Field Force Rep (FFR)", "The sales representative"),
            ("Division", "Product division: Milk Products, Fresh Products, Frozen Products, Cattle Feed, Edible Oil, Other Products (Stock Transfer is ignored)"),
            ("Apr ... Mar (this year)", "Sales value in rupees for each month, April to March, this year"),
            ("Apr ... Mar (last year)", "The same months last year (each month has two columns: this year, then last year)"),
        ),
        samples=(
            ("Kolkata", "Sample Branch", "SAMPLE REP ONE", "Milk Products", 1250000.0, 1125000.0, 1312500.0, 1170000.0, 1375000.0, 1215000.0, 1437500.0, 1260000.0, 1500000.0, 1305000.0, 1562500.0, 1350000.0, 1625000.0, 1395000.0, '', 1440000.0, '', 1485000.0, '', 1530000.0, '', 1575000.0, '', 1620000.0, 10062500.0, 16470000.0),
            ("Kolkata", "Sample Branch", "SAMPLE REP ONE", "Fresh Products", 830000.0, 747000.0, 871500.0, 776880.0, 913000.0, 806760.0, 954500.0, 836640.0, 996000.0, 866520.0, 1037500.0, 896400.0, 1079000.0, 926280.0, '', 956160.0, '', 986040.0, '', 1015920.0, '', 1045800.0, '', 1075680.0, 6681500.0, 10936080.0),
            ("Guwahati", "Sample Branch 2", "SAMPLE REP TWO", "Frozen Products", 410000.0, 369000.0, 430500.0, 383760.0, 451000.0, 398520.0, 471500.0, 413280.0, 492000.0, 428040.0, 512500.0, 442800.0, 533000.0, 457560.0, '', 472320.0, '', 487080.0, '', 501840.0, '', 516600.0, '', 531360.0, 3300500.0, 5402160.0),
        ),
        title="depot month wise sales trend(value)",
        has_month=False,
        require=("div",),
        filename_hint="TOTAL {FY} and {PFY}.xls",
    ),
}


REPORTS: dict[str, ReportSpec] = {
    "longtail": ReportSpec(
        id="longtail",
        title="Long Tail Analysis",
        tagline="Dry and chilled long-tail SKUs per branch",
        description="Last 3 months, branch-wise, with net addition.",
        inputs=("longtail", "pareto"),
        months=3,
        fields=("dry", "chilled", "lt"),
        accent="#e07b00",
        stats=(("dry", "Dry SKUs"), ("chilled", "Chilled SKUs"), ("lt", "Total long tail SKUs")),
    ),
    "sku": ReportSpec(
        id="sku",
        title="SKU Count Analysis",
        tagline="Total, Pareto and Potential Pareto SKUs",
        description="Last 3 months, branch-wise, with net addition.",
        inputs=("longtail", "pareto"),
        months=3,
        fields=("total", "pareto", "potential"),
        accent="#1f4e78",
        stats=(("total", "Total SKUs"), ("pareto", "Pareto SKUs"), ("potential", "Potential Pareto")),
    ),
    "plan": ReportSpec(
        id="plan",
        title="Plan vs Receipt vs Actual Sales",
        tagline="Planned vs received vs sold, with adherence %",
        description="One month, branch-wise, with adherence to plan and receipts.",
        inputs=("longtail", "dispatch"),
        fields=("plan", "receipts", "lt"),
        accent="#0f9d6b",
        stats=(("plan", "SKUs planned"), ("receipts", "SKUs received"), ("lt", "SKUs sold")),
    ),
    "mfs": ReportSpec(
        id="mfs",
        title="MFS + E-com Branch x Player",
        tagline="What each branch sold to each customer",
        description="April up to the chosen month: sales value and SKU count for every branch and customer "
                    "(Blinkit, D-Mart, Zepto...), this year against last year, split Dry / Wet / Frozen.",
        inputs=("mfs_primary", "mfs_secondary"),
        accent="#7c3aed",
        engine="mfs",
    ),
    "turnover": ReportSpec(
        id="turnover",
        title="Division Turnover",
        tagline="Sales by zone, branch and sales rep",
        description="East Division sales (Rs crore) by category: half-years and full year against last year, "
                    "with the long tail shown next to the total. Zone, branch and rep tables.",
        inputs=("turnover_total", "turnover_longtail"),
        months=2,
        period="fy",
        accent="#0e7490",
        engine="turnover",
    ),
}
