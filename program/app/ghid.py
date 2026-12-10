# Ghidul instalarii jurnalului (din 09.12.2026 el este instalarea): o pagina (ghid.html) intr-o fereastra Edge fara
# bara de adrese, servita de acest program din Python-ul instalat. Pagina arata pasii cu poze; programul face ce
# pagina nu poate: verificarile calculatorului, MetaTrader-ele instalate, lista simbolurilor brokerului (prin copia
# MetaTrader pentru calcul, cererea "L" a lui JurnalCalcul), link-ul paginii, setari.json, pornirea cu Windows,
# iconita de pe desktop si proba ca programul de calcul vorbeste cu pagina.
#
# Sta in folderul app, langa calcul-client.py, si se pune la zi odata cu el (fisierele app stau unul langa altul,
# fara subfoldere: asa le primeste try_update din calcul-client.py).
# Planul: .claude\planuri\PLAN-jurnal-pentru-clienti.md; README-ul: langa sursa (.claude\jurnal-clienti\ghid).
#
# Folosire (din folderul programului instalat):
#   python\pythonw.exe -I app\ghid.py                  fereastra ghidului
#   python\python.exe  -I app\ghid.py --fara-fereastra scrie adresa ghidului si nu deschide fereastra (probe)
#   python\python.exe  -I app\ghid.py --verifica       scrie verificarile (disc, internet, MetaTrader-e) si iese
#
# Siguranta: serverul asculta doar pe 127.0.0.1, pe un port ales la intamplare, si raspunde la /api doar cu jetonul
# (X-Token) dat paginii la pornire; asa o pagina straina din browser nu poate porni nimic.
import datetime
import http.server
import json
import os
import re
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYTHONW = os.path.join(ROOT, "python", "pythonw.exe")
PROGRAM = os.path.join(HERE, "calcul-client.py")
ICON = os.path.join(ROOT, "iconita.ico")
APPDATA = os.environ.get("APPDATA", "")
LOCAL = os.environ.get("LOCALAPPDATA", "")
SETTINGS_DIR = os.path.join(APPDATA, "JurnalBackTesting")
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "setari.json")
HOME = os.path.join(LOCAL, "JurnalBackTesting")
GUIDE_LOG = os.path.join(HOME, "ghid-instalare.txt")
PROGRESS_FILE = os.path.join(HOME, "ghid-progres.json")
LOCK_FILE = os.path.join(HOME, "ghid-port.json")
PUBLIC_PLACE = "https://raw.githubusercontent.com/Giurea-Razvan/jurnal-back-testing-versiuni/main/versiune.json"
MIN_FREE_GB = 3
STATIC_EXT = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
              ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png",
              ".svg": "image/svg+xml", ".ico": "image/x-icon", ".json": "application/json; charset=utf-8"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TOKEN = secrets.token_hex(16)
last_ping = time.time()


def log(text):
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(GUIDE_LOG, "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S") + "  " + text + "\n")
    except OSError:
        pass


def powershell(script, env=None, timeout=120):
    """Porneste o comanda PowerShell fara fereastra; valorile vin prin variabile de mediu (fara ghilimele in comanda)."""
    e = dict(os.environ)
    e.update(env or {})
    p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=e,
                       timeout=timeout, creationflags=NO_WINDOW)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# ---------- verificarile calculatorului ----------

def check_disk():
    import shutil
    drive = os.path.splitdrive(LOCAL or HERE)[0] + "\\"
    free = shutil.disk_usage(drive).free / 1024 ** 3
    return {"ok": free >= MIN_FREE_GB, "text": "Loc liber pe discul %s %.1f GB (trebuie cel puțin %d GB)" % (drive.rstrip("\\"), free, MIN_FREE_GB)}


def check_internet():
    try:
        with urllib.request.urlopen(PUBLIC_PLACE, timeout=20) as r:
            return {"ok": r.status == 200, "text": "Legătura la internet și locul de unde vin actualizările"}
    except Exception as e:
        return {"ok": False, "text": "Legătura la internet: nu ajung la locul actualizărilor (%s)" % e}


def checks():
    import platform
    out = [{"ok": platform.machine().endswith("64"), "text": "Windows pe 64 de biți"}, check_disk(), check_internet()]
    for c in out:
        log("Verificare: %s %s" % (c["ok"], c["text"]))
    return out


# ---------- MetaTrader-ele instalate ----------

def read_text_any(path):
    """common.ini si origin.txt ale lui MetaTrader sunt in UTF-16; altele pot fi UTF-8."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le", "replace")
    return raw.decode("utf-8-sig", "replace")


def ini_value(path, section, key):
    if not os.path.isfile(path):
        return ""
    cur = None
    for line in read_text_any(path).splitlines():
        t = line.strip()
        m = re.match(r"^\[(.+)\]$", t)
        if m:
            cur = m.group(1).lower()
            continue
        if cur == section.lower() and t.lower().startswith(key.lower() + "="):
            return t.split("=", 1)[1].strip()
    return ""


def terminal_info(terminal, data):
    ini = os.path.join(data, "config", "common.ini")
    server, login = ini_value(ini, "Common", "Server"), ini_value(ini, "Common", "Login")
    demo = bool(re.search(r"demo", server, re.I)) and bool(login)
    if not server:
        state = "nu are cont salvat"
    elif demo:
        state = "cont demo %s (%s)" % (login, server)
    else:
        state = "nu e cont demo (%s)" % server
    return {"terminal": terminal, "data": data, "server": server, "login": login, "demo": demo,
            "name": os.path.basename(terminal.rstrip("\\")), "state": state}


def find_terminals():
    """O instalare obisnuita isi tine datele in %APPDATA%\\MetaQuotes\\Terminal\\<cod> (origin.txt = folderul
    programului); una portabila le tine langa terminal64.exe."""
    found = []
    base = os.path.join(APPDATA, "MetaQuotes", "Terminal")
    if not os.path.isdir(base):
        return found
    for d in sorted(os.listdir(base)):
        data = os.path.join(base, d)
        origin = os.path.join(data, "origin.txt")
        if not os.path.isfile(origin):
            continue
        terminal = read_text_any(origin).strip().strip("﻿").strip()
        if not os.path.isfile(os.path.join(terminal, "terminal64.exe")):
            continue
        # copiile facute de programul de calcul ("MetaTrader - copia pentru calcul") nu sunt ale clientului
        if "copia pentru calcul" in terminal.lower():
            continue
        info = terminal_info(terminal, data)
        if not info["server"] and os.path.isfile(os.path.join(terminal, "config", "common.ini")):
            info = terminal_info(terminal, terminal)
        same = [x for x in found if x["terminal"].lower() == terminal.lower()]
        if same:
            if same[0]["server"] or not info["server"]:
                continue
            found = [x for x in found if x["terminal"].lower() != terminal.lower()]
        found.append(info)
    return found


def terminal_from_folder(folder):
    if not os.path.isfile(os.path.join(folder, "terminal64.exe")):
        return None
    if os.path.isfile(os.path.join(folder, "config", "common.ini")):
        return terminal_info(folder, folder)
    for t in find_terminals():
        if t["terminal"].lower() == folder.rstrip("\\").lower():
            return t
    return terminal_info(folder, folder)


def pick_folder():
    code, out = powershell(
        "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object Windows.Forms.FolderBrowserDialog; "
        "$d.Description = 'Alege folderul in care este terminal64.exe'; "
        "$f = New-Object Windows.Forms.Form; $f.TopMost = $true; "
        "if ($d.ShowDialog($f) -eq 'OK') { [Console]::Out.Write($d.SelectedPath) }", timeout=600)
    folder = out.strip()
    if not folder:
        return {"ok": False, "text": ""}
    t = terminal_from_folder(folder)
    if not t:
        return {"ok": False, "text": "În folderul acesta nu este terminal64.exe."}
    return {"ok": True, "terminal": t}


# ---------- lista simbolurilor si indicele ----------

def copy_folder():
    s = read_settings()
    home = s.get("folder") or HOME
    return os.path.join(home, "MetaTrader - copia pentru calcul")


def list_symbols(t):
    """Toate simbolurile brokerului, prin copia MetaTrader pentru calcul (aceeasi pe care o foloseste programul de
    calcul, deci prima oara se face acum, nu la primul calcul)."""
    work = os.path.join(HOME, "lucru")
    os.makedirs(work, exist_ok=True)
    req, res = os.path.join(work, "ghid-cerere.txt"), os.path.join(work, "ghid-simboluri.txt")
    with open(req, "w", encoding="ascii", newline="\r\n") as f:
        f.write("L\n")
    if os.path.exists(res):
        os.remove(res)
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "calcul-mt5.ps1"),
           "-InputFile", req, "-OutputFile", res, "-TerminalFolder", t["terminal"], "-CopyFolder", copy_folder(),
           "-TimeoutSeconds", "900"]
    if t.get("data") and t["data"].lower() != t["terminal"].lower():
        cmd += ["-DataFolder", t["data"]]
    log("Lista simbolurilor: " + " ".join(cmd[6:]))
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1000,
                       creationflags=NO_WINDOW)
    log("calcul-mt5: " + (p.stdout or "").strip().replace("\n", " | "))
    if p.returncode != 0 or not os.path.isfile(res):
        raise RuntimeError("MetaTrader nu a dat lista: " + ((p.stdout or p.stderr or "").strip()[-300:]))
    out = []
    with open(res, encoding="cp1252", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) >= 4 and parts[0] == "Y":
                out.append({"name": parts[1], "desc": parts[2], "path": parts[3]})
    return out


def find_dow(symbols):
    """Indicele Dow Jones (US30, US30.cash, DJ30, WS30, "Wall Street 30"); intai cel din Indices, fara futures."""
    best, best_score = None, -1
    for s in symbols:
        n, d, p = s["name"], s["desc"], s["path"]
        if re.search(r"stock|share|equit|actiuni", p, re.I):
            continue
        hit = (re.match(r"(?i)^(us ?30|dj ?30|ws ?30|usa ?30|dji|dow ?30|wall ?st)", n) or
               re.search(r"(?i)wall ?street ?30|dow ?jones|\bus ?30\b", d))
        if not hit:
            continue
        score = 10
        if re.search(r"indic|index", p, re.I):
            score += 10
        if re.search(r"fut|future", p + " " + d, re.I) or re.search(r"[_.-](?:[FGHJKMNQUVXZ]\d{1,2}|\d{4})$", n, re.I):
            score -= 8
        if re.search(r"cash|spot", p + " " + d + " " + n, re.I):
            score += 3
        if n.upper().startswith("US30"):
            score += 2
        if score > best_score:
            best, best_score = s, score
    return best


def index_list(symbols):
    """Doar indicii brokerului (cel mult 300): pentru pagina cu programul de dinainte de 0.3.4, care nu stie lista
    intreaga (vezi save_symbol)."""
    out = [{"name": s["name"], "desc": s["desc"]} for s in symbols if re.search(r"indic|index", s["path"], re.I)]
    return out[:300]


def symbol_rows(symbols):
    """Lista intreaga, ca randuri [nume, descriere, cale]: pentru alegerea din ghid si din fereastra "Setări"."""
    return [[s["name"], s["desc"], s["path"]] for s in symbols]


LAST_SYMBOLS = []   # lista din ultima cerere "indice": o trimite save_symbol paginii, fara drumul inapoi prin browser


# ---------- pagina clientului ----------

def page_call(url, payload, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def split_link(text):
    m = re.match(r"^\s*(https://script\.google\.com/\S+/exec)\?k=([A-Za-z0-9]+)\s*$", text or "")
    return (m.group(1), m.group(2)) if m else None


def check_link(text):
    parts = split_link(text)
    if not parts:
        return {"ok": False, "text": "Link-ul nu e întreg: trebuie să înceapă cu https://script.google.com/ și să aibă la sfârșit /exec?k= urmat de cheie."}
    try:
        out = page_call(parts[0], {"k": parts[1], "action": "status"})
    except Exception as e:
        return {"ok": False, "text": "Nu ajung la pagină. Verifică pasul cu „Who has access: Oricine / Anyone”. Eroarea: %s" % e}
    if out.get("ok"):
        name = re.sub(r"[\x00-\x1f\x7f]+", " ", str(out.get("file", ""))).strip()
        return {"ok": True, "url": parts[0], "key": parts[1], "file": name, "text": "Pagina răspunde: fișierul „%s”." % name}
    why = str(out.get("error", ""))
    if "cheie" in why:
        why = "cheia nu se potrivește (ai făcut între timp alt link? Folosește-l pe cel mai nou)."
    return {"ok": False, "text": "Pagina a refuzat: " + why}


def save_symbol(url, key, symbol):
    if not re.match(r"^[A-Za-z0-9._#+\-]{1,30}$", symbol or ""):
        return {"ok": False, "text": "Numele nu e bun: doar litere, cifre și . _ # + -, fără spații."}
    out = page_call(url, {"k": key, "action": "write",
                          "data": [{"range": "'Setari si informatii utile'!B2", "values": [[symbol]]}]})
    if not out.get("ok"):
        return {"ok": False, "text": "Pagina a refuzat: %s" % out.get("error")}
    if LAST_SYMBOLS:
        # lista intreaga (foaia ascunsa, din 0.3.4); o pagina mai veche nu stie "symbolTree": primeste doar indicii
        try:
            r = page_call(url, {"k": key, "action": "symbolTree", "rows": symbol_rows(LAST_SYMBOLS)}, timeout=180)
            if not r.get("ok"):
                log("Lista intreaga refuzata (%s); trimit doar indicii" % r.get("error"))
                page_call(url, {"k": key, "action": "symbols", "list": index_list(LAST_SYMBOLS)})
        except Exception as e:
            log("Lista simbolurilor nu s-a trimis: %s" % e)
    log("Indicele scris in B2: " + symbol)
    return {"ok": True, "text": "Scris în fișier: %s. Îl poți schimba oricând din pagină, fereastra „Setări”." % symbol}


# ---------- codul de abonament (din 10.12.2026) ----------
# pagina web a tabelului de coduri al lui (aceeasi ca CODES_URL din calcul-client.py)
CODES_URL = "https://script.google.com/macros/s/AKfycbyIZfTMS6NLT78Ep1Ec2NxJ_rZV6yN9_t06Zm92durrMFa0qhwhIh0wtqw4CWgqbOo/exec"


def save_code(url, key, code):
    """Verifica codul la tabelul de coduri si, daca e bun, il scrie in jurnal (setCode)."""
    code = re.sub(r"\s+", "", code or "").upper()
    if not re.match(r"^JBT-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$", code):
        return {"ok": False, "text": "Codul nu are forma bună: JBT- urmat de trei grupe de câte 4 litere și cifre (ex. JBT-AB2C-DE3F-GH4J)."}
    try:
        req = urllib.request.Request(CODES_URL + "?cod=" + urllib.request.quote(code), headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log("Tabelul de coduri nu raspunde: %s" % e)
        return {"ok": False, "text": "Nu pot verifica acum codul (internetul?). Încearcă din nou peste un minut."}
    if not out.get("ok") or not out.get("valid"):
        why = {"Codul nu exista.": "codul nu există", "Codul e oprit.": "codul e oprit"}.get(out.get("why"))
        if not why and out.get("until"):
            why = "codul a expirat la " + out["until"]
        return {"ok": False, "text": "Codul nu e bun: %s. Verifică-l sau cere unul nou de la cel care ți-a dat programul." % (why or "nu se poate verifica")}
    r = page_call(url, {"k": key, "action": "setCode", "code": code})
    if not r.get("ok"):
        return {"ok": False, "text": "Pagina a refuzat codul: %s" % r.get("error")}
    log("Codul de abonament scris in jurnal (bun pana la %s)" % out.get("until"))
    return {"ok": True, "code": code, "text": "Codul e bun până la %s. L-am scris în jurnalul tău." % out.get("until", "?")}


# ---------- pasul final: setarile, pornirea cu Windows, iconita, proba ----------

def read_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def stop_program():
    """Un singur program de calcul pe calculator: altfel doua ar raspunde la aceeasi cerere."""
    powershell("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | "
               "Where-Object { $_.CommandLine -like '*calcul-client.py*' } | "
               "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")


def save_settings(url, key, t):
    s = read_settings()
    s["url"], s["cheie"], s["terminal"] = url, key, t["terminal"]
    # lista jurnalelor, cate unul pe instrument (din 10.12.2026; acum doar US30): jurnalul de acum ia locul celui vechi
    # al aceluiasi instrument
    js = [j for j in s.get("jurnale") or [] if j.get("instrument") != "US30"]
    s["jurnale"] = [{"instrument": "US30", "url": url, "cheie": key}] + js
    s["date_terminal"] = "" if t["data"].lower() == t["terminal"].lower() else t["data"]
    s.setdefault("folder", "")
    os.makedirs(SETTINGS_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=4)


def set_shortcuts(url, key):
    code, out = powershell(
        "$s = New-Object -ComObject WScript.Shell; $st = [Environment]::GetFolderPath('Startup'); "
        "$l = $s.CreateShortcut((Join-Path $st 'Jurnal back testing - programul de calcul.lnk')); "
        "$l.TargetPath = $env:J_PYW; $l.Arguments = '-I \"' + $env:J_PROG + '\"'; $l.WorkingDirectory = $env:J_HOME; "
        "$l.IconLocation = $env:J_ICON + ',0'; $l.Description = 'Programul de calcul al jurnalului de back testing'; $l.Save(); "
        "$d = [Environment]::GetFolderPath('Desktop'); "
        "$t = \"[InternetShortcut]`r`nURL=\" + $env:J_URL + \"`r`nIconFile=\" + $env:J_ICON + \"`r`nIconIndex=0`r`n\"; "
        "[IO.File]::WriteAllText((Join-Path $d 'Jurnal back testing.url'), $t, [Text.Encoding]::ASCII)",
        env={"J_PYW": PYTHONW, "J_PROG": PROGRAM, "J_HOME": HOME, "J_ICON": ICON, "J_URL": url + "?k=" + key})
    if code != 0:
        raise RuntimeError("scurtaturile nu s-au facut: " + out.strip()[-300:])


def start_program():
    os.makedirs(HOME, exist_ok=True)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | NO_WINDOW
    subprocess.Popen([PYTHONW, "-I", PROGRAM], cwd=HOME, close_fds=True, creationflags=flags)


def program_state(since):
    """Ce a scris programul in jurnalul lui dupa ora data: 'pornit', 'rau: <motiv>' sau ''."""
    s = read_settings()
    log_file = os.path.join(s.get("folder") or HOME, "jurnal-program.txt")
    if not os.path.isfile(log_file):
        return ""
    started = False
    with open(log_file, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                when = datetime.datetime.strptime(line[:19], "%d.%m.%Y %H:%M:%S").timestamp()
            except ValueError:
                continue
            if when < since:
                continue
            msg = line[21:].strip()
            if msg.startswith("Programul de calcul") and "a pornit" in msg:
                started = True
            elif started and (msg.startswith("Nu pot vorbi") or msg.startswith("EROARE")):
                return "rau: " + msg
    return "pornit" if started else ""


def start_all(url, key, t):
    stop_program()
    save_settings(url, key, t)
    set_shortcuts(url, key)
    since = time.time() - 2
    start_program()
    log("Setarile, scurtaturile si pornirea: facute")
    return {"ok": True, "since": since}


# ---------- memoria (clipboard) si deschiderea linkurilor ----------

def clipboard_get():
    code, out = powershell("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Clipboard -Raw")
    return out.strip()


def clipboard_set(text):
    powershell("Set-Clipboard -Value $env:J_TEXT", env={"J_TEXT": text})


def allow_front():
    """Da voie browserului sa vina in fata ghidului. Fara asta, Windows il lasa in spate (programul nostru nu e
    fereastra din fata) si omul crede ca butonul nu merge. O apasare de F24 (tasta fara efect) face programul
    "ultimul care a primit o apasare", iar asa poate da voie altuia sa vina in fata."""
    try:
        import ctypes
        from ctypes import wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class INPUT(ctypes.Structure):
            class _U(ctypes.Union):
                _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]

        user32 = ctypes.WinDLL("user32")
        keys = (INPUT * 2)()
        for i, flags in enumerate((0, 2)):  # 0 = apasa, 2 = ridica
            keys[i].type = 1
            keys[i].ki = KEYBDINPUT(0x87, 0, flags, 0, 0)
        user32.SendInput(2, keys, ctypes.sizeof(INPUT))
        user32.AllowSetForegroundWindow(wintypes.DWORD(0xFFFFFFFF))
    except Exception as e:
        log("Nu am putut aduce browserul in fata: %s" % e)


def open_url(url):
    if not re.match(r"^https://", url or ""):
        return {"ok": False}
    allow_front()
    os.startfile(url)
    return {"ok": True}


# ---------- progresul ghidului ----------

def load_progress():
    try:
        with open(PROGRESS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_progress(data):
    os.makedirs(HOME, exist_ok=True)
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return {"ok": True}


def state():
    s = read_settings()
    prefill = s["url"] + "?k=" + s["cheie"] if s.get("url") and s.get("cheie") else ""
    version = ""
    try:
        with open(PROGRAM, encoding="utf-8") as f:
            m = re.search(r'^VERSION = "(.+)"', f.read(), re.M)
            version = m.group(1) if m else ""
    except OSError:
        pass
    return {"progress": load_progress(), "prefill": prefill, "version": version}


# ---------- serverul ----------

def api(path, body):
    global last_ping, LAST_SYMBOLS
    last_ping = time.time()
    if path == "ping":
        return {"ok": True}
    if path == "stare":
        return state()
    if path == "progres":
        return save_progress(body.get("data") or {})
    if path == "verifica":
        return {"checks": checks()}
    if path == "terminale":
        return {"list": find_terminals()}
    if path == "alege-folder":
        return pick_folder()
    if path == "deschide":
        return open_url(body.get("url", ""))
    if path == "citeste-memoria":
        return {"text": clipboard_get()}
    if path == "pune-in-memorie":
        clipboard_set(str(body.get("text", "")))
        return {"ok": True}
    if path == "verifica-link":
        r = check_link(body.get("link", ""))
        log("Link: %s %s" % (r["ok"], r["text"]))
        return r
    if path == "indice":
        syms = list_symbols(body["terminal"])
        LAST_SYMBOLS = syms
        dow = find_dow(syms)
        log("Simboluri: %d; indicele: %s" % (len(syms), dow["name"] if dow else "negasit"))
        return {"count": len(syms), "found": dow, "symbols": symbol_rows(syms)}
    if path == "scrie-indice":
        return save_symbol(body["url"], body["key"], body.get("symbol", "").strip())
    if path == "cod":
        return save_code(body["url"], body["key"], str(body.get("code", "")))
    if path == "porneste":
        return start_all(body["url"], body["key"], body["terminal"])
    if path == "stare-program":
        return {"state": program_state(float(body.get("since", 0)))}
    if path == "inchide":
        threading.Timer(0.5, lambda: os._exit(0)).start()
        return {"ok": True}
    raise ValueError("cerere necunoscuta: " + path)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        name = self.path.split("?", 1)[0].lstrip("/") or "ghid.html"
        ext = os.path.splitext(name)[1].lower()
        # doar fisierele ghidului, de langa acest program
        if "/" in name or "\\" in name or ext not in STATIC_EXT or not (name.startswith("ghid") or name == "iconita.ico"):
            return self.send(404, b"", "text/plain")
        path = os.path.join(HERE, name)
        if name == "iconita.ico":
            path = ICON
        if not os.path.isfile(path):
            return self.send(404, b"", "text/plain")
        with open(path, "rb") as f:
            self.send(200, f.read(), STATIC_EXT[ext])

    def do_POST(self):
        if not self.path.startswith("/api/") or self.headers.get("X-Token") != TOKEN:
            return self.send(403, b"{}", "application/json")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
            out = api(self.path[5:], body)
            code = 200
        except Exception as e:
            log("EROARE %s: %s" % (self.path, e))
            out, code = {"error": str(e)}, 500
        self.send(code, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def find_edge():
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe") as k:
                    p = winreg.QueryValue(k, None)
                    if p and os.path.isfile(p):
                        return p
            except OSError:
                pass
    except ImportError:
        pass
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), LOCAL):
        p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if base and os.path.isfile(p):
            return p
    return ""


def open_window(url):
    edge = find_edge()
    if edge:
        # profil separat: fereastra ghidului nu se amesteca cu browserul omului
        subprocess.Popen([edge, "--app=" + url, "--user-data-dir=" + os.path.join(HOME, "ghid-fereastra"),
                          "--window-size=1240,900", "--no-first-run", "--no-default-browser-check"],
                         close_fds=True)
    else:
        import webbrowser
        webbrowser.open(url)


def already_running():
    """Daca ghidul e deja pornit, ii deschide fereastra din nou (nu porneste al doilea)."""
    try:
        with open(LOCK_FILE, encoding="utf-8") as f:
            lk = json.load(f)
        req = urllib.request.Request("http://127.0.0.1:%d/api/ping" % lk["port"], data=b"{}", method="POST",
                                     headers={"X-Token": lk["token"], "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3):
            pass
        open_window("http://127.0.0.1:%d/ghid.html?t=%s" % (lk["port"], lk["token"]))
        return True
    except Exception:
        return False


def watchdog():
    """Se opreste singur cand fereastra ghidului s-a inchis (pagina nu mai trimite semne de viata)."""
    while True:
        time.sleep(10)
        if time.time() - last_ping > 90:
            log("Ghidul s-a inchis (fereastra nu mai raspunde)")
            os._exit(0)


def main():
    # fereastra Windows nu stie toate literele (ex. "ț"); fara asta, afisarea opreste programul
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if "--verifica" in sys.argv:
        for c in checks():
            print(("DA   " if c["ok"] else "NU   ") + c["text"])
        for t in find_terminals():
            print(("DA   " if t["demo"] else "NU   ") + "MetaTrader: %s  %s  [%s]" % (t["name"], t["state"], t["terminal"]))
        return
    if already_running():
        return
    srv = Server(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    os.makedirs(HOME, exist_ok=True)
    with open(LOCK_FILE, "w", encoding="utf-8") as f:
        json.dump({"port": port, "token": TOKEN, "pid": os.getpid()}, f)
    url = "http://127.0.0.1:%d/ghid.html?t=%s" % (port, TOKEN)
    log("Ghidul a pornit din %s, port %d" % (ROOT, port))
    if "--fara-fereastra" in sys.argv:
        print(url, flush=True)
    else:
        open_window(url)
    threading.Thread(target=watchdog, daemon=True).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
