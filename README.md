# Monthly Reports

A small website that turns the monthly SAP exports into Excel reports.

## Every month
1. Open the website and sign in.
2. Click the report card you need.
3. **Step 1** lists the files it needs, with a *Download template* button for each.
4. **Step 2**: choose the report month, then put each file in its box. The app checks every file at once and says if it is the wrong file or the wrong month.
   Long Tail and SKU Count show **3 months**, so they ask for the files of each of the 3 months. Plan vs Receipt and MFS + E-com ask for that one month.
5. Click **Create report**. The Excel downloads.

**Nothing is stored.** The files are read, the report is made, and both are forgotten. Next month, upload the files again (all 3 months for the 3-month reports).

## The MFS + E-com report
Two files, for **any product group** (sweets, ghee, ...): the *Primary* file (branch sales to e-commerce / modern-format customers, in lakhs) and the *Secondary* file (branch sales to retailers, in thousand rupees). Both cover April up to the report month; they carry no month, so the month you pick on the page sets the report title.
The result has six sheets (SKU count and value, this year, this year vs last year, Dry / Wet / Frozen) per branch and customer.
* Value is in Rs crore. SKU count = products with a positive net value (a product that nets to zero in a branch does not count there).
* Primary rows are placed by *Customer group 4*; Secondary rows by the retailer's name and channel (rules in `reports/mfs.py`, `RULES`). Anything not recognised goes to *Local MFS/Others*; the page lists the biggest ones so you can spot a customer that needs its own column.
* All branches of the existing report are always listed (even with no sales); new branches found in the files are added. To add a new customer column or naming rule, edit `GROUPS` / `RULES` in `reports/mfs.py`.
* Checked against a finished November report: every SKU count matched; values matched in all but a few branch-customer cells (each off by under Rs 2 lakh, where that report classed a retailer by hand).

## The Division Turnover report
East Division sales (Rs crore) by category (Dairy, Fresh, Frozen, Cattle Feed, Other, Edible Oil, All Categories), with the Long Tail part beside the total. It needs two financial years: for each, the *Total* and the *Long Tail* "Depot Month Wise Sales Trend (Value)" files (each file holds that year and the year before). The page asks for a financial year and shows one row per year.
* Sheets: **Zone Wise**, **Branch Wise**, and one **FFR** sheet per period (Apr-Sep, Oct-Mar, full year, for both years). "Stock Transfer" is not counted as sales.
* Order of branches and reps = biggest first by this year + last year. Zones are numbered as in the existing report.
* The zones of the division are in `DIVISIONS` in `reports/turnover.py`; add a division there to report another one.
* Checked against the existing East Division reports: every number in the Zone, Branch and FFR (sheet-wise) reports matched.

## Running it
**On this computer only** (testing): `pip install -r requirements.txt`, then `python app.py` (or double-click run.bat).
The first time, the page asks you to create the first admin account.

**Online (for everyone):** see *Putting it online* below.

## People and sign-in
Everyone signs in. There are two kinds of people:
* **User**: uploads files for new months, downloads reports.
* **Admin**: the same, plus adds people, resets passwords, and sees the activity log (**Admin** link, top right). The first admin is created on the first visit (or from `ADMIN_PASSWORD` on a server). Nobody can be made admin, or deleted, from the website.

**Adding a person** (admin only): Admin -> *Add this user*. The site makes a password and shows it **once**; give it to them.
At their first sign-in they must choose their own password. Anyone can change it later (**Change password**, top right).
**Forgotten password**: Admin -> *Reset password* makes a new temporary one (shown once); the person chooses their own again at next sign-in.

Passwords are stored as salted hashes (nobody, not even the admin, can read them). Eight wrong tries lock a user name / address for 15 minutes.

## Putting it online
The app is one small container (`Dockerfile`). Use any host that can run a Docker container **and keep a persistent disk**
(Render, Railway, Fly.io, an Azure/AWS/Google VM...). A host that erases the disk loses the logins.

1. Create the service from this folder (it builds the `Dockerfile`). Mount a persistent disk at **/data** (it keeps the logins).
2. Set environment variables:

| Variable | Meaning |
|---|---|
| `ADMIN_PASSWORD` | **Required the first time.** Creates the first admin (user name `admin`, or `ADMIN_USER`). Ignored once any user exists. |
| `SECRET_KEY` | Optional. A long random text that signs the sign-in cookie. If missing, one is generated and kept in /data. |
| `DATABASE_URL` | Optional. A Postgres connection string (e.g. free Neon). When set, logins and the activity log are kept there instead of on disk. **Use this on free hosts** whose disk is wiped on restart. |
| `LONGTAIL_DATA_DIR` | Where data lives (the Dockerfile sets `/data`). |
| `HTTPS_ONLY=1`, `TRUST_PROXY=1` | Already set by the Dockerfile: secure cookies, and trust the host's HTTPS proxy. |
| `PORT` | Port to listen on (hosts usually set it). |

3. Open the site address, sign in as admin, add your people on the **Admin** page, and **change the first password**.
4. Check it works: `/healthz` answers `ok`. Keep at least **1 GB RAM** (a 3-month report reads six exports of about 25 MB each).



**Free setup (Render free + Neon free):** create a free Postgres at neon.tech, copy its connection string, then deploy `render.yaml` as a Render Blueprint and paste that string as `DATABASE_URL` (plus `ADMIN_USER` / `ADMIN_PASSWORD`). The free web service sleeps after 15 minutes without visits, so the first page after a quiet spell takes about a minute; fine for a monthly report. Do not use Render's own free Postgres (it is deleted after 30 days).

## Keeping it safe for years
* **Report data**: none is kept, so there is nothing to back up. The only things on the server's disk are the people (`users.json`), the cookie secret and the activity log (`audit.jsonl`), in `/data`. Keep that disk (or a copy of `users.json`) so people do not have to be added again.
* **Tests**: `pip install -r requirements-dev.txt`, then `python -m pytest`. Run them after every change and before every upgrade. They cover sign-in, permissions, the month rules and report making.
* **Upgrades**: `requirements.txt` pins exact versions. To upgrade, change a version, run the tests, then deploy.
* **If SAP changes a file's layout**: the upload will say the file could not be read. Fix the column positions for that file in `reports/registry.py` (the `InputSpec`), run the tests, deploy.

## Where things are
| Folder / file | What it is |
|---|---|
| `reports/registry.py` | **The catalogue**: every raw file and every report. Start here to add a report. |
| `reports/compute.py` | The counting rules |
| `reports/excel.py` | Writes the Excel reports |
| `reports/templates_xlsx.py` | Builds the template downloads |
| `data/users.json`, `secret.key`, `audit.jsonl` | People, the cookie secret, who made which report. No report data. |
| `reports/auth.py`, `reports/store.py` | Sign-in; the activity log |
| `reports/pipeline.py` | Checks the files, counts each month, writes the Excel |
| `tests/` | Automatic checks (`python -m pytest`) |

## Adding a new report later
1. New raw file needed? Add an `InputSpec` in `registry.py` (how to recognise it, its columns, sample rows).
   The template download and the upload box appear by themselves.
2. Add a `ReportSpec` in `registry.py` (title, description, which files it needs, which numbers it needs).
   Its card appears on the home page by itself.
3. Compute the new numbers in `compute.py` (store them on each branch) and write the Excel layout in `excel.py`
   (add it to the writer switch in `render`).

## Counting rules (see `reports/compute.py`)
* SKU sold = total sales value > 0 in the branch (exact values, not the 2-decimal display).
* Only Dry (General) and Chilled (Wet) loading groups; Frozen / "Not assigned" excluded.
* Pareto = Total SKUs - Long Tail SKUs. Potential Pareto = long-tail SKUs with >= 3 tonnes sales.
* Plan / Receipts = Dispatch SKUs with Plan / Receipts > 0; materials with no known loading group are kept.
* Report 3 needs only the Longtail and Dispatch files: "SKUs sold" = the Longtail file's long-tail count (identical with or without the Pareto file on the real Sep-Nov data).
* Zonal hubs, FPOs and HO are skipped; new branches (e.g. Bikaner) appear automatically as soon as they are in any uploaded file.
