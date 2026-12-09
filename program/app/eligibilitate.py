# Eligibilitatea in cont ("<money management>: eligibila in cont (overnight / intraday)", coloanele de la
# capatul foilor de rezultate), calculata de program, fara formule in tabel (fisierul trebuie sa mearga si la zeci de mii de
# tranzactii).
#
# Regula (aleasa de utilizator, 02.12.2026): pe fiecare money management, ca si cum ar fi luate toate
# tranzactiile cu el, in ordinea inchiderii barului de semnal; una noua in aceeasi directie (Buy / Sell, in
# aceeasi foaie de rezultate) e eligibila doar daca, la inchiderea barului ei, cea eligibila dinaintea ei s-a
# inchis sau e securizata (SL la intrare sau mai bine). Una care nu intra nu blocheaza pe nimeni. Doua
# conturi: overnight (permite tranzactii peste noapte) si intraday (tranzactia se inchide cel tarziu la 15:55
# ora New York; intra doar daca la acea ora nu mai era pending). In celula: Overnight / Intraday / Ambele /
# "Niciunul: precedenta nesecurizata"; gol cand tranzactia nu s-a deschis la acel money management (nici
# intr-un cont), la randurile cu eroare, fara data sau fara Buy / Sell. Randurile "manual" nu se ating.
#
# Datele de care are nevoie eligibilitatea stau pe calculator, intr-un fisier .csv pe fisier Google:
#   "Datele pentru eligibilitatea in cont - <numele fisierului Google>.csv", in folderul
#   "Datele pentru eligibilitatea in cont", langa copia MetaTrader a jurnalului (langa folderul MetaTrader5).
# Un rand pe tranzactie: foaia, id-ul, data, ora, intervalul, Buy / Sell, starea, ora inchiderii fortate si,
# pe fiecare money management: R-ul, data inchiderii, R-ul cu inchidere fortata, ora securizarii si valoarea
# scrisa ultima data in coloana "eligibila in cont". Fisierul se poate sterge: se reface o data din Google (--refa).
#
# Folosire (dupa ce s-au scris in tabel rezultatele din updates.json):
#   python -I eligibilitate.py --fisier "<numele fisierului Google>" --updates <updates.json> --stari <stari.json> --iesire <eligibilitate-updates.json>
#        stari.json: {"<foaie de rezultate>": {"A": <values din get_values '<foaie>'!A2:A>,
#                                               "G": <values din get_values '<foaie>'!G2:G>}, ...} (toate trei foile)
#        Cod 3: lipseste fisierul .csv; cod 4: in Google sunt randuri pe care .csv-ul nu le stie. Atunci:
#   python -I eligibilitate.py --fisier "<numele fisierului Google>" --refa <foi.json> --iesire <eligibilitate-updates.json>
#        foi.json: {"<foaie de rezultate>": <values din get_values '<foaie>'!A1:<ultima coloana>>, ...} (toate trei)
#   Apoi fiecare element din "updates" al iesirii cu update_values si, DUPA ce s-au scris toate:
#   python -I eligibilitate.py --fisier "<numele fisierului Google>" --confirma
#        (abia acum .csv-ul nou il inlocuieste pe cel vechi; fara confirmare, data viitoare se scriu din nou
#         celulele schimbate).
# Iesirea are si celula "Ultima completare a rezultatelor" (B16 din "Setari si informatii utile"): dupa ea
# programul Google care scrie "Rezumat rezultate" afla ca are de pus rezumatul la zi.
#   --folder <cale>: alt folder pentru .csv (pentru probe).
import csv
import datetime
import json
import os
import re
import sys

W = 5
# foile de rezultate: coloanele fixe, numarul de money management-uri, coloana orei inchiderii fortate
# (de la 0, ca in asezare.py / rezultate-in-tabel.py) si cum se afla durata barului de semnal
SHEETS = {
    "Rezultate KC si Red Line": {"fixed": 52, "nvar": 45, "forced": 50, "period": "3min"},
    "Rezultate 3PS": {"fixed": 21, "nvar": 7, "forced": 19, "period": "tf"},
    "Rezultate Bull Bear": {"fixed": 21, "nvar": 7, "forced": 19, "period": "tf"},
}
NVAR_MAX = 45
# valorile din celula (aceleasi ca in asezare.py si in programul rezumatului)
CH_NONE, CH_NIGHT, CH_PROP, CH_BOTH = "Niciunul: precedenta nesecurizata", "Overnight", "Intraday", "Ambele"
CODES = {0: CH_NONE, 1: CH_NIGHT, 2: CH_PROP, 3: CH_BOTH}
STAMP_RANGE = "'Setari si informatii utile'!B16"
BIG = 1e9
FOLDER = "Datele pentru eligibilitatea in cont"
HEAD = ["foaie", "id", "data", "ora", "interval", "tip", "stare", "inchidere_fortata"]
PARTS = ["r", "inchidere", "r_fortat", "securizata", "eligibila"]


def stop(code, text):
    print("EROARE: " + text)
    sys.exit(code)


def col_letter(i1):
    s = ""
    n = i1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


# ---- valori
def serial_text(x):
    # numarul Google Sheets -> "dd.mm.yyyy hh:mm:ss" (cum arata id-ul in tabel)
    t = datetime.datetime(1899, 12, 30) + datetime.timedelta(seconds=round(x * 86400))
    return t.strftime("%d.%m.%Y %H:%M:%S")


def serial_of(dt):
    delta = dt - datetime.datetime(1899, 12, 30)
    return delta.days + delta.seconds / 86400.0


DT = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})(?: (\d{1,2}):(\d{2})(?::(\d{2}))?)?$")
TM = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")
NUM = re.compile(r"^-?\d+(?:\.\d+)?(?:[eE]-?\d+)?R?$")


def parse_shown(text):
    # o celula citita cu get_values (cum o arata tabelul) -> numar sau text
    if text is None:
        return ""
    if is_num(text):
        return float(text)
    s = str(text)
    m = DT.match(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        h, mi, se = (int(m.group(i)) if m.group(i) else 0 for i in (4, 5, 6))
        return serial_of(datetime.datetime(y, mo, d, h, mi, se))
    m = TM.match(s)
    if m:
        return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)) / 86400.0
    if NUM.match(s):
        return float(s.rstrip("R"))
    return s


def cell_text(x):
    # pentru .csv
    if is_num(x):
        return repr(float(x))
    return "" if x is None else str(x)


def cell_value(s):
    # din .csv
    if s == "":
        return ""
    try:
        return float(s)
    except ValueError:
        return s


# ---- .csv
def mql5_root(start):
    # folderul MQL5 (cu Experts si Include, terminal64.exe deasupra), urcand din folderul scriptului
    f = os.path.abspath(start)
    while True:
        if (os.path.isdir(os.path.join(f, "Experts")) and os.path.isdir(os.path.join(f, "Include"))
                and os.path.isfile(os.path.join(os.path.dirname(f), "terminal64.exe"))):
            return f
        parent = os.path.dirname(f)
        if parent == f:
            return None
        f = parent


def csv_path(args):
    folder = args.get("folder")
    if not folder:
        root = mql5_root(os.path.dirname(os.path.abspath(__file__)))
        if not root:
            stop(2, "nu gasesc folderul MQL5 deasupra scriptului.")
        # langa folderul terminalului (MetaTrader5), ca si copia MetaTrader a jurnalului
        folder = os.path.join(os.path.dirname(os.path.dirname(root)), FOLDER)
    # semnele oprite de Windows in nume si semnele invizibile (ex. un Enter ramas in numele fisierului Google,
    # gasit la proba de client din 09.12.2026: Errno 22); Windows nu primeste nici spatiu sau punct la sfarsit
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", args["fisier"]).strip(" .") or "jurnal"
    return os.path.join(folder, FOLDER + " - " + name + ".csv")


def empty_trade(sheet, tid):
    return {"foaie": sheet, "id": tid, "data": "", "ora": "", "interval": "", "tip": "", "stare": "",
            "inchidere_fortata": "", "vars": [["", "", "", "", ""] for _ in range(NVAR_MAX)], "row": 0}


def load_csv(path):
    trades = {}
    with open(path, encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            t = empty_trade(rec["foaie"], rec["id"])
            for k in HEAD[2:]:
                t[k] = cell_value(rec[k]) if k in ("data", "ora", "inchidere_fortata") else rec[k]
            for k in range(NVAR_MAX):
                t["vars"][k] = [cell_value(rec["%s_%d" % (p, k + 1)]) if p != "eligibila" else rec["%s_%d" % (p, k + 1)]
                                for p in PARTS]
            trades[(t["foaie"], t["id"])] = t
    return trades


def save_csv(path, trades):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cols = HEAD + ["%s_%d" % (p, k + 1) for k in range(NVAR_MAX) for p in PARTS]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for t in sorted(trades.values(), key=lambda t: (t["foaie"], t["row"], t["id"])):
            w.writerow([t["foaie"], t["id"]] + [cell_text(t[k]) for k in HEAD[2:]] +
                       [cell_text(v) for var in t["vars"] for v in var])


# ---- un rand din foaia de rezultate (dupa pozitie, ca in rezultate-in-tabel.py) -> tranzactie
def apply_row(t, values, conf, shown):
    get = (lambda i: parse_shown(values[i]) if i < len(values) else "") if shown else \
        (lambda i: values[i] if i < len(values) else None)

    def put(key, i, text=False):
        v = get(i)
        if v is None:
            return
        t[key] = (str(v) if v != "" else "") if text else v
    put("data", 1)
    put("ora", 2)
    put("interval", 3, True)
    put("tip", 4, True)
    put("stare", 6, True)
    put("inchidere_fortata", conf["forced"])
    for k in range(conf["nvar"]):
        base = conf["fixed"] + W * k
        for j, src in enumerate((0, 1, 3, 4)):
            v = get(base + src)
            if v is not None:
                t["vars"][k][j] = v


# ---- eligibilitatea in cont
def period(t, conf):
    if conf["period"] == "3min":
        return 3 / 1440.0
    tf = str(t["interval"]).strip().upper()
    return 4 / 24.0 if tf == "4H" else (1 / 24.0 if tf == "1H" else 1.0)


def direction(t):
    tip = str(t["tip"]).strip().lower()
    return 1 if tip == "buy" else (-1 if tip == "sell" else 0)


def state_ok(st):
    s = str(st).lower()
    return s != "" and s != "manual" and not s.startswith("eroare")


def chains(trades, conf):
    # {id: [valoarea celulei pe fiecare money management]} pentru tranzactiile foii (cu "row" pus)
    out = {}
    valid = []
    for t in trades:
        out[t["id"]] = [""] * conf["nvar"]
        if is_num(t["data"]) and state_ok(t["stare"]) and direction(t) != 0:
            key = t["data"] + (t["ora"] if is_num(t["ora"]) else 0) + period(t, conf)
            if key < BIG:
                valid.append((key, t["row"], t))
    valid.sort(key=lambda x: (x[0], x[1]))
    ft_of = lambda t: t["inchidere_fortata"] if is_num(t["inchidere_fortata"]) else None
    for k in range(conf["nvar"]):
        for dirn in (1, -1):
            pn = pf = 0.0
            for key, _, t in (x for x in valid if direction(x[2]) == dirn):
                rr, cl, fr, be = t["vars"][k][:4]
                opn = is_num(rr) or str(rr).lower() == "deschis"
                opf = is_num(fr) or str(fr).lower() == "deschis"
                if is_num(be) and is_num(cl):
                    uo = min(be, cl)
                elif is_num(be):
                    uo = be
                elif is_num(cl):
                    uo = cl
                else:
                    uo = BIG
                ft = ft_of(t)
                uf = (min(ft, uo) if ft is not None else uo) if opf else BIG
                un = uo if opn else BIG
                in_n = opn and pn < key
                if in_n:
                    pn = un
                in_f = opf and pf < key
                if in_f:
                    pf = uf
                if opn or opf:
                    out[t["id"]][k] = CODES[int(in_n) + 2 * int(in_f)]
    return out


def sheet_updates(sheet, conf, trades, new):
    # celulele schimbate fata de ce s-a scris ultima data, cate o bucata pe rand
    ups = []
    first = conf["fixed"] + W * conf["nvar"] + 1
    for t in sorted(trades, key=lambda t: t["row"]):
        old = [t["vars"][k][4] for k in range(conf["nvar"])]
        val = new[t["id"]]
        diff = [k for k in range(conf["nvar"]) if old[k] != val[k]]
        if diff:
            a, b = diff[0], diff[-1]
            ups.append({"range": "'%s'!%s%d:%s%d" % (sheet, col_letter(first + a), t["row"], col_letter(first + b),
                                                      t["row"]),
                        "values": [val[a:b + 1]]})
        for k in range(conf["nvar"]):
            t["vars"][k][4] = val[k]
    return ups


def parse_args(argv):
    args = {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--confirma":
            args["confirma"] = True
            i += 1
            continue
        if not a.startswith("--") or i + 1 >= len(argv):
            stop(2, "argument necunoscut: " + a)
        args[a[2:]] = argv[i + 1]
        i += 2
    if "fisier" not in args:
        stop(2, "lipseste --fisier \"<numele fisierului Google>\".")
    return args


def main():
    args = parse_args(sys.argv[1:])
    path = csv_path(args)
    pending = path + ".nou"
    if args.get("confirma"):
        if not os.path.isfile(pending):
            stop(2, "nu e nimic de confirmat (lipseste %s)." % pending)
        os.replace(pending, path)
        print("Confirmat: " + path)
        return

    if "refa" in args:
        with open(args["refa"], encoding="utf-8") as f:
            foi = json.load(f)
        trades = {}
        per_sheet = {}
        for sheet, conf in SHEETS.items():
            if sheet not in foi:
                stop(2, "lipseste foaia %s din %s." % (sheet, args["refa"]))
            rows = foi[sheet]
            first = conf["fixed"] + W * conf["nvar"]
            lst = []
            for i, values in enumerate(rows[1:], start=2):
                tid = str(values[0]) if values and values[0] != "" else ""
                if not tid:
                    continue
                t = empty_trade(sheet, tid)
                t["row"] = i
                apply_row(t, values, conf, True)
                if str(t["stare"]).lower() == "manual":
                    continue
                # ce e scris acum in coloanele "eligibila in cont"
                for k in range(conf["nvar"]):
                    t["vars"][k][4] = str(values[first + k]) if first + k < len(values) else ""
                trades[(sheet, tid)] = t
                lst.append(t)
            per_sheet[sheet] = lst
    else:
        for k in ("updates", "stari", "iesire"):
            if k not in args:
                stop(2, "lipseste --" + k + ".")
        if not os.path.isfile(path):
            stop(3, "lipseste %s: se reface o data din Google, cu --refa (vezi antetul)." % path)
        trades = load_csv(path)
        with open(args["updates"], encoding="utf-8") as f:
            updates = json.load(f)["updates"]
        for u in updates:
            m = re.match(r"^'(.+)'!A(\d+):", u["range"])
            sheet = m.group(1)
            values = u["values"][0]
            tid = values[0] if not is_num(values[0]) else serial_text(values[0])
            t = trades.get((sheet, tid)) or empty_trade(sheet, tid)
            apply_row(t, values, SHEETS[sheet], False)
            trades[(sheet, tid)] = t
        with open(args["stari"], encoding="utf-8") as f:
            stari = json.load(f)
        per_sheet = {}
        unknown = []
        seen = set()
        for sheet in SHEETS:
            col_a = stari[sheet]["A"]
            col_g = stari[sheet].get("G", [])
            lst = []
            for i, cell in enumerate(col_a, start=2):
                tid = str(cell[0]) if cell and cell[0] != "" else ""
                if not tid:
                    continue
                st = str(col_g[i - 2][0]) if i - 2 < len(col_g) and col_g[i - 2] else ""
                if st.lower() == "manual":
                    continue
                t = trades.get((sheet, tid))
                if t is None:
                    unknown.append("%s randul %d (%s)" % (sheet, i, tid))
                    continue
                t["row"], t["stare"] = i, st
                seen.add((sheet, tid))
                lst.append(t)
            per_sheet[sheet] = lst
        if unknown:
            stop(4, "in Google sunt randuri pe care %s nu le are: %s. Se reface din Google, cu --refa." % (
                os.path.basename(path), "; ".join(unknown)))
        # randurile sterse din Google ies si din .csv
        trades = {k: v for k, v in trades.items() if k in seen}

    ups = []
    for sheet, conf in SHEETS.items():
        new = chains(per_sheet[sheet], conf)
        ups += sheet_updates(sheet, conf, per_sheet[sheet], new)
    now = serial_of(datetime.datetime.now().replace(microsecond=0))
    ups.append({"range": STAMP_RANGE, "values": [[now]]})
    save_csv(pending, trades)
    text = json.dumps({"updates": ups}, ensure_ascii=False)
    with open(args["iesire"], "w", encoding="utf-8") as f:
        f.write(text)
    print("Eligibila in cont: %d bucati de scris (si ora completarii), %d tranzactii in %s" % (
        len(ups) - 1, len(trades), os.path.basename(path)))
    print("Dupa ce le scrii pe toate: python -I eligibilitate.py --fisier \"%s\" --confirma" % args["fisier"])


if __name__ == "__main__":
    main()
