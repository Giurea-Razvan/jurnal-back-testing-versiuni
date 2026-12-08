# Transforma rezultatele scriptului JurnalCalcul (rezultate.txt) in randuri pentru foile de
# rezultate din Google Sheets (cate un {"range", "values"} pe rand, de trimis cu update_values).
#
# Folosire:
#   python -I rezultate-in-tabel.py <rezultate.txt> <context.json> [<iesire.json>]
#
# context.json: pentru fiecare id din cerere, unde merge si ce se copiaza din foaia "Semnalele notate de tine
# (din pagina de notare sau de mana)":
#   {"<id>": {"sheet": "Rezultate KC si Red Line" | "Rezultate 3PS" | "Rezultate Bull Bear", "row": 2,
#             "data": 46350, "ora": 0.75625 sau "", "strategie": "Red Line", "interval": "1H" sau "",
#             "tip": "Buy", "luata": "Nu", "doar_fib": false, "fib_tf": "1H", "fara_fib": false}}
# (fib_tf = "Time frame-ul pe care e tras Fib-ul pentru management" din foaia de semnale, copiat in foaia de
#  rezultate; fara_fib = acolo scrie "Nu exista Fib pentru management": variantele Fib primesc "fara Fib pentru management")
#
# Fiecare varianta are cinci coloane (W): "R-uri obtinute", "data inchiderii", "nopti cu tranzactia
# deschisa (swap)", "R-uri cu inchidere fortata la 15:55 ora New York" si "data si ora la care SL-ul a
# ajuns la intrare sau mai bine (tranzactie securizata)". O varianta inchisa: R si data inchiderii ca
# numere, noptile = zilele din calendar de la intrare la inchidere (ora Romaniei). Una neinchisa are
# starea (ex. "deschis") in coloana "R-uri obtinute", iar data inchiderii si noptile raman goale: un
# text scris intr-o celula cu format de data ii sterge formatul. R-ul cu inchidere fortata e numar sau
# o stare ("deschis", "nedeschis: ...", "anulat la 15:55 ora New York (pending neumplut)"); ora
# securizarii e numar sau gol. Coloanele "eligibila in cont" (de la capatul foii) le scrie eligibilitate.py,
# dupa ce s-au scris aceste randuri: scriptul nu le atinge.
#
# Coloana G (Starea tranzactiei), in toate foile: deschis / nedeschis / complet / eroare: ...; la
# "Rezultate KC si Red Line" si "asteapta preturile Fib (0 si 1)" (variantele Fib asteapta preturile)
# si "eroare la preturile Fib: ..." (preturile Fib nu se potrivesc tranzactiei).
# Dupa fiecare SL (bara; la KC si Red Line si pivot standard, pivot schimbat) vin 4 coloane din
# randurile M: cel mai mare profit inainte de SL si cat a mai ramas pana la SL inainte de +1R/+2R/+3R.
# La KC si Red Line, la capatul coloanelor fixe: time frame-ul Fib-ului si preturile Fib folosite la
# calcul (din ele B11 vede preturile sau time frame-ul Fib schimbate) si la cati R de intrare a fost 0.382 pe fiecare set.
# doar_fib = true: se scriu doar starea, coloanele Fib fixe si variantele Fib (restul primeste null).
# O eroare de calcul se scrie ca "eroare: <motiv>" in stare (se reia la completare).
import json
import math
import re
import sys

BASE = ["TP1", "TP2BE", "TP2", "TP3BE", "TP3", "TR1", "TR2"]
DAILY = ["DLAD", "D1R"]
FIB = ["FA786", "FA1272", "FATR", "FB786", "FB1272", "FBTR"]
SETS = ["", "P_", "Q_"]
# Ordinea variantelor (cate trei coloane) in fiecare foaie
CALC_A = [p + c for p in SETS for c in BASE + DAILY]
FIB_A = [p + c for p in SETS for c in FIB]
VARIANTS_A = CALC_A + FIB_A
VARIANTS_BC = BASE
FIXED_A = 52   # A .. AZ
FIXED_BC = 21  # A .. U
W = 5          # coloanele unei variante
# Ordinea coloanelor fixe in foaie (aleasa de utilizator, numele in asezare.py, FIXED_A / FIXED_BC):
# pe fiecare pozitie din foaie, a cata valoare din ordinea in care le strange main() mai jos
# (aceeasi ordine ca randul T din rezultate.txt). Proba: asezare.py are aceleasi nume pe aceleasi pozitii.
ORDER_A = [0, 1, 2, 3, 4, 5, 6,
           7, 8, 10, 11, 9, 14, 13, 12, 15, 16, 17, 18,       # bara de semnal
           22, 21, 23, 19, 20, 24, 25, 26, 27,                # pivot standard
           32, 28, 31, 33, 29, 30, 34, 35, 36, 37,            # pivot schimbat
           38, 39, 41, 42, 40, 43,                            # barul Daily
           44, 45, 46, 47, 48, 49,                            # Fib
           50, 51]                                            # inchiderea fortata
ORDER_BC = list(range(13)) + [14, 13] + list(range(15, 21))
assert sorted(ORDER_A) == list(range(FIXED_A)) and sorted(ORDER_BC) == list(range(FIXED_BC))


def reorder(values, order):
    # coloanele fixe in ordinea din foaie; variantele raman la locul lor
    n = len(order)
    return [values[i] for i in order] + values[n:]
WAIT_FIB = "asteapta preturile Fib (0 si 1)"
NO_FIB_CELL = "fara Fib pentru management"
FIB_ERR = "eroare la preturile Fib"
ID_DATETIME = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4}) (\d{2}):(\d{2}):(\d{2})$")


def col_letter(index0):
    n = index0 + 1
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def serial_from_text(text):
    # "25.11.2026 14:31:05" (cum arata "Notat la") -> numarul din Google Sheets
    m = ID_DATETIME.match(text)
    if not m:
        return None
    import datetime
    d, mo, y, h, mi, s = (int(x) for x in m.groups())
    delta = datetime.datetime(y, mo, d, h, mi, s) - datetime.datetime(1899, 12, 30)
    return round(delta.days + delta.seconds / 86400.0, 8)


def number(text):
    try:
        return float(text)
    except ValueError:
        return text


def field(p, i):
    return p[i] if len(p) > i else ""


def num_or_empty(p, i):
    x = field(p, i)
    return number(x) if x != "" else ""


def variant_cells(v):
    # [R-uri obtinute, data inchiderii, nopti, R cu inchidere fortata, ora securizarii] pentru o varianta
    # (v = randul V din rezultate.txt sau None)
    if v is None:
        return [""] * W
    tail = [num_or_empty(v, 11), num_or_empty(v, 10)]
    if v[5] == "inchis":
        closed = float(v[4])
        filled = field(v, 9)
        days = math.floor(closed) - math.floor(float(filled)) if filled else ""
        return [float(v[3]), closed, days] + tail
    return [v[5], "", ""] + tail


def yes_no(text):
    # "da" / "nu" din JurnalCalcul -> "Da" / "Nu", ca butoanele paginii de notare
    return {"da": "Da", "nu": "Nu"}.get(text, text)


def track_cells(m):
    # [cel mai mare profit inainte de SL, ramas la +1R, +2R, +3R] (m = randul M sau None)
    if m is None:
        return ["", "", "", ""]
    return [num_or_empty(m, i) for i in range(3, 7)]


def trade_state(own, codes, fib_missing=False):
    # deschis: o varianta asteapta sau e deschisa; nedeschis: nicio varianta nu a intrat
    states = [own[c] for c in codes if c in own]
    if any(v[5] in ("deschis", "asteapta") for v in states):
        return "deschis"
    if not any(field(v, 9) for v in states):
        return "nedeschis"
    errors = [v[5] for v in states if v[5].startswith(FIB_ERR)]
    if errors:
        return errors[0]
    if fib_missing:
        return WAIT_FIB
    return "complet"


def fib_cells(own, fib_missing, no_fib=False):
    # celulele variantelor Fib; fara preturi: "asteapta preturile Fib (0 si 1)", la "Nu exista Fib pentru
    # management": "fara Fib pentru management" (sau starea "nedeschis: ..." a setului, daca tranzactia nu a intrat), doar pe seturile calculate
    out = []
    for code in FIB_A:
        prefix = code[:2] if code[1] == "_" else ""
        if not fib_missing and not no_fib:
            out += variant_cells(own.get(code))
            continue
        base = own.get(prefix + "TP1")
        if base is None:
            out += [""] * W
        elif base[5].startswith("nedeschis"):
            out += [base[5], "", "", base[5], ""]
        else:
            text = NO_FIB_CELL if no_fib else WAIT_FIB
            out += [text, "", "", text, ""]
    return out


def main():
    result_file, context_file = sys.argv[1], sys.argv[2]
    out_file = sys.argv[3] if len(sys.argv) > 3 else None
    with open(context_file, encoding="utf-8") as f:
        context = json.load(f)

    trades, variants, tracks, warnings = {}, {}, {}, []
    with open(result_file, encoding="latin-1") as f:
        for raw in f:
            p = raw.rstrip("\r\n").split("\t")
            if p[0] == "T":
                trades[p[1]] = p
            elif p[0] == "V":
                variants.setdefault(p[1], {})[p[2]] = p
            elif p[0] == "M":
                tracks.setdefault(p[1], {})[p[2]] = p
            elif p[0] == "W":
                warnings.append(p[1])

    updates = []
    for trade_id, info in context.items():
        sheet, row = info["sheet"], int(info["row"])
        is_a = sheet == "Rezultate KC si Red Line"
        only_fib = is_a and bool(info.get("doar_fib"))
        t = trades.get(trade_id)
        own = variants.get(trade_id, {})
        mt = tracks.get(trade_id, {})
        id_value = serial_from_text(trade_id)
        if id_value is None:
            id_value = trade_id
        head = [id_value, info["data"], info["ora"], info["strategie"] if is_a else info["interval"],
                info["tip"], info["luata"]]
        ok = t is not None and t[2] == "ok"
        no_fib = is_a and bool(info.get("fara_fib"))
        fib_missing = is_a and ok and field(t, 30) == "" and not no_fib

        if is_a:
            if ok:
                state = trade_state(own, VARIANTS_A, fib_missing)
            else:
                state = "eroare: " + (t[3] if t else "lipseste din rezultate")
            if only_fib and not ok:
                # o eroare la recalcularea Fib-ului nu strica randul gata: se spune doar in mesaj
                warnings.append("%s: Fib-ul nu s-a putut calcula (%s); randul a ramas neatins" % (trade_id, state))
                continue
            # T: 4 high 5 low 6 spread 7 intrare 8 SL 9 1R 10 intrat 11 pending bara
            #    12 SL pivot 13 1R pivot 14 bara pivot 15 gasit 16 pending pivot
            #    17 bare schimbat 18 SL 19 1R 20 bara 21 gasit 22 pending
            #    23 high D 24 low D 25 spread D 26 intrare D 27 SL D 28 1R D 29 preturi
            #    30 Fib 0 31 Fib 1 32..34 0.382 in R (bara, pivot standard, pivot schimbat)
            #    35 ora inchiderii fortate 36 pretul de atunci
            fib_fixed = [info.get("fib_tf", "")]
            fib_fixed += [num_or_empty(t, i) for i in range(30, 35)] if ok else [""] * 5
            forced = [num_or_empty(t, 35), num_or_empty(t, 36)] if ok else ["", ""]
            if only_fib:
                values = [None] * 6 + [state] + [None] * 37 + fib_fixed + [None] * 2 + [None] * (W * len(CALC_A))
                values += fib_cells(own, fib_missing, no_fib)
            else:
                values = head + [state]
                if ok:
                    values += [num_or_empty(t, i) for i in range(4, 10)]
                    values += [num_or_empty(t, 10), field(t, 11)] + track_cells(mt.get("MAX"))
                    values += [num_or_empty(t, 12), num_or_empty(t, 13), num_or_empty(t, 14), yes_no(field(t, 15)),
                               field(t, 16)]
                    values += track_cells(mt.get("P_MAX"))
                    values += [num_or_empty(t, i) for i in range(17, 21)] + [yes_no(field(t, 21)), field(t, 22)]
                    values += track_cells(mt.get("Q_MAX"))
                    values += [num_or_empty(t, i) for i in range(23, 29)]
                else:
                    values += [""] * 37
                values += fib_fixed + forced
                for code in CALC_A:
                    values += variant_cells(own.get(code))
                values += fib_cells(own, fib_missing, no_fib) if ok else [""] * (W * len(FIB_A))
            assert len(values) == FIXED_A + W * len(VARIANTS_A)
            values = reorder(values, ORDER_A)
        else:
            state = trade_state(own, VARIANTS_BC) if ok else "eroare: " + (t[3] if t else "lipseste din rezultate")
            if ok:
                values = head + [state] + [num_or_empty(t, i) for i in range(4, 10)]
                values += [num_or_empty(t, 10), field(t, 11)] + track_cells(mt.get("MAX"))
                values += [num_or_empty(t, 35), num_or_empty(t, 36)]
            else:
                values = head + [state] + [""] * (FIXED_BC - 7)
            for code in VARIANTS_BC:
                values += variant_cells(own.get(code))
            assert len(values) == FIXED_BC + W * len(VARIANTS_BC)
            values = reorder(values, ORDER_BC)
        last = col_letter(len(values) - 1)
        updates.append({"range": "'" + sheet + "'!A" + str(row) + ":" + last + str(row), "values": [values]})

    text = json.dumps({"updates": updates, "warnings": warnings}, ensure_ascii=False)
    if out_file:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
