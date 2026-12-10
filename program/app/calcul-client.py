# Programul de calcul al clientului: merge pe calculatorul clientului, intreaba pagina fisierului lui (cu cheia)
# o data pe minut daca s-a apasat "Calculeaza rezultatele" si, cand da, face pasii pe care ii face Claude la
# "completeaza rezultatele" in jurnalul lui (skill-ul jurnal-backtest, "Completeaza rezultatele"), fara Claude:
#   1. citeste "Setari si informatii utile" B2:B16 (in B11 randurile de calculat) si randurile acelea din foaia de semnale
#   2. intrare.json -> pregateste-cerere.py -> cerere.txt si context.json
#   3. calcul-mt5.ps1: MetaTrader-ul clientului (o copie a lui) calculeaza din tick-uri
#   4. rezultate-in-tabel.py -> randurile foilor de rezultate, scrise prin pagina; "De sters dupa scriere" sterse
#   5. eligibilitate.py -> coloanele "eligibila in cont" si ora completarii (B16), apoi --confirma
#   6. ii spune paginii ce s-a calculat (textul de sub butonul "Calculeaza rezultatele")
#
# Folosire:
#   python -I calcul-client.py            merge mereu (intreaba la 60 de secunde)
#   python -I calcul-client.py --o-data   face un singur calcul, chiar fara cerere, si se opreste (pentru probe)
#
# Setarile clientului (nu stau in proiect: cheia e secreta): %APPDATA%\JurnalBackTesting\setari.json
#   {"url": "https://script.google.com/macros/s/.../exec", "cheie": "...",
#    "terminal": "<folderul cu terminal64.exe>", "date_terminal": "<folderul cu config\accounts.dat; gol = terminal>",
#    "folder": "<unde stau copia MetaTrader pentru calcul, fisierele de lucru si jurnalul programului;
#               gol = %LOCALAPPDATA%\JurnalBackTesting>",
#    "jurnale": [{"instrument": "US30", "url": "...", "cheie": "..."}, ...]}
#   "jurnale" (din 10.12.2026): cate un jurnal pe instrument, toate intrebate pe rand; fara lista, jurnalul din url/cheie.
# Codul de abonament (din 10.12.2026): sta in jurnal (il da "status"); inainte de fiecare calcul se intreaba tabelul de
# coduri al lui (CODES_URL). Fara un cod bun nu se calculeaza. Daca tabelul nu raspunde (internet, Google), ultimul
# raspuns bun mai tine GRACE_DAYS zile.
import contextlib
import datetime
import io
import json
import os
import re
import runpy
import subprocess
import sys
import time
import traceback
import urllib.request

VERSION = "0.3.10"
# Piesele programului stau langa el (la client: folderul app; pornit cu python\pythonw.exe, fara fereastra).
# Fara .exe propriu: pe 08.12.2026 .exe-ul facut cu PyInstaller a fost luat drept virus de 7 antivirusuri din 69
# (si de Windows Defender, "Wacatac.B!ml", o ghicire); Python-ul oficial e semnat si cunoscut.
HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(os.environ.get("APPDATA", HERE), "JurnalBackTesting", "setari.json")
HOME = WORK = COPY = DATA = LOG = ""


def set_home(folder):
    """Folderul programului: copia MetaTrader (cateva sute de MB, cu tick-urile), fisierele de lucru, jurnalul."""
    global HOME, WORK, COPY, DATA, LOG
    HOME = folder or os.path.join(os.environ.get("LOCALAPPDATA", HERE), "JurnalBackTesting")
    WORK = os.path.join(HOME, "lucru")
    COPY = os.path.join(HOME, "MetaTrader - copia pentru calcul")
    DATA = os.path.join(HOME, "Datele pentru eligibilitatea in cont")
    LOG = os.path.join(HOME, "jurnal-program.txt")


set_home("")
POLL_SECONDS = 60
# pagina web a tabelului "Coduri de abonament - Jurnal Back Testing" (Drive-ul lui; coduri\Coduri.js)
CODES_URL = "https://script.google.com/macros/s/AKfycbyIZfTMS6NLT78Ep1Ec2NxJ_rZV6yN9_t06Zm92durrMFa0qhwhIh0wtqw4CWgqbOo/exec"
GRACE_DAYS = 3

SIG = "Semnalele notate de tine (din pagina de notare sau de mana)"
SET = "Setari si informatii utile"
RESULT_SHEETS = ["Rezultate KC si Red Line", "Rezultate 3PS", "Rezultate Bull Bear"]
LAST_COL = {"Rezultate KC si Red Line": "LJ", "Rezultate 3PS": "BK", "Rezultate Bull Bear": "BK"}  # ultima coloana a foii
# campurile din intrare.json (pregateste-cerere.py) -> numele coloanelor din foaia de semnale
FIELDS = {
    "id": "Id-ul tranzactiei",
    "strategie": "Strategie",
    "interval": "Time frame semnal 3PS",
    "tip": "Tip intrare",
    "data": "Data barului de semnal",
    "ora": "Ora barului de semnal",
    "data_daily": "Data barului Daily dupa care se calculeaza managementurile Daily",
    "luata": "Tranzactia a fost luata in cont real / Prop?",
    "pivot_schimbat": "Baruri folosite ca pivot (gol = standard, 5 baruri)",
    "fib0": "Pretul de la nivelul 0 al Fib-ului pentru management",
    "fib1": "Pretul de la nivelul 1 al Fib-ului pentru management",
    "fib_tf": "Time frame-ul pe care e tras Fib-ul pentru management",
}
FULL = {"nou", "deschis", "eroare", "modificat, de recalculat"}
ONLY_FIB = {"preturile Fib scrise, de calculat", "preturile sau time frame-ul Fib schimbate, de recalculat"}


def log(text):
    os.makedirs(HOME, exist_ok=True)
    line = datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S") + "  " + text
    # .exe-ul merge fara fereastra (nu are unde scrie); cu Python, in linia de comanda, se vede si pe ecran
    if sys.stdout is not None:
        print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_settings():
    if not os.path.isfile(SETTINGS_FILE):
        raise SystemExit("Lipsesc setarile: " + SETTINGS_FILE)
    with open(SETTINGS_FILE, encoding="utf-8") as f:
        s = json.load(f)
    if not s.get("jurnale") and s.get("url") and s.get("cheie"):
        s["jurnale"] = [{"instrument": "US30", "url": s["url"], "cheie": s["cheie"]}]
    if not s.get("jurnale"):
        raise SystemExit("Lipseste jurnalul (\"jurnale\" sau \"url\" si \"cheie\") din " + SETTINGS_FILE)
    for j in s["jurnale"]:
        if not j.get("url") or not j.get("cheie"):
            raise SystemExit("Un jurnal din %s nu are \"url\" si \"cheie\"" % SETTINGS_FILE)
    if not s.get("terminal"):
        raise SystemExit("Lipseste \"terminal\" din %s" % SETTINGS_FILE)
    return s


def check_code(code):
    """(bun, textul pentru pagina, cate instrumente) dupa tabelul de coduri; fara raspuns, ultimul raspuns bun
    pentru acelasi cod, daca nu e mai vechi de GRACE_DAYS zile."""
    code = (code or "").strip().upper()
    if not code:
        return False, "Calculul nu s-a făcut: lipsește codul de abonament. Scrie-l în pagină, fereastra „Setări”.", 0
    memo = os.path.join(HOME, "abonament.json")
    try:
        raw = http_get(CODES_URL + "?cod=" + urllib.request.quote(code), 60).decode("utf-8")
        r = json.loads(raw)
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or "raspuns gresit")
    except Exception as e:
        log("Tabelul de coduri nu raspunde: " + str(e)[:200])
        try:
            with open(memo, encoding="utf-8") as f:
                m = json.load(f)
            if m.get("cod") == code and time.time() - m.get("verificat", 0) < GRACE_DAYS * 86400:
                return True, "", int(m.get("instrumente", 1))
        except (OSError, ValueError):
            pass
        return False, "Calculul nu s-a făcut: nu pot verifica codul de abonament (internetul?). Încearcă din nou mai târziu.", 0
    if not r.get("valid"):
        try:
            os.remove(memo)
        except OSError:
            pass
        why = {"Codul nu exista.": "codul de abonament nu există", "Codul e oprit.": "codul de abonament e oprit"}.get(r.get("why"))
        if not why and r.get("until"):
            why = "codul de abonament a expirat la " + r["until"]
        return False, "Calculul nu s-a făcut: " + (why or "codul de abonament nu e bun") + ". Scrie un cod bun în pagină, fereastra „Setări”.", 0
    os.makedirs(HOME, exist_ok=True)
    with open(memo, "w", encoding="utf-8") as f:
        json.dump({"cod": code, "verificat": time.time(), "valabil": r.get("until", ""),
                   "instrumente": r.get("instruments", 1)}, f)
    return True, "", int(r.get("instruments") or 1)


class Page:
    """Usa paginii clientului (doPost din Code.js): fiecare cerere poarta cheia."""

    def __init__(self, url, key):
        self.url, self.key = url, key

    def call(self, action, **kw):
        body = dict(kw, k=self.key, action=action)
        req = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        # Google raspunde cu o redirectionare; urllib o urmeaza cu GET, cum cere Apps Script
        with urllib.request.urlopen(req, timeout=300) as r:
            text = r.read().decode("utf-8")
        try:
            out = json.loads(text)
        except ValueError:
            raise RuntimeError("pagina nu a raspuns cu date (poate nu e publicata sau link-ul e gresit): " + text[:200])
        if not out.get("ok"):
            raise RuntimeError("pagina a refuzat cererea %s: %s" % (action, out.get("error")))
        return out

    def read(self, ranges, shown=True):
        return self.call("read", ranges=ranges, shown=shown)["values"]

    def write(self, data):
        # cate 20 de bucati odata, ca o cerere sa nu fie prea mare
        for i in range(0, len(data), 20):
            self.call("write", data=data[i:i + 20])


def quote(sheet):
    return "'" + sheet.replace("'", "''") + "'"


def run_py(script, args):
    """Porneste o piesa (ex. pregateste-cerere.py) in acelasi program, ca si cum ar fi pornita din linia de comanda:
    in .exe nu exista alt Python cu care sa fie pornita separat. Intoarce (codul de iesire, ce a scris)."""
    out = io.StringIO()
    old_argv = sys.argv
    sys.argv = [script] + list(args)
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            runpy.run_path(os.path.join(HERE, script), run_name="__main__")
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if not isinstance(e.code, (int, type(None))):
            out.write(str(e.code))
    except Exception:
        code = 1
        out.write(traceback.format_exc())
    finally:
        sys.argv = old_argv
    return code, out.getvalue()


def parse_b11(text):
    """'Randul 3: deschis, rezultatele pe randul 2 din Rezultate KC si Red Line; Randul 7: nou, fara rezultate inca'
    -> [(3, 'deschis', 'Rezultate KC si Red Line', 2), (7, 'nou', None, None)]"""
    out = []
    for part in [p.strip() for p in (text or "").split("; ") if p.strip()]:
        m = re.match(r"^Randul (\d+): (.+)$", part)
        if not m:
            raise RuntimeError("nu inteleg B11: " + part)
        row, rest = int(m.group(1)), m.group(2)
        m2 = re.match(r"^(.+), rezultatele pe randul (\d+) din (.+)$", rest)
        if m2:
            out.append((row, m2.group(1), m2.group(3), int(m2.group(2))))
        elif rest.startswith("nou"):
            out.append((row, "nou", None, None))
        else:
            out.append((row, rest, None, None))
    return out


def serial_now():
    d = datetime.datetime.now().replace(microsecond=0) - datetime.datetime(1899, 12, 30)
    return round(d.days + d.seconds / 86400.0, 8)


def calculate(page, s):
    """Un calcul intreg; intoarce textul pentru pagina."""
    os.makedirs(WORK, exist_ok=True)
    out_dir = os.path.join(WORK, "jurnal")
    os.makedirs(out_dir, exist_ok=True)
    status = page.call("status")
    file_name = status.get("file") or "jurnal"

    settings, head = page.read([quote(SET) + "!B2:B16", quote(SIG) + "!A1:BZ1"])
    b = [r[0] if r else "" for r in settings] + [""] * 15
    todo = parse_b11(b[9])
    if not todo:
        return "Nimic de calculat: toate tranzactiile au rezultatele la zi."
    head = head[0]
    col = {name: i for i, name in enumerate(head)}
    missing = [n for n in FIELDS.values() if n not in col]
    if missing:
        raise RuntimeError("lipsesc coloanele din foaia de semnale: " + ", ".join(missing))

    waiting = [t for t in todo if t[1] not in FULL and t[1] not in ONLY_FIB]
    todo = [t for t in todo if t[1] in FULL or t[1] in ONLY_FIB]
    last_col = "BZ"
    rows = page.read([quote(SIG) + "!A%d:%s%d" % (t[0], last_col, t[0]) for t in todo]) if todo else []
    rows = [(r[0] if r else []) + [""] * len(head) for r in rows]

    # un rand scris de mana, fara id: primeste data si ora de acum, apoi se citeste din nou
    no_id = [t[0] for t, r in zip(todo, rows) if not str(r[col[FIELDS["id"]]]).strip()]
    if no_id:
        page.write([{"range": quote(SIG) + "!A%d" % n, "values": [[serial_now() + i / 86400.0]]}
                    for i, n in enumerate(no_id)])
        rows = page.read([quote(SIG) + "!A%d:%s%d" % (t[0], last_col, t[0]) for t in todo])
        rows = [(r[0] if r else []) + [""] * len(head) for r in rows]

    def num(x, default):
        try:
            return float(str(x).replace(",", "."))
        except ValueError:
            return default

    existing = {sh: {} for sh in RESULT_SHEETS}
    randuri = []
    for t, r in zip(todo, rows):
        item = {k: str(r[col[name]]).strip() for k, name in FIELDS.items()}
        item["doar_fib"] = t[1] in ONLY_FIB
        randuri.append(item)
        if t[2] in existing:
            existing[t[2]][item["id"]] = t[3]
    intrare = {
        "setari": {"simbol": b[0], "buffer_intra": num(b[1], 3), "buffer_daily": num(b[2], 10),
                   "pivot": int(num(b[3], 5)), "anulare": int(num(b[4], 3))},
        "randuri": randuri,
        "existente": existing,
        "prim_rand_liber": {RESULT_SHEETS[0]: int(num(b[10], 2)), RESULT_SHEETS[1]: int(num(b[11], 2)),
                            RESULT_SHEETS[2]: int(num(b[12], 2))},
    }
    intrare_path = os.path.join(WORK, "intrare.json")
    with open(intrare_path, "w", encoding="utf-8") as f:
        json.dump(intrare, f, ensure_ascii=False, indent=1)

    code, text = run_py("pregateste-cerere.py", [intrare_path, out_dir])
    log("pregateste-cerere: " + text.strip().replace("\n", " | "))
    if code != 0:
        raise RuntimeError("cererea nu s-a putut pregati: " + text.strip())
    skipped = [l[len("Sarit: "):] for l in text.splitlines() if l.startswith("Sarit: ")]
    to_delete = []
    for l in text.splitlines():
        m = re.match(r"^De sters dupa scriere: (.+) randul (\d+) ", l)
        if m:
            to_delete.append((m.group(1), int(m.group(2))))
    with open(os.path.join(out_dir, "context.json"), encoding="utf-8") as f:
        context = json.load(f)
    notes = []
    if skipped:
        notes.append("Sarite: " + "; ".join(skipped) + ".")
    if waiting:
        notes.append("Asteapta preturile Fib: randurile " + ", ".join(str(t[0]) for t in waiting) + ".")
    if not context:
        return "Nimic calculat. " + " ".join(notes)

    rez = os.path.join(out_dir, "rezultate.txt")
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "calcul-mt5.ps1"),
           "-InputFile", os.path.join(out_dir, "cerere.txt"), "-OutputFile", rez,
           "-TerminalFolder", s["terminal"], "-CopyFolder", COPY]
    if s.get("date_terminal"):
        cmd += ["-DataFolder", s["date_terminal"]]
    # CREATE_NO_WINDOW: PowerShell nu-si deschide fereastra (programul merge fara fereastra)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log("calcul-mt5: " + (p.stdout or "").strip().replace("\n", " | "))
    if p.returncode != 0:
        raise RuntimeError("MetaTrader nu a putut calcula: " + (p.stdout or p.stderr or "").strip())
    calc_lines = [l for l in (p.stdout or "").splitlines() if l.startswith(("Eroare la", "Avertisment"))]

    upd_path = os.path.join(out_dir, "updates.json")
    code, text = run_py("rezultate-in-tabel.py", [rez, os.path.join(out_dir, "context.json"), upd_path])
    if code != 0:
        raise RuntimeError("rezultatele nu s-au putut aseza: " + text.strip()[-500:])
    with open(upd_path, encoding="utf-8") as f:
        updates = json.load(f)["updates"]
    page.write(updates)
    if to_delete:
        by_sheet = {}
        for sh, n in to_delete:
            by_sheet.setdefault(sh, []).append(n)
        for sh, ns in by_sheet.items():
            page.call("deleteRows", sheet=sh, rows=ns)

    # eligibilitatea in cont (dupa ce s-au scris si s-au sters randurile)
    elig_out = os.path.join(out_dir, "eligibilitate.json")
    stari = {}
    vals = page.read([quote(sh) + "!" + c + "2:" + c for sh in RESULT_SHEETS for c in ("A", "G")])
    for i, sh in enumerate(RESULT_SHEETS):
        stari[sh] = {"A": vals[2 * i], "G": vals[2 * i + 1]}
    stari_path = os.path.join(out_dir, "stari.json")
    with open(stari_path, "w", encoding="utf-8") as f:
        json.dump(stari, f, ensure_ascii=False)
    base = ["--fisier", file_name, "--folder", DATA]
    os.makedirs(DATA, exist_ok=True)
    code, text = run_py("eligibilitate.py", base + ["--updates", upd_path, "--stari", stari_path, "--iesire", elig_out])
    if code in (3, 4):
        log("eligibilitate: " + text.strip() + " -> refac din fisier")
        whole = page.read([quote(sh) + "!A1:" + LAST_COL[sh] for sh in RESULT_SHEETS])
        foi_path = os.path.join(out_dir, "foi.json")
        with open(foi_path, "w", encoding="utf-8") as f:
            json.dump({sh: whole[i] for i, sh in enumerate(RESULT_SHEETS)}, f, ensure_ascii=False)
        code, text = run_py("eligibilitate.py", base + ["--refa", foi_path, "--iesire", elig_out])
    if code != 0:
        raise RuntimeError("eligibilitatea in cont nu s-a putut calcula: " + text.strip()[-500:])
    with open(elig_out, encoding="utf-8") as f:
        page.write(json.load(f)["updates"])
    code, text = run_py("eligibilitate.py", base + ["--confirma"])
    if code != 0:
        raise RuntimeError("eligibilitatea nu s-a putut confirma: " + text.strip())

    n = len(context)
    msg = "1 tranzacție calculată." if n == 1 else "%d tranzacții calculate." % n
    errors = [l for l in calc_lines if l.startswith("Eroare la")]
    if errors:
        msg += " Cu eroare: " + "; ".join(e[len("Eroare la "):] for e in errors) + "."
    return (msg + " " + " ".join(notes)).strip()


# ---- actualizarile: locul public al versiunilor (GitHub-ul lui, public, doar versiunile)
# versiune.json: {"versiune": "0.2.0", "exe": "program/Jurnal back testing - calcul.exe", "sha256": "...", "nota": "..."}
UPDATES = "https://raw.githubusercontent.com/Giurea-Razvan/jurnal-back-testing-versiuni/main/"


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def http_get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "JurnalBackTesting/" + VERSION, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# Programul sta la client asa: <folderul programului>\python\pythonw.exe (Python-ul oficial, semnat de fundatia Python)
# si <folderul programului>\app\ (acest fisier si piesele lui, plus stampile-publice.json). O actualizare inlocuieste
# tot folderul app cu cel nou, doar daca versiune.json e semnat cu o stampila a lui si fiecare fisier are amprenta din el.
PREFIX_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def rsa_verify(msg, sig_b64, keys):
    """Stampila: RSA PKCS#1 v1.5 cu SHA-256; adevarat daca semnatura e facuta cu una din chei."""
    import base64
    import hashlib
    import hmac
    try:
        sig = base64.b64decode(sig_b64.strip())
    except Exception:
        return False
    digest = hashlib.sha256(msg).digest()
    for k in keys:
        n, e = int(k["n"], 16), int(k["e"])
        size = (n.bit_length() + 7) // 8
        s = int.from_bytes(sig, "big")
        if len(sig) > size or s >= n:
            continue
        m = pow(s, e, n).to_bytes(size, "big")
        expected = b"\x00\x01" + b"\xff" * (size - 3 - len(PREFIX_SHA256) - 32) + b"\x00" + PREFIX_SHA256 + digest
        if hmac.compare_digest(m, expected):
            return True
    return False


def remove_old_app():
    """Dupa o actualizare, folderul app vechi (app.vechi) se sterge la urmatoarea verificare."""
    old = HERE + ".vechi"
    if os.path.isdir(old):
        import shutil
        shutil.rmtree(old, ignore_errors=True)


def try_update():
    """Daca in locul public e o versiune mai noua, semnata cu o stampila a lui: descarca fisierele programului, verifica
    amprenta fiecaruia, pune folderul nou in locul celui de acum si porneste programul din nou; cel de acum se opreste.
    Doar cand programul sta intr-un folder "app" (la client); cu Python pornit de mana, in proiect, nu face nimic."""
    if os.path.basename(HERE).lower() != "app":
        return
    try:
        import hashlib
        import shutil
        with open(os.path.join(HERE, "stampile-publice.json"), encoding="utf-8") as f:
            keys = json.load(f)["chei"]
        raw = http_get(UPDATES + "versiune.json", 60)
        sig = http_get(UPDATES + "versiune.sig", 60).decode("ascii", "replace")
        if not rsa_verify(raw, sig, keys):
            log("Actualizarea nu s-a facut: versiune.json din locul public nu are stampila buna.")
            return
        info = json.loads(raw.decode("utf-8"))
        if version_tuple(info["versiune"]) <= version_tuple(VERSION):
            return
        log("Versiune noua: %s (acum %s). O descarc." % (info["versiune"], VERSION))
        new = HERE + ".nou"
        shutil.rmtree(new, ignore_errors=True)
        os.makedirs(new)
        # versiune.json: {"versiune": "0.3.0", "fisiere": {"program/app/calcul-client.py": "<sha256>", ...,
        #                 "pagina/index.html": "...", "cod/server.js": "..."}}; aici doar cele din program/app/
        files = {k[len("program/app/"):]: v for k, v in info["fisiere"].items() if k.startswith("program/app/")}
        if "calcul-client.py" not in files:
            log("Actualizarea nu s-a facut: versiunea noua nu are calcul-client.py.")
            return
        for name, sha in files.items():
            if "/" in name or "\\" in name or name.startswith("."):
                log("Actualizarea nu s-a facut: nume de fisier nepermis in versiune.json: " + name)
                return
            data = http_get(UPDATES + "program/app/" + urllib.request.quote(name), 600)
            if hashlib.sha256(data).hexdigest().lower() != str(sha).lower():
                log("Actualizarea nu s-a facut: amprenta lui %s nu se potriveste." % name)
                return
            with open(os.path.join(new, name), "wb") as f:
                f.write(data)
        old = HERE + ".vechi"
        shutil.rmtree(old, ignore_errors=True)
        os.replace(HERE, old)
        os.replace(new, HERE)
        log("Actualizat la %s. Pornesc versiunea noua." % info["versiune"])
        subprocess.Popen([sys.executable, os.path.join(HERE, "calcul-client.py")] + sys.argv[1:], close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                         | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        os._exit(0)
    except Exception as e:
        log("Nu am putut verifica actualizarile: " + str(e))


def main():
    # fereastra Windows nu stie toate literele (ex. "ț" din textul pentru pagina): fara asta, afisarea opreste programul
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    s = load_settings()
    set_home(s.get("folder", ""))
    # folderul de lucru al procesului nu trebuie sa fie folderul app: Windows nu-l lasa redenumit la actualizare
    os.makedirs(HOME, exist_ok=True)
    os.chdir(HOME)
    pages = [Page(j["url"], j["cheie"]) for j in s["jurnale"]]
    once = "--o-data" in sys.argv
    log("Programul de calcul %s a pornit" % VERSION + (" (un singur calcul)" if once else ""))
    remove_old_app()
    every = max(1, int(s.get("verifica_actualizari_minute", 24 * 60))) * 60
    next_check = 0
    while True:
        if not once and time.time() >= next_check:
            next_check = time.time() + every
            remove_old_app()
            try_update()
        for n, page in enumerate(pages):
            try:
                st = page.call("status")
                requested = st.get("requested") or 0
                if requested or once:
                    log("Cerere de calcul (%s)" % st.get("file"))
                    ok, text, allowed = check_code(st.get("code", ""))
                    if ok and n >= allowed:
                        ok, text = False, ("Calculul nu s-a făcut: codul de abonament merge pentru %d instrument(e); "
                                           "acesta e al %d-lea jurnal de pe calculator." % (allowed, n + 1))
                    if ok:
                        try:
                            text = calculate(page, s)
                        except Exception as e:
                            log("EROARE: " + str(e))
                            log(traceback.format_exc().strip().replace("\n", " | "))
                            text = "Calculul nu a mers: " + str(e)
                    page.call("done", text=text, requestedAt=str(requested) if requested else "")
                    log("Gata: " + text)
            except Exception as e:
                log("Nu pot vorbi cu pagina: " + str(e))
        if once:
            return
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
