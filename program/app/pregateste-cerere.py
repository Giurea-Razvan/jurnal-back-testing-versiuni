# Pregateste cererea pentru calcul (cerere.txt, pentru JurnalCalcul) si context.json (unde merge
# fiecare rand in foile de rezultate, pentru rezultate-in-tabel.py), din randurile alese din foaia
# "Semnalele notate de tine (din pagina de notare sau de mana)".
#
# Folosire:
#   python -I pregateste-cerere.py <intrare.json> <folder iesire>
#
# intrare.json:
#   {"setari": {"simbol": "US30", "buffer_intra": 3, "buffer_daily": 10, "pivot": 5, "anulare": 3},
#    "randuri": [{"id": "25.11.2026 14:31:05", "strategie": "Red Line", "interval": "", "tip": "Buy",
#                 "data": "24.11.2026", "ora": "18:09", "data_daily": "23.11.2026", "luata": "Nu",
#                 "pivot_schimbat": "", "fib0": "49400.5", "fib1": "50400", "fib_tf": "1H", "doar_fib": false}],
#    "existente": {"Rezultate KC si Red Line": {"<id>": 2}, "Rezultate 3PS": {}, "Rezultate Bull Bear": {}},
#    "prim_rand_liber": {"Rezultate KC si Red Line": 3, "Rezultate 3PS": 3, "Rezultate Bull Bear": 2}}
# (textele ca in Google Sheets: data dd.mm.yyyy, ora hh:mm; "existente" = randul pe care e deja id-ul, in foaia
#  scrisa de B11, si la "modificat, de recalculat": daca strategia noua e in alta foaie, randul vechi se sterge
#  dupa scriere, "De sters dupa scriere: ...";
#  coloanele din foaia de semnale: id = "Id-ul tranzactiei", strategie = "Strategie", interval =
#  "Time frame semnal 3PS", tip = "Tip intrare", data = "Data barului de semnal", ora = "Ora barului
#  de semnal", data_daily = "Data barului Daily dupa care se calculeaza managementurile Daily", luata = "Tranzactia a
#  fost luata in cont real / Prop?", pivot_schimbat = "Baruri folosite ca pivot (gol = standard,
#  5 baruri)", fib0 = "Pretul de la nivelul 0 al Fib-ului pentru management", fib1 = "Pretul de la
#  nivelul 1 al Fib-ului pentru management" (ultimele trei doar la
#  KC si Red Line; fib0 si fib1 goale = variantele Fib asteapta preturile), fib_tf = "Time frame-ul
#  pe care e tras Fib-ul pentru management" (3 min, 15 min, 1H, 4H, Daily, Weekly, Monthly, "Nu exista Fib
#  pentru management" sau gol; atunci variantele Fib primesc "fara Fib pentru management"); doar_fib = true cand B11 spune "preturile Fib
#  scrise, de calculat" sau "preturile sau time frame-ul Fib schimbate, de recalculat" (se rescriu doar coloanele Fib ale randului);
#  "setari" vine din 'Setari si informatii utile'!B2:B6)
#
# Scrie in folderul de iesire cerere.txt si context.json si arata randurile sarite, cu motivul.
import datetime
import json
import os
import re
import sys

SHEET_A, SHEET_B, SHEET_C = "Rezultate KC si Red Line", "Rezultate 3PS", "Rezultate Bull Bear"
CATEGORIES = {"KC": ("A", SHEET_A), "Red Line": ("A", SHEET_A),
              "3PS": ("B", SHEET_B), "Bull Bear": ("C", SHEET_C)}
DATE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")
# o data fara formatul coloanei poate veni in forma americana (luna/zi/an, ora cu AM/PM) cand
# randul lui nu a primit formatul coloanei
DATE_US = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?(?:\s*([AaPp][Mm]))?$")
BASE = datetime.datetime(1899, 12, 30)
NO_FIB = "Nu exista Fib pentru management"
FIB_TFS = ("3 min", "15 min", "1H", "4H", "Daily", "Weekly", "Monthly", NO_FIB)


def parse_date(text):
    t = (text or "").strip()
    m = DATE.match(t)
    if m:
        d, mo, y = (int(x) for x in m.groups())
    else:
        m = DATE_US.match(t)
        if not m:
            return None
        mo, d, y = (int(x) for x in m.groups())
    try:
        return datetime.datetime(y, mo, d)
    except ValueError:
        return None


def parse_time(text):
    m = TIME.match((text or "").strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and h < 12:
        h += 12
    if ampm == "AM" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    return h, mi


def parse_price(value):
    # pretul Fib: numar (din tabel) sau text "49400.5" / "49,400.50" / "49400,5"; None daca e gresit
    if isinstance(value, (int, float)):
        return float(value)
    t = str(value or "").strip().replace(" ", "")
    if "," in t and "." in t:
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        x = float(t)
    except ValueError:
        return None
    return x if x > 0 else None


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    out_dir = sys.argv[2]
    s = data["setari"]
    lines = ["S\tSYMBOL\t" + str(s["simbol"]),
             "S\tBUF_INTRA\t" + str(s["buffer_intra"]),
             "S\tBUF_DAILY\t" + str(s["buffer_daily"]),
             "S\tPIVOT_BARS\t" + str(s["pivot"]),
             "S\tEXPIRY_BARS\t" + str(s["anulare"])]
    existing = data.get("existente", {})
    next_free = dict(data.get("prim_rand_liber", {}))
    context, skipped, to_delete = {}, [], []

    for r in data["randuri"]:
        rid = (r.get("id") or "").strip()
        strategy = (r.get("strategie") or "").strip()
        if not rid:
            skipped.append(("(fara id)", "lipseste id-ul (coloana Id-ul tranzactiei)"))
            continue
        if "\t" in rid:
            skipped.append((rid, "id-ul are TAB"))
            continue
        if strategy not in CATEGORIES:
            skipped.append((rid, "strategie necunoscuta: " + strategy))
            continue
        cat, sheet = CATEGORIES[strategy]
        # in tabel "Buy" / "Sell" (ca butoanele paginii); JurnalCalcul primeste "buy" / "sell"
        tip = (r.get("tip") or "").strip()
        if tip.lower() not in ("buy", "sell"):
            skipped.append((rid, "tip necunoscut: " + tip))
            continue
        day = parse_date(r.get("data"))
        if day is None:
            skipped.append((rid, "data barei semnal lipseste sau e gresita: " + str(r.get("data"))))
            continue
        interval = (r.get("interval") or "").strip()
        if cat == "A":
            tf = "M3"
        elif cat == "B":
            if interval not in ("1H", "4H"):
                skipped.append((rid, "la 3PS lipseste time frame-ul (1H sau 4H)"))
                continue
            tf = "H1" if interval == "1H" else "H4"
        else:
            tf = "D1"
        hour_text, ora_serial = "", ""
        if tf != "D1":
            hm = parse_time(r.get("ora"))
            if hm is None:
                skipped.append((rid, "ora deschiderii barei lipseste sau e gresita: " + str(r.get("ora"))))
                continue
            hour_text = "%02d:%02d" % hm
            ora_serial = round((hm[0] * 60 + hm[1]) / 1440.0, 8)
        daily_text = ""
        if cat == "A" and (r.get("data_daily") or "").strip():
            dd = parse_date(r.get("data_daily"))
            if dd is None:
                skipped.append((rid, "data barei Daily e gresita: " + str(r.get("data_daily"))))
                continue
            daily_text = dd.strftime("%Y.%m.%d")
        pivot_text = ""
        pivot_raw = str(r.get("pivot_schimbat") or "").strip()
        if cat == "A" and pivot_raw:
            if not re.match(r"^\d+$", pivot_raw) or int(pivot_raw) < 1:
                skipped.append((rid, "bare pivot gresite (trebuie un numar de la 1 in sus): " + pivot_raw))
                continue
            pivot_text = str(int(pivot_raw))
        fib = ["", ""]
        fib_tf = str(r.get("fib_tf") or "").strip() if cat == "A" else ""
        if fib_tf and fib_tf not in FIB_TFS:
            skipped.append((rid, "time frame Fib necunoscut: " + fib_tf))
            continue
        if cat == "A":
            raw = [r.get("fib0"), r.get("fib1")]
            given = [str(x if x is not None else "").strip() != "" for x in raw]
            if any(given) and fib_tf == NO_FIB:
                skipped.append((rid, "scrie \"Nu exista Fib pentru management\", dar are si preturi Fib; il intrebi care e bun"))
                continue
            if any(given):
                prices = [parse_price(x) for x in raw]
                if not all(given) or None in prices:
                    skipped.append((rid, "preturile Fib: trebuie amandoua, ca numere (0: %s, 1: %s)" % tuple(raw)))
                    continue
                fib = ["%.2f" % p for p in prices]
        only_fib = bool(r.get("doar_fib")) and cat == "A"

        row = existing.get(sheet, {}).get(rid)
        # o tranzactie modificata din pagina la alta strategie (ex. KC -> 3PS) are inca rezultatele vechi in alta
        # foaie: acolo randul se sterge DUPA ce se scriu rezultatele noi (vezi SKILL.md)
        for other, rows_other in existing.items():
            if other != sheet and rid in rows_other and not only_fib:
                to_delete.append((other, rows_other[rid], rid))
        if row is None:
            if only_fib:
                skipped.append((rid, "doar_fib, dar randul nu e inca in foaia de rezultate"))
                continue
            row = next_free.get(sheet, 2)
            next_free[sheet] = row + 1
        lines.append("\t".join(["T", rid, cat, tip.lower(), tf, day.strftime("%Y.%m.%d"), hour_text, daily_text, pivot_text]
                               + fib))
        context[rid] = {"sheet": sheet, "row": row, "data": (day - BASE).days, "ora": ora_serial,
                        "strategie": strategy, "interval": interval if cat == "B" else ("Daily" if cat == "C" else ""),
                        "tip": tip, "luata": (r.get("luata") or "").strip(), "doar_fib": only_fib,
                        "fib_tf": fib_tf, "fara_fib": fib_tf == NO_FIB}

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "cerere.txt"), "w", encoding="ascii", errors="replace", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "context.json"), "w", encoding="utf-8") as f:
        json.dump(context, f, ensure_ascii=False, indent=1)
    print("Randuri de calculat: %d" % len(context))
    for rid, why in skipped:
        print("Sarit: %s - %s" % (rid, why))
    # de jos in sus, ca stergerea unui rand sa nu mute randurile care mai sunt de sters in aceeasi foaie
    for other, row_old, rid in sorted(to_delete, key=lambda x: (x[0], -x[1])):
        print("De sters dupa scriere: %s randul %d (%s, mutata in alta foaie de rezultate)" % (other, row_old, rid))
    print("Fisiere: " + os.path.join(out_dir, "cerere.txt") + " si context.json")


if __name__ == "__main__":
    main()
