// ===== Code.js =====
// Pagina jurnalului pentru clienti (Apps Script legat de fisierul clientului; vine cu copia fisierului).
// Pagina si programul de calcul de pe calculatorul clientului intra cu cheia fisierului (link-ul ?k=...),
// nu dupa adresa de e-mail. Se trimite din calculator cu clasp (vezi README.md din acest folder).
//
// Ce face:
//   doGet     - arata pagina (index.html) pe telefon sau pe calculator; pune si declansatorii programului
//               care scrie "Rezumat rezultate", daca lipsesc (Rezumat.js, in acelasi proiect)
//   saveEntry - scrie un semnal pe primul rand liber din foaia de semnale (SHEET_NAME), dupa NUMELE coloanelor
//               (randul 1); id-ul, datele si ora le scrie ca numere Google Sheets
//   buildRow  - face randul din raspunsuri (fara tabel; se poate proba si in Node)
// Ferestrele paginii (Tablou, Tranzactii, Analiza, De completat) si "Modifica tranzactia": Ferestre.js.
// Fereastra Setari: getSettings / saveSettings (celulele din SETTING_CELLS, in foaia SETTINGS_NAME).

var SHEET_NAME = 'Semnalele notate de tine (din pagina de notare sau de mana)';
var SETTINGS_NAME = 'Setari si informatii utile';
var LEVELS = ['0.382', '0.5', '0.618', '0.786', '0.89', '1', '1.12', '1.272', '1.618', '2.618'];
var GRIDS = {
  fib: 'Nivel Fib atins cu wick',
  inchis: 'Bar Daily inchis peste/sub nivelurile Fib',
  inchis3: 'Nivel Fib inchis peste/sub cu bar de 3 min'
};
var COL = {
  id: 'Id-ul tranzactiei',
  strat: 'Strategie',
  tf: 'Time frame semnal 3PS',
  tip: 'Tip intrare',
  date: 'Data barului de semnal',
  time: 'Ora barului de semnal',
  daily: 'Data barului Daily dupa care se calculeaza managementurile Daily',
  dailyConf: 'Confluenta barului Daily dupa care se calculeaza managementurile Daily',
  luata: 'Tranzactia a fost luata in cont real / Prop?',
  obs: 'Observatii',
  pivot: 'Baruri folosite ca pivot (gol = standard, 5 baruri)',
  conf: 'Confluente',
  bars: 'Baruri de semnal pe un time frame mai mare',
  motiv: 'Motivul pentru care tranzactia nu a fost luata in cont real / Prop',
  rreal: 'R obtinut in cont real / Prop',
  nota: 'Increderea mea in tranzactie (1-5)',
  link: 'Link poza in TradingView',
  fib0: 'Pretul de la nivelul 0 al Fib-ului pentru management',
  fib1: 'Pretul de la nivelul 1 al Fib-ului pentru management',
  fibtf: 'Time frame-ul pe care e tras Fib-ul pentru management'
};
var FIB_TFS = ['3 min', '15 min', '1H', '4H', 'Daily', 'Weekly', 'Monthly'];
var NO_FIB = 'Nu exista Fib pentru management';
// Confluentele din care poate veni barul Daily (lista coloanei din foaia de semnale)
var DAILY_CONFS = ['Bull Bear', 'KC Daily', 'Bar Daily inchis peste/sub nivelurile Fib'];
// Formatele celulelor cu numere de data / ora (aceleasi ca pe coloanele foii de semnale)
var FORMATS = {};
FORMATS[COL.id] = 'dd.mm.yyyy hh:mm:ss';
FORMATS[COL.date] = 'dd.mm.yyyy';
FORMATS[COL.time] = 'hh:mm';
FORMATS[COL.daily] = 'dd.mm.yyyy';

// Versiunea programului din fisier (Code.js + Ferestre.js + Rezumat.js); o creste publica-versiune.ps1 la fiecare
// versiune pusa in locul public. Usa programului o spune la "status", cu locul de unde a venit (Intrare.js).
var SERVER_VERSION = '2';

// Cheia fisierului: un sir lung, aleator, tinut in Script Properties (nu in tabel). Fara ea pagina nu
// arata nimic si programul de pe calculator nu poate citi sau scrie.
var KEY_PROP = 'PAGE_KEY';
var CALC_PROP = 'CALC_REQUEST';   // ora (ms) la care s-a apasat "Calculeaza"; gol = nicio cerere
var DONE_PROP = 'CALC_DONE';      // JSON {at, text}: ultimul raspuns al programului de calcul
var SEEN_PROP = 'PC_SEEN';        // ora (ms) la care programul de calcul a intrebat ultima oara
var SYMBOLS_PROP = 'MT_SYMBOLS';  // JSON [{name, desc}]: doar indicii, trimisi de ghidul de dinainte de 0.3.4
// Din 0.3.4: lista tuturor instrumentelor brokerului (~7700 la IC Markets), intr-o foaie ascunsa (o valoare din Script
// Properties tine cel mult 9 KB). Coloanele: nume, descriere, cale ("Forex\Majors\EURUSD").
var SYMBOLS_SHEET = 'Lista instrumentelor din MetaTrader';
var KEY_OK = false;               // pus pe true de handleApi_ / handlePost_ dupa ce cheia s-a potrivit
// Codul de abonament al clientului (din 10.12.2026): il scrie ghidul instalarii (setCode) sau clientul in fereastra
// "Setari"; programul de calcul il ia la "status" si il verifica la tabelul de coduri inainte de fiecare calcul
var CODE_PROP = 'SUB_CODE';
var CODE_RE = /^JBT-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$/;
function cleanCode_(x) {
  var c = String(x || '').toUpperCase().replace(/\s+/g, '');
  if (c && !CODE_RE.test(c)) throw new Error('Codul de abonament nu are forma buna: JBT-XXXX-XXXX-XXXX.');
  return c;
}

function pageKey_() {
  return PropertiesService.getScriptProperties().getProperty(KEY_PROP) || '';
}

function keyMatches_(k) {
  var key = pageKey_();
  return !!key && typeof k === 'string' && k === key;
}

function handleGet_(e) {
  var k = e && e.parameter ? e.parameter.k : '';
  if (!keyMatches_(k)) {
    return HtmlService.createHtmlOutput('<p style="font-family:sans-serif;font-size:18px;margin:40px">' +
      'Link-ul paginii nu este complet. Deschide pagina cu link-ul primit la instalare.</p>')
      .setTitle('Jurnal back testing');
  }
  // declansatorii programului care scrie "Rezumat rezultate" (Rezumat.js), daca lipsesc
  try {
    ensureSummaryTriggers();
  } catch (err) {
    console.log('Declansatorii rezumatului nu s-au putut pune: ' + err.message);
  }
  var t = pageTemplate_();
  t.key = k;
  return t.evaluate()
    .setTitle('Jurnal back testing')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, viewport-fit=cover');
}

// Pagina vine din locul public al versiunilor (GitHub-ul lui), semnata: o schimbare de aspect ajunge la toti clientii
// la urmatoarea deschidere, fara niciun pas al lor. Daca GitHub nu raspunde, stampila sau amprenta nu se potrivesc sau
// pagina nu are locul cheii, se foloseste index.html din fisier. Fara memorare: ~100 KB, peste limita CacheService.
function pageTemplate_() {
  try {
    // verifiedFetch_ (Intrare.js): doar pagina cu amprenta din versiune.json semnat cu o stampila a lui
    var html = typeof verifiedFetch_ === 'function' ? verifiedFetch_('pagina/index.html') : '';
    if (html.indexOf('<?!= JSON.stringify(key) ?>') >= 0) return HtmlService.createTemplate(html);
    console.log('Pagina din locul public nu e semnata sau nu e buna; folosesc pagina din fisier.');
  } catch (e) {
    console.log('Pagina din locul public nu s-a putut lua: ' + e.message + '; folosesc pagina din fisier.');
  }
  return HtmlService.createTemplateFromFile('index');
}

// Singura usa a paginii catre program: verifica cheia, apoi cheama functia ceruta (doar din lista)
var API_FUNCS = ['getPageInfo', 'saveEntry', 'getJournalData', 'getEntry', 'updateEntry', 'setExtraFields',
                 'getFilterPresets', 'saveFilterPreset', 'deleteFilterPreset', 'requestCalculation', 'getCalcStatus',
                 'getSettings', 'saveSettings'];
function handleApi_(k, name, args) {
  if (!keyMatches_(k)) throw new Error('Cheia paginii nu se potriveste: deschide pagina cu link-ul primit la instalare.');
  if (API_FUNCS.indexOf(name) < 0) throw new Error('Actiune necunoscuta: ' + name);
  KEY_OK = true;
  return globalThis[name].apply(null, args || []);
}

function isOwner_() {
  return KEY_OK;
}

// Pusa la inceputul fiecarei functii care citeste sau scrie jurnalul (o functie se poate chema si pe ocolite)
function requireOwner_() {
  if (!KEY_OK) throw new Error('Cheia paginii lipseste: deschide pagina cu link-ul primit la instalare.');
}

// Din meniul "Jurnal back testing" al fisierului: cere adresa paginii publicate (cea din fereastra "Implementare",
// care se termina cu /exec), face o cheie noua si scrie link-ul paginii in B8 (cel vechi nu mai merge).
// La o copie noua a fisierului se porneste o data, dupa publicarea paginii.
// Adresa nu se ia din ScriptApp.getService().getUrl(): pe 08.12.2026 a dat o adresa veche ("Pagina nu a fost gasita").
var URL_PROP = 'PAGE_URL';
function setupPageKey() {
  var ui = SpreadsheetApp.getUi();
  var props = PropertiesService.getScriptProperties();
  var old = props.getProperty(URL_PROP) || '';
  var ask = ui.prompt('Link-ul paginii',
    'Lipeste aici adresa aplicatiei web (Web app, Adresa URL), din fereastra Deploy / Implementare (se termina cu /exec).' +
    (old ? '\n\nGol = ramane adresa de acum:\n' + old : ''), ui.ButtonSet.OK_CANCEL);
  if (ask.getSelectedButton() !== ui.Button.OK) return;
  var url = ask.getResponseText().trim().replace(/\?.*$/, '') || old;
  if (!/^https:\/\/script\.google\.com\/.+\/exec$/.test(url)) {
    ui.alert('Adresa nu e buna: trebuie sa inceapa cu https://script.google.com/ si sa se termine cu /exec. Incearca din nou.');
    return;
  }
  var key = Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, '');
  props.setProperty(URL_PROP, url);
  props.setProperty(KEY_PROP, key);
  var link = url + '?k=' + key;
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SETTINGS_NAME);
  if (sh) sh.getRange('B8').setValue(link);
  // "Fa o copie" din Google pune un Enter la sfarsitul numelui copiei (proba de client, 09.12.2026): il scot
  // Din 10.12.2026 (cerut de el): si "Copie a " / "Copy of " pus de Google la inceput, ca jurnalul sa se numeasca
  // ca fisierul model ("Jurnal Back Testing US30")
  var clean = ss.getName().replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().replace(/^(Copie a|Copy of)\s+/i, '').trim();
  try { if (clean && clean !== ss.getName()) ss.rename(clean); } catch (e) { /* numele ramane; programul il curata oricum */ }
  showLinkDialog_(link, 'Link-ul paginii tale e gata.');
}

// Din meniu, "Copiaza link-ul paginii" (din 0.3.5, cerut de el 09.12.2026, pentru reinstalare sau un link pierdut):
// arata link-ul de acum, cu aceeasi cheie (link-ul de pe telefon merge mai departe)
function copyPageLink() {
  var props = PropertiesService.getScriptProperties();
  var url = props.getProperty(URL_PROP) || '', key = props.getProperty(KEY_PROP) || '';
  if (!url || !key) {
    SpreadsheetApp.getUi().alert('Pagina ta nu are inca un link. Fa-l din meniu: Jurnal back testing > Fa link-ul paginii (cheie noua).');
    return;
  }
  showLinkDialog_(url + '?k=' + key, 'Acesta e link-ul paginii tale.');
}

// Fereastra cu un singur buton "Copiaza link-ul": din fereastra simpla (ui.alert) link-ul se copia greu
// Din 0.3.6 (cerut de el 09.12.2026): si codul QR al link-ului, pentru telefon. Biblioteca (qrcode-generator, MIT)
// vine din locul public, verificata ca restul programului; codul se face in fereastra, fara niciun site de coduri QR
// (link-ul are cheia jurnalului). Fara biblioteca, fereastra e cea de dinainte.
function showLinkDialog_(link, title) {
  var ui = SpreadsheetApp.getUi();
  var qr = '';
  try { if (typeof verifiedFetch_ === 'function') qr = verifiedFetch_('pagina/qrcode.js'); } catch (e) { qr = ''; }
  if (qr.indexOf('</script') >= 0) qr = '';
  var h = '<div style="font:15px Arial,sans-serif;color:#222">' +
    '<p>' + title + ' Apasa butonul albastru, apoi intoarce-te in ghidul instalarii (sau lipeste-l unde ai nevoie).</p>' +
    '<textarea id="l" readonly style="width:100%;height:70px;font:13px monospace">' + link + '</textarea>' +
    '<p><button id="b" style="font:bold 16px Arial;background:#1a73e8;color:#fff;border:0;border-radius:8px;padding:12px 22px;cursor:pointer">Copiaza link-ul</button>' +
    ' <span id="m" style="color:#188038;font-weight:bold"></span></p>' +
    '<p style="color:#666;font-size:13px">Pastreaza-l doar pentru tine: cine il are iti poate vedea jurnalul. E scris si in celula B8 din "' +
    SETTINGS_NAME + '".</p>' +
    (qr ? '<div id="q" style="display:flex;gap:14px;align-items:center"><div id="qi" style="width:170px;height:170px;flex:none"></div>' +
      '<p style="margin:0"><b>Pe telefon:</b> deschide camera telefonului si indreapt-o spre acest cod. Apasa link-ul care apare: ' +
      'se deschide pagina ta. Pune-o apoi pe ecranul telefonului (in meniul browserului: "Adauga pe ecranul de pornire").</p></div>' +
      // Proba din 09.12.2026: cu alt cont Google pus primul in browserul telefonului, Google da "Fisierul nu poate fi
      // deschis acum"; cu contul jurnalului pus primul, pagina merge (pasii cu poze: ghidul instalarii, pasul "Gata")
      '<p style="font-size:12px;color:#5f6368">Daca pe telefon apare "Fisierul nu poate fi deschis acum": in browser e pus primul alt cont Google. ' +
      'In Chrome: Fila noua, apasa poza contului (sus in dreapta) si alege contul cu care ai facut jurnalul. Scaneaza din nou codul, ' +
      'apoi pune pagina pe ecran (butonul de distribuire, "Adaugati la ecranul principal"): de acum o deschizi din iconita.</p>' : '') +
    '</div>' +
    '<script>document.getElementById("b").onclick=function(){var t=document.getElementById("l");t.focus();t.select();' +
    'var ok=false;try{ok=document.execCommand("copy");}catch(e){}' +
    'document.getElementById("m").textContent=ok?"Copiat!":"Apasa Ctrl+C acum (link-ul e selectat).";};</script>' +
    (qr ? '<script>' + qr + '\n;try{var z=qrcode(0,"M");z.addData(document.getElementById("l").value);z.make();' +
      'document.getElementById("qi").innerHTML=z.createSvgTag({cellSize:4,margin:4,scalable:true});}' +
      'catch(e){document.getElementById("q").style.display="none";}</script>' : '');
  ui.showModalDialog(HtmlService.createHtmlOutput(h).setWidth(560).setHeight(qr ? 560 : 300), 'Link-ul paginii tale');
}

// Din meniu: cere acordul pentru toate permisiunile din appsscript.json (dupa o versiune cu o permisiune noua, sau
// cand o casuta a ramas nebifata; capcana din 08.12.2026 la pagina lui)
function grantPagePermissions() {
  ScriptApp.requireAllScopes(ScriptApp.AuthMode.FULL);
  SpreadsheetApp.getUi().alert('Permisiunile paginii sunt date. Pagina merge.');
}

// Ce arata pagina la pornire: numele fisierului, pivotul standard (B5 din SETTINGS_NAME) si starea calculului
function getPageInfo() {
  requireOwner_();
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SETTINGS_NAME);
  return { file: ss.getName(), pivot: sh ? sh.getRange('B5').getValue() : '', owner: true, why: '',
           calc: getCalcStatus() };
}

// Butonul "Calculeaza": lasa cererea; programul de pe calculatorul clientului o vede cand intreaba
function requestCalculation() {
  requireOwner_();
  PropertiesService.getScriptProperties().setProperty(CALC_PROP, String(Date.now()));
  return getCalcStatus();
}

// Starea calculului, pentru pagina: cererea, ultimul raspuns al programului si cand a intrebat ultima oara
function getCalcStatus() {
  requireOwner_();
  var p = PropertiesService.getScriptProperties();
  var done = null;
  try { done = JSON.parse(p.getProperty(DONE_PROP) || 'null'); } catch (e) { done = null; }
  return { requested: +(p.getProperty(CALC_PROP) || 0), done: done, seen: +(p.getProperty(SEEN_PROP) || 0),
           now: Date.now() };
}

// Setarile din fereastra Setari a paginii: celula din foaia de setari si felul valorii. B5 (barele pivotului) nu e
// aici: numele coloanelor de rezultate au "(5 baruri)" scris in ele si s-ar desparti de valoare.
var SETTING_CELLS = { simbol: 'B2', buffer: 'B3', bufferDaily: 'B4', cancelBars: 'B6' };

function getSettings() {
  requireOwner_();
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SETTINGS_NAME);
  if (!sh) throw new Error('Nu gasesc foaia ' + SETTINGS_NAME + '.');
  var out = {};
  Object.keys(SETTING_CELLS).forEach(function (k) { out[k] = sh.getRange(SETTING_CELLS[k]).getDisplayValue(); });
  // lista intreaga (randuri [nume, descriere, cale]); fara foaie, indicii trimisi de un ghid mai vechi
  var tree = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SYMBOLS_SHEET);
  if (tree && tree.getLastRow() > 0) {
    out.rows = tree.getRange(1, 1, tree.getLastRow(), 3).getDisplayValues().map(function (r) {
      return r.map(function (t) { return t.replace(/^'/, ''); });   // apostroful pus de writeSymbolTree_
    });
  } else {
    var list = [];
    try { list = JSON.parse(PropertiesService.getScriptProperties().getProperty(SYMBOLS_PROP) || '[]'); } catch (e) { list = []; }
    out.rows = list.map(function (x) { return [x.name, x.desc, 'Indices\\' + x.name]; });
  }
  // pentru butonul "Deschide fisierul din Google Drive" din Setari (ceruta de el pe 09.12.2026)
  out.fileUrl = SpreadsheetApp.getActiveSpreadsheet().getUrl();
  out.code = PropertiesService.getScriptProperties().getProperty(CODE_PROP) || '';
  return out;
}

// Verifica fiecare valoare inainte sa scrie ceva: ori se scriu toate, ori niciuna
function saveSettings(v) {
  requireOwner_();
  v = v || {};
  var sym = String(v.simbol || '').trim();
  if (!/^[A-Za-z0-9._#+\-]{1,30}$/.test(sym)) throw new Error('Numele indicelui nu e bun: doar litere, cifre si . _ # + -, fara spatii.');
  function num(x, name, min, whole) {
    var n = Number(String(x).replace(',', '.'));
    if (String(x).trim() === '' || !isFinite(n) || n < min || (whole && Math.round(n) !== n)) {
      throw new Error(name + ': scrie un numar ' + (whole ? 'intreg ' : '') + 'de cel putin ' + min + '.');
    }
    return n;
  }
  var vals = { simbol: sym, buffer: num(v.buffer, 'Buffer KC, Red Line si 3PS', 0, false),
              bufferDaily: num(v.bufferDaily, 'Buffer Daily', 0, false),
              cancelBars: num(v.cancelBars, 'Barele dupa care se anuleaza pending-ul', 1, true) };
  // codul de abonament: doar cand pagina il trimite (o pagina mai veche nu are campul)
  var code = v.hasOwnProperty('code') ? cleanCode_(v.code) : null;
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SETTINGS_NAME);
  if (!sh) throw new Error('Nu gasesc foaia ' + SETTINGS_NAME + '.');
  Object.keys(SETTING_CELLS).forEach(function (k) { sh.getRange(SETTING_CELLS[k]).setValue(vals[k]); });
  if (code !== null) PropertiesService.getScriptProperties().setProperty(CODE_PROP, code);
  SpreadsheetApp.flush();
  return getSettings();
}

// Scrie lista instrumentelor in foaia ascunsa (o face daca lipseste). Ca text simplu: un nume ca "1E5" ramane text, iar
// unul care incepe cu = + - @ primeste un apostrof in fata, ca sa nu devina formula.
function writeSymbolTree_(ss, rows) {
  var clean = (rows || []).slice(0, 20000).map(function (r) {
    return [0, 1, 2].map(function (i) {
      var t = String(r && r[i] != null ? r[i] : '').replace(/[\u0000-\u001f\u007f]+/g, ' ').slice(0, i === 2 ? 200 : 100);
      return /^[=+\-@]/.test(t) ? "'" + t : t;
    });
  }).filter(function (r) { return r[0]; });
  if (!clean.length) throw new Error('lista instrumentelor e goala');
  var sh = ss.getSheetByName(SYMBOLS_SHEET);
  if (!sh) {
    sh = ss.insertSheet(SYMBOLS_SHEET, ss.getSheets().length);
    sh.hideSheet();
  }
  sh.clearContents();
  if (sh.getMaxRows() < clean.length) sh.insertRowsAfter(sh.getMaxRows(), clean.length - sh.getMaxRows());
  if (sh.getMaxColumns() < 3) sh.insertColumnsAfter(sh.getMaxColumns(), 3 - sh.getMaxColumns());
  var rg = sh.getRange(1, 1, clean.length, 3);
  rg.setNumberFormat('@');
  rg.setValues(clean);
  SpreadsheetApp.flush();
  return clean.length;
}

// Programul de calcul de pe calculatorul clientului (POST cu JSON {k, action, ...}):
//   status  - intoarce cererea de calcul (si noteaza ca programul e pornit)
//   read    - {ranges: ["'Foaie'!A1:B2", ...], shown: true|false} -> valorile: shown = textele cum se vad in
//             tabel (getDisplayValues, ca get_values din conector); altfel valorile (numere, date ca text ISO)
//   deleteRows - {sheet, rows: [5, 9]} -> sterge randurile (de jos in sus), ex. "De sters dupa scriere" 
//   write   - {data: [{range, values}, ...]} -> scrie valorile (null = celula ramane cum e)
//   done    - {text, requestedAt} -> ii spune paginii ce s-a calculat; sterge cererea daca e tot aceea
//   symbols - {list: [{name, desc}]} -> indicii brokerului (ghidul instalarii de dinainte de 0.3.4)
//   symbolTree - {rows: [[nume, descriere, cale], ...]} -> toate instrumentele brokerului (ghidul din 0.3.4), in foaia
//             ascunsa SYMBOLS_SHEET, pentru alegerea din fereastra Setari
//   setCode - {code} -> codul de abonament al clientului (ghidul instalarii, din 10.12.2026); "status" il intoarce
// Raspunsul e mereu JSON {ok, ...} sau {ok: false, error}.
function handlePost_(e) {
  var out;
  try {
    var req = JSON.parse(e.postData.contents);
    if (!keyMatches_(req.k)) throw new Error('cheie gresita');
    KEY_OK = true;
    var p = PropertiesService.getScriptProperties();
    p.setProperty(SEEN_PROP, String(Date.now()));
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    if (req.action === 'status') {
      out = { ok: true, requested: +(p.getProperty(CALC_PROP) || 0), file: ss.getName(),
              tz: ss.getSpreadsheetTimeZone(), server: SERVER_VERSION,
              source: typeof SERVER_SOURCE === 'undefined' ? '' : SERVER_SOURCE,
              code: p.getProperty(CODE_PROP) || '' };
    } else if (req.action === 'setCode') {
      p.setProperty(CODE_PROP, cleanCode_(req.code));
      out = { ok: true };
    } else if (req.action === 'read') {
      out = { ok: true, values: (req.ranges || []).map(function (r) {
        var rg = ss.getRange(r);
        return req.shown ? rg.getDisplayValues() : rg.getValues();
      }) };
    } else if (req.action === 'deleteRows') {
      var sh = ss.getSheetByName(req.sheet);
      if (!sh) throw new Error('nu gasesc foaia ' + req.sheet);
      (req.rows || []).slice().sort(function (a, b) { return b - a; }).forEach(function (n) { sh.deleteRow(n); });
      out = { ok: true };
    } else if (req.action === 'write') {
      var lock = LockService.getScriptLock();
      lock.waitLock(30000);
      try {
        (req.data || []).forEach(function (d) { writeKeeping_(ss.getRange(d.range), d.values); });
        SpreadsheetApp.flush();
      } finally {
        lock.releaseLock();
      }
      out = { ok: true };
    } else if (req.action === 'done') {
      p.setProperty(DONE_PROP, JSON.stringify({ at: Date.now(), text: String(req.text || '') }));
      if (String(req.requestedAt || '') === (p.getProperty(CALC_PROP) || '')) p.deleteProperty(CALC_PROP);
      out = { ok: true };
    } else if (req.action === 'symbols') {
      var list = (req.list || []).slice(0, 500).map(function (x) {
        return { name: String(x && x.name || '').slice(0, 30), desc: String(x && x.desc || '').slice(0, 80) };
      }).filter(function (x) { return x.name; });
      p.setProperty(SYMBOLS_PROP, JSON.stringify(list));
      out = { ok: true, count: list.length };
    } else if (req.action === 'symbolTree') {
      out = { ok: true, count: writeSymbolTree_(ss, req.rows) };
    } else {
      throw new Error('actiune necunoscuta: ' + req.action);
    }
  } catch (err) {
    out = { ok: false, error: String(err && err.message || err) };
  }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

// Scrie valorile, dar lasa neatinse celulele cu null (ca "update_values" cu null din pasii de acum)
function writeKeeping_(range, values) {
  if (!values.some(function (row) { return row.some(function (v) { return v === null; }); })) {
    range.setValues(values);
    return;
  }
  var cur = range.getValues();
  range.setValues(values.map(function (row, i) {
    return row.map(function (v, j) { return v === null ? cur[i][j] : v; });
  }));
}

// "2026-11-27" -> numarul zilei in Google Sheets (zile de la 30.12.1899)
function dateSerial(text) {
  var p = String(text).split('-');
  return Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000 + 25569;
}

// "16:57" -> partea din zi
function timeSerial(text) {
  var p = String(text).split(':');
  return (+p[0] * 60 + +p[1]) / 1440;
}

// Raspunsurile paginii -> {nume coloana: valoare}. Arunca eroare la un raspuns lipsa.
function buildRow(a, nowSerial) {
  var strat = { 'KC': ['KC', ''], 'Red Line': ['Red Line', ''], '3PS 1H': ['3PS', '1H'],
                '3PS 4H': ['3PS', '4H'], 'Bull Bear': ['Bull Bear', ''] }[a.strat];
  if (!strat) throw new Error('Strategie necunoscuta: ' + a.strat);
  if (a.tip !== 'Buy' && a.tip !== 'Sell') throw new Error('Tip necunoscut: ' + a.tip);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(a.date || '')) throw new Error('Lipseste data barului de semnal.');
  var daily = a.strat === 'Bull Bear';
  var m3 = a.strat === 'KC' || a.strat === 'Red Line';
  if (!daily && !/^\d{2}:\d{2}$/.test(a.time || '')) throw new Error('Lipseste ora barului de semnal.');
  // barul Daily (doar KC si Red Line, doar cu o confluenta cu bar Daily): data si confluenta ei
  if (a.daily) {
    if (!m3) throw new Error('Barul Daily se noteaza doar la KC si Red Line.');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(a.daily)) throw new Error('Data barului Daily e gresita.');
    if (DAILY_CONFS.indexOf(a.dailyConf) < 0) throw new Error('Lipseste confluenta barului Daily.');
  }
  if (a.luata !== 'Da' && a.luata !== 'Nu') throw new Error('Lipseste "Luata?".');

  var row = {};
  row[COL.id] = nowSerial;
  row[COL.strat] = strat[0];
  if (strat[1]) row[COL.tf] = strat[1];
  row[COL.tip] = a.tip;
  row[COL.date] = dateSerial(a.date);
  if (!daily) row[COL.time] = timeSerial(a.time);
  if (a.daily) {
    row[COL.daily] = dateSerial(a.daily);
    row[COL.dailyConf] = a.dailyConf;
  }
  // Grilele: o coloana pe nivel, in celula timeframe-urile bifate ("4H, Daily")
  Object.keys(GRIDS).forEach(function (g) {
    var cells = (a.grids && a.grids[g]) || {};
    LEVELS.forEach(function (l) {
      if (cells[l] && cells[l].length) row[GRIDS[g] + ' [' + l + ']'] = cells[l].join(', ');
    });
  });
  row[COL.conf] = a.conf;
  if (a.bars) row[COL.bars] = a.bars;
  row[COL.luata] = a.luata;
  if (a.luata === 'Nu') {
    if (!a.motiv) throw new Error('Lipseste motivul.');
    row[COL.motiv] = a.motiv;
  }
  if (a.luata === 'Da' && a.rreal !== '' && a.rreal != null) row[COL.rreal] = Number(a.rreal);
  if (m3 && a.pivot) row[COL.pivot] = Number(a.pivot);
  // Fib-ul pentru management (KC si Red Line): "Nu exista Fib pentru management"; sau preturile acum, cu time frame-ul;
  // sau "Scriu preturile mai tarziu, in foaie" (preturile raman goale, time frame-ul poate fi dat acum sau mai tarziu)
  if (m3 && a.fibTf && FIB_TFS.indexOf(a.fibTf) < 0) throw new Error('Time frame Fib necunoscut: ' + a.fibTf);
  if (m3 && a.fibNone) {
    row[COL.fibtf] = NO_FIB;
  } else if (m3) {
    if (a.fibTf) row[COL.fibtf] = a.fibTf;
    if (!a.fibLater) {
      var f0 = Number(a.fib0), f1 = Number(a.fib1);
      if (!(f0 > 0) || !(f1 > 0)) throw new Error('Lipsesc preturile Fib (sau "Scriu preturile mai tarziu, in foaie" / "Nu exista Fib pentru management").');
      if (!a.fibTf) throw new Error('Lipseste time frame-ul Fib-ului.');
      if (a.tip === 'Buy' ? f1 <= f0 : f1 >= f0) throw new Error('La ' + a.tip + ' pretul de la 1 trebuie sa fie ' + (a.tip === 'Buy' ? 'peste' : 'sub') + ' cel de la 0.');
      row[COL.fib0] = f0;
      row[COL.fib1] = f1;
    }
  }
  if (a.nota) row[COL.nota] = Number(a.nota);
  if (a.link) row[COL.link] = a.link;
  if (a.obs) row[COL.obs] = a.obs;
  return row;
}

// Acum, ca numar Google Sheets, in fusul orar al tabelului
function nowSerial(tz) {
  var t = Utilities.formatDate(new Date(), tz, 'yyyy-MM-dd HH:mm:ss').split(/[- :]/);
  return Date.UTC(+t[0], +t[1] - 1, +t[2], +t[3], +t[4], +t[5]) / 86400000 + 25569;
}

// Scrie randul. force = false: daca exista deja acelasi semnal, nu scrie si spune pe ce rand e.
function saveEntry(a, force) {
  requireOwner_();
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sh = ss.getSheetByName(SHEET_NAME);
    if (!sh) throw new Error('Nu gasesc foaia "' + SHEET_NAME + '".');
    var lastCol = sh.getLastColumn();
    var head = sh.getRange(1, 1, 1, lastCol).getValues()[0].map(String);
    var row = buildRow(a, nowSerial(ss.getSpreadsheetTimeZone()));

    var missing = Object.keys(row).filter(function (k) { return head.indexOf(k) < 0; });
    if (missing.length) throw new Error('Lipsesc coloanele din foaia de semnale: ' + missing.join('; '));

    var last = sh.getLastRow();
    if (!force && last > 1) {
      var dup = findDuplicate(sh, head, last, row);
      if (dup) return { duplicate: dup };
    }

    var out = head.map(function (k) { return row.hasOwnProperty(k) ? row[k] : ''; });
    var target = last + 1;
    // Formatul de data intai, ca numarul sa treaca de regula "data valida" a coloanei
    Object.keys(FORMATS).forEach(function (k) {
      if (row.hasOwnProperty(k)) sh.getRange(target, head.indexOf(k) + 1).setNumberFormat(FORMATS[k]);
    });
    // La o eroare (ex. regula unei coloane) Google poate lasa scrisa o parte din rand: se goleste
    try {
      sh.getRange(target, 1, 1, out.length).setValues([out]);
    } catch (e) {
      sh.getRange(target, 1, 1, out.length).clearContent();
      throw e;
    }
    return { row: target };
  } finally {
    lock.releaseLock();
  }
}

// Acelasi semnal = aceeasi strategie, time frame, tip, data si ora (la minut)
function findDuplicate(sh, head, last, row) {
  var keys = [COL.strat, COL.tf, COL.tip, COL.date, COL.time];
  var idx = keys.map(function (k) { return head.indexOf(k); });
  // Se compara textul aratat in tabel (dd.mm.yyyy, hh:mm): getValues ar da date mutate de fusul orar
  var data = sh.getRange(2, 1, last - 1, head.length).getDisplayValues();
  var want = keys.map(function (k) { return showValue(k, row.hasOwnProperty(k) ? row[k] : ''); });
  for (var r = 0; r < data.length; r++) {
    var same = keys.every(function (k, i) { return idx[i] < 0 || data[r][idx[i]] === want[i]; });
    if (same) return r + 2;
  }
  return 0;
}

// Valoarea din rand, scrisa cum o arata tabelul (data dd.mm.yyyy, ora hh:mm)
function showValue(k, v) {
  var two = function (n) { return (n < 10 ? '0' : '') + n; };
  if (typeof v === 'number' && (k === COL.date || k === COL.time)) {
    var d = new Date(Math.round((v - 25569) * 86400) * 1000);
    if (k === COL.time) return two(d.getUTCHours()) + ':' + two(d.getUTCMinutes());
    return two(d.getUTCDate()) + '.' + two(d.getUTCMonth() + 1) + '.' + d.getUTCFullYear();
  }
  return String(v);
}

// Pentru proba in Node (in Apps Script "module" nu exista)
if (typeof module !== 'undefined') module.exports = { buildRow: buildRow, showValue: showValue, COL: COL, GRIDS: GRIDS, LEVELS: LEVELS, NO_FIB: NO_FIB };

// ===== Ferestre.js =====
// Ferestrele paginii (in acelasi proiect Apps Script ca pagina de notare, Code.js; se trimite la fel, README.md):
//   getJournalData  - tranzactiile pentru ferestrele Tablou, Tranzactii, Analiza si De completat: din foile de
//                     rezultate (citite dupa NUMELE coloanelor) si din foaia de semnale (legate prin "Id-ul tranzactiei")
//   getEntry        - o tranzactie din foaia de semnale, in forma raspunsurilor paginii (pentru "Modifica tranzactia")
//   updateEntry     - rescrie randul tranzactiei in foaia de semnale (acelasi id); daca s-a schimbat un camp care
//                     intra in calcul (in afara de Fib), pune "Starea tranzactiei" din foaia de rezultate pe
//                     STATE_MODIFIED, ca la urmatoarea completare randul sa fie recalculat de la zero; "Tranzactia a
//                     fost luata in cont real / Prop?" se scrie si in copia din foaia de rezultate
//   setExtraFields  - scrie campurile din fereastra "De completat" (increderea, poza, R-ul din contul real), care nu
//                     intra in calcul
//   saveFilterPreset / deleteFilterPreset - filtrele salvate cu nume ale ferestrelor Tablou, Tranzactii si Analiza
//                     (in proprietatile fisierului, nu in foi; le aduce si getJournalData)
// Fib-ul schimbat (preturile, time frame-ul) il vede singura formula din B11 ("preturile sau time frame-ul Fib
// schimbate, de recalculat"), deci nu pune randul pe STATE_MODIFIED.

var RESULT_SHEETS = ['Rezultate KC si Red Line', 'Rezultate 3PS', 'Rezultate Bull Bear'];
var STATE_COL = 'Starea tranzactiei';
var STATE_MODIFIED = 'modificat, de recalculat';
// campurile din foaia de semnale care intra in calcul (fara Fib, vezi mai sus); functii, nu liste, pentru ca
// Apps Script poate incarca acest fisier inaintea lui Code.js (unde e COL)
function calcKeys() { return [COL.strat, COL.tf, COL.tip, COL.date, COL.time, COL.daily, COL.pivot]; }
function fibKeys() { return [COL.fibtf, COL.fib0, COL.fib1]; }
var MM_R = ': R-uri obtinute';
var MM_CLOSE = ': data inchiderii';
var MM_FORCED = ': R-uri cu inchidere fortata la 15:55 ora New York';
var MM_SECURED = ': data si ora la care SL-ul a ajuns la intrare sau mai bine (tranzactie securizata)';
var MM_CHAIN = ': eligibila in cont (overnight / intraday)';
var MM_NIGHTS = ': nopti cu tranzactia deschisa (swap)';

// ---- partea fara Google (se probeaza si in Node)

// "02.12.2026" -> "2026-12-02"; "" daca nu e o data
function isoDate(text) {
  var m = /^(\d{2})\.(\d{2})\.(\d{4})/.exec(String(text || ''));
  return m ? m[3] + '-' + m[2] + '-' + m[1] : '';
}

// cheia unui id (numar Google Sheets): secundele (id-uri scrise pe cai diferite pot diferi la ultimele
// zecimale, ca in B11); un Date se transforma intai cu sheetSerial
function idKey(v) {
  if (typeof v === 'number') return String(Math.round(v * 86400));
  return String(v);
}

// Un rand din foaia de semnale (textele aratate in tabel, dupa numele coloanelor) -> raspunsurile paginii,
// aceeasi forma ca payload-ul din index.html (inversul lui buildRow)
function rowToPayload(r) {
  var g = function (k) { return String(r[k] == null ? '' : r[k]).trim(); };
  var strat = g(COL.strat), tf = g(COL.tf);
  var conf = g(COL.conf);
  var confSet = conf && conf !== 'Niciuna' ? conf.split(', ') : [];
  var grids = {};
  Object.keys(GRIDS).forEach(function (key) {
    grids[key] = {};
    LEVELS.forEach(function (l) {
      var v = g(GRIDS[key] + ' [' + l + ']');
      if (v) grids[key][l] = v.split(', ');
    });
  });
  var motiv = g(COL.motiv), motivText = '';
  if (motiv.indexOf('Alt motiv: ') === 0) { motivText = motiv.slice(11); motiv = 'Alt motiv'; }
  var fibtf = g(COL.fibtf), f0 = g(COL.fib0), f1 = g(COL.fib1);
  var m3 = strat === 'KC' || strat === 'Red Line';
  return {
    strat: strat === '3PS' ? '3PS ' + tf : strat,
    tip: g(COL.tip),
    date: isoDate(g(COL.date)),
    time: g(COL.time).slice(0, 5),
    daily: isoDate(g(COL.daily)),
    dailyConf: g(COL.dailyConf),
    // gol = nu stim daca a verificat confluentele (randuri vechi): pagina cere alegerea
    confDa: conf === '' ? '' : (conf === 'Niciuna' ? 'Nu' : 'Da'),
    confList: confSet,
    bars: g(COL.bars) ? g(COL.bars).split(', ') : [],
    grids: grids,
    luata: g(COL.luata),
    motiv: motiv,
    motivText: motivText,
    rreal: g(COL.rreal),
    pivot: g(COL.pivot),
    fibDa: !m3 ? '' : (fibtf === NO_FIB ? 'Nu' : (fibtf || f0 || f1 ? 'Da' : '')),
    fibTf: fibtf === NO_FIB ? '' : fibtf,
    fibLater: m3 && fibtf !== NO_FIB && !f0 && !f1 && !!fibtf,
    fib0: f0.replace(/,/g, ''),
    fib1: f1.replace(/,/g, ''),
    nota: g(COL.nota),
    link: g(COL.link),
    obs: g(COL.obs)
  };
}

// Doua valori din foaie, la fel? (numerele comparate ca numere, restul ca text)
function sameValue(a, b) {
  var na = typeof a === 'number' || (a !== '' && a != null && !isNaN(Number(a)));
  var nb = typeof b === 'number' || (b !== '' && b != null && !isNaN(Number(b)));
  if (na && nb) return Math.abs(Number(a) - Number(b)) < 1e-7;
  return String(a == null ? '' : a) === String(b == null ? '' : b);
}

// Ce s-a schimbat intre randul vechi si cel nou (obiecte {nume coloana: valoare}): {calc, fib}
function changedKinds(oldRow, newRow) {
  var diff = function (keys) {
    return keys.some(function (k) {
      var o = oldRow[k], n = newRow.hasOwnProperty(k) ? newRow[k] : '';
      // o data / o ora citita din foaie e Date in Apps Script: o comparam ca numar Google Sheets
      if (o instanceof Date) o = sheetSerial(o);
      return !sameValue(o == null ? '' : o, n);
    });
  };
  return { calc: diff(calcKeys()), fib: diff(fibKeys()) };
}

// Date (din getValues, in fusul orar al scriptului) -> numar Google Sheets
var SHEET_TZ = null;
function sheetSerial(d) {
  if (SHEET_TZ && typeof Utilities !== 'undefined') {
    var t = Utilities.formatDate(d, SHEET_TZ, 'yyyy-MM-dd HH:mm:ss').split(/[- :]/);
    return Date.UTC(+t[0], +t[1] - 1, +t[2], +t[3], +t[4], +t[5]) / 86400000 + 25569;
  }
  return d.getTime() / 86400000 + 25569;
}

// Grilele confluentelor dintr-un rand al foii de semnale (texte): {fib: {"0.618": "4H, Daily"}, inchis: {...}, inchis3: {...}}
// (doar nivelurile bifate); sig null -> {}
function gridsOf(sig) {
  var out = {};
  if (!sig) return out;
  Object.keys(GRIDS).forEach(function (key) {
    LEVELS.forEach(function (l) {
      var v = String(sig[GRIDS[key] + ' [' + l + ']'] == null ? '' : sig[GRIDS[key] + ' [' + l + ']']).trim();
      if (v) (out[key] = out[key] || {})[l] = v;
    });
  });
  return out;
}

// Numar sau text din celula: numerele raman numere
function cellValue(v, shown) {
  if (typeof v === 'number') return v;
  return shown == null ? String(v) : String(shown);
}

// Un rand din foaia de rezultate -> tranzactia pentru ferestre. head = numele coloanelor, vals = getValues,
// shown = getDisplayValues, sig = randul din foaia de semnale (obiect dupa numele coloanelor, texte) sau null
function tradeFromRow(sheet, head, vals, shown, sig) {
  var at = function (name) { return head.indexOf(name); };
  var val = function (name) { var i = at(name); return i < 0 ? '' : cellValue(vals[i], shown[i]); };
  var txt = function (name) { var i = at(name); return i < 0 ? '' : String(shown[i]); };
  var starts = function (prefix) {
    for (var i = 0; i < head.length; i++) if (String(head[i]).indexOf(prefix) === 0) return cellValue(vals[i], shown[i]);
    return '';
  };
  var strat;
  if (sheet === RESULT_SHEETS[0]) strat = txt('Strategie');
  else if (sheet === RESULT_SHEETS[1]) strat = '3PS ' + txt('Time frame semnal 3PS');
  else strat = 'Bull Bear';
  var d = vals[at('Data barului de semnal')];
  var day = typeof d === 'number' ? d : (d instanceof Date ? sheetSerial(d) : NaN);
  // fiecare money management: [nume, R, data inchiderii, R cu inchidere fortata, securizata la, eligibila in cont, nopti]
  var mm = [];
  head.forEach(function (h, i) {
    h = String(h);
    if (h.slice(-MM_R.length) !== MM_R) return;
    var name = h.slice(0, -MM_R.length);
    mm.push([name, cellValue(vals[i], shown[i]), txt(name + MM_CLOSE), val(name + MM_FORCED), txt(name + MM_SECURED), txt(name + MM_CHAIN),
      val(name + MM_NIGHTS)]);
  });
  var s = function (k) { return sig ? String(sig[k] == null ? '' : sig[k]) : ''; };
  return {
    id: txt('Id-ul tranzactiei'), sheet: sheet, s: strat, tip: txt('Tip intrare'),
    data: txt('Data barului de semnal'), ora: txt('Ora barului de semnal'),
    zi: isNaN(day) ? 0 : weekday2(day),
    st: txt(STATE_COL), luata: txt('Tranzactia a fost luata in cont real / Prop?'),
    motiv: s(COL.motiv), rreal: s(COL.rreal), conf: s(COL.conf), incredere: s(COL.nota), link: s(COL.link),
    obs: s(COL.obs), inSignals: !!sig, grids: gridsOf(sig), bars: s(COL.bars),
    intrare: txt('Pretul de intrare'), sl: txt('SL pe barul de semnal'),
    risc: txt('Puncte de risc pe barul de semnal (cu buffere si spread)'),
    umplut: txt('Tranzactia s-a deschis la'),
    maxp: val('Cel mai mare profit atins inainte de SL pe barul de semnal'),
    fortat: txt('Data si ora inchiderii fortate (15:55 ora New York)') + (txt('Pretul la inchiderea fortata (15:55 ora New York)') ? ', ' + txt('Pretul la inchiderea fortata (15:55 ora New York)') : ''),
    pivot: starts('A existat pivot standard'), slp: starts('SL cu pivot standard'),
    fibtf: s(COL.fibtf) || txt('Time frame-ul pe care e tras Fib-ul pentru management'),
    fib0: s(COL.fib0), fib1: s(COL.fib1),
    mm: mm
  };
}

// ---- partea cu Google

function signalSheet_() {
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEET_NAME);
  if (!sh) throw new Error('Nu gasesc foaia "' + SHEET_NAME + '".');
  return sh;
}

// Foaia de semnale: {head, rows: [{nume coloana: text aratat}], vals, keys (cheia id-ului pe fiecare rand)}
function readSignals_() {
  var sh = signalSheet_();
  var last = sh.getLastRow(), lastCol = sh.getLastColumn();
  var head = sh.getRange(1, 1, 1, lastCol).getValues()[0].map(String);
  if (last < 2) return { sh: sh, head: head, rows: [], vals: [], keys: [] };
  var rng = sh.getRange(2, 1, last - 1, lastCol);
  var vals = rng.getValues(), shown = rng.getDisplayValues();
  var rows = shown.map(function (r) { var o = {}; head.forEach(function (h, i) { o[h] = r[i]; }); return o; });
  var keys = vals.map(function (r) { return r[0] === '' ? '' : idKey(r[0] instanceof Date ? sheetSerial(r[0]) : r[0]); });
  return { sh: sh, head: head, rows: rows, vals: vals, keys: keys };
}

function getJournalData() {
  requireOwner_();
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  SHEET_TZ = ss.getSpreadsheetTimeZone();
  var sig = readSignals_();
  var byKey = {};
  sig.keys.forEach(function (k, i) { if (k) byKey[k] = sig.rows[i]; });
  var trades = [], seen = {};
  RESULT_SHEETS.forEach(function (name) {
    var sh = ss.getSheetByName(name);
    if (!sh || sh.getLastRow() < 2) return;
    var lastCol = sh.getLastColumn();
    var head = sh.getRange(1, 1, 1, lastCol).getValues()[0].map(String);
    var rng = sh.getRange(2, 1, sh.getLastRow() - 1, lastCol);
    var vals = rng.getValues(), shown = rng.getDisplayValues();
    vals.forEach(function (v, i) {
      if (v[0] === '') return;
      var k = idKey(v[0] instanceof Date ? sheetSerial(v[0]) : v[0]);
      seen[k] = true;
      trades.push(tradeFromRow(name, head, v, shown[i], byKey[k] || null));
    });
  });
  // semnalele fara rezultate inca (noi): apar in Tranzactii si in De completat, fara money management
  sig.keys.forEach(function (k, i) {
    if (!k || seen[k]) return;
    var r = sig.rows[i];
    trades.push({ id: r[COL.id], sheet: '', s: r[COL.strat] === '3PS' ? '3PS ' + r[COL.tf] : r[COL.strat], tip: r[COL.tip],
      data: r[COL.date], ora: r[COL.time], zi: 0, st: 'nou, fara rezultate inca', luata: r[COL.luata], motiv: r[COL.motiv],
      rreal: r[COL.rreal], conf: r[COL.conf], incredere: r[COL.nota], link: r[COL.link], obs: r[COL.obs], inSignals: true,
      grids: gridsOf(r), bars: r[COL.bars] || '',
      fibtf: r[COL.fibtf], fib0: r[COL.fib0], fib1: r[COL.fib1], mm: [] });
  });
  var set = ss.getSheetByName(SETTINGS_NAME);
  return { trades: trades, file: ss.getName(), last: set ? set.getRange('B16').getDisplayValue() : '', presets: getFilterPresets() };
}

// Randul (de la 1) al tranzactiei in foaia de semnale, dupa id; 0 daca nu e
function findSignalRow_(sig, id) {
  var want = idKeyFromText_(id);
  for (var i = 0; i < sig.keys.length; i++) if (sig.keys[i] === want) return i + 2;
  return 0;
}

// "02.12.2026 17:52:50" (cum arata id-ul in tabel) -> cheia id-ului
function idKeyFromText_(text) {
  var m = /^(\d{2})\.(\d{2})\.(\d{4}) (\d{1,2}):(\d{2}):(\d{2})$/.exec(String(text).trim());
  if (!m) return String(text);
  return String(Math.round(Date.UTC(+m[3], +m[2] - 1, +m[1], +m[4], +m[5], +m[6]) / 1000 + 25569 * 86400));
}

function getEntry(id) {
  requireOwner_();
  SHEET_TZ = SpreadsheetApp.getActiveSpreadsheet().getSpreadsheetTimeZone();
  var sig = readSignals_();
  var r = findSignalRow_(sig, id);
  if (!r) throw new Error('Tranzactia ' + id + ' nu mai e in foaia de semnale.');
  var p = rowToPayload(sig.rows[r - 2]);
  p.id = id;
  p.row = r;
  return p;
}

// Randul tranzactiei intr-o foaie de rezultate: {sh, row, head} sau null
function findResultRow_(id) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var want = idKeyFromText_(id);
  for (var s = 0; s < RESULT_SHEETS.length; s++) {
    var sh = ss.getSheetByName(RESULT_SHEETS[s]);
    if (!sh || sh.getLastRow() < 2) continue;
    var col = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues();
    for (var i = 0; i < col.length; i++) {
      var v = col[i][0];
      if (v !== '' && idKey(v instanceof Date ? sheetSerial(v) : v) === want) {
        return { sh: sh, row: i + 2, head: sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(String) };
      }
    }
  }
  return null;
}

function updateEntry(id, a) {
  requireOwner_();
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    SHEET_TZ = ss.getSpreadsheetTimeZone();
    var sig = readSignals_();
    var target = findSignalRow_(sig, id);
    if (!target) throw new Error('Tranzactia ' + id + ' nu mai e in foaia de semnale.');
    var oldVals = sig.vals[target - 2];
    var oldRow = {};
    sig.head.forEach(function (h, i) { oldRow[h] = oldVals[i]; });
    var idValue = oldVals[0] instanceof Date ? sheetSerial(oldVals[0]) : oldVals[0];
    var row = buildRow(a, idValue);
    var missing = Object.keys(row).filter(function (k) { return sig.head.indexOf(k) < 0; });
    if (missing.length) throw new Error('Lipsesc coloanele din foaia de semnale: ' + missing.join('; '));
    var kinds = changedKinds(oldRow, row);
    var out = sig.head.map(function (k) { return row.hasOwnProperty(k) ? row[k] : ''; });
    var sh = sig.sh;
    Object.keys(FORMATS).forEach(function (k) {
      if (row.hasOwnProperty(k)) sh.getRange(target, sig.head.indexOf(k) + 1).setNumberFormat(FORMATS[k]);
    });
    // La o eroare (ex. regula unei coloane) se pune la loc randul vechi
    try {
      sh.getRange(target, 1, 1, out.length).setValues([out]);
    } catch (e) {
      sh.getRange(target, 1, 1, oldVals.length).setValues([oldVals]);
      throw e;
    }
    var res = findResultRow_(id);
    if (res) {
      var li = res.head.indexOf(COL.luata), si = res.head.indexOf(STATE_COL);
      if (li >= 0) res.sh.getRange(res.row, li + 1).setValue(row[COL.luata]);
      if (kinds.calc && si >= 0) res.sh.getRange(res.row, si + 1).setValue(STATE_MODIFIED);
    }
    return { row: target, recalc: !!(res && kinds.calc), fib: !!(res && kinds.fib && !kinds.calc), hasResults: !!res };
  } finally {
    lock.releaseLock();
  }
}

// Campurile din "De completat": {nota, link, rreal} (doar cele date)
function setExtraFields(id, f) {
  requireOwner_();
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    SHEET_TZ = SpreadsheetApp.getActiveSpreadsheet().getSpreadsheetTimeZone();
    var sig = readSignals_();
    var target = findSignalRow_(sig, id);
    if (!target) throw new Error('Tranzactia ' + id + ' nu mai e in foaia de semnale.');
    var put = function (col, v) {
      var i = sig.head.indexOf(col);
      if (i < 0) throw new Error('Lipseste coloana "' + col + '" din foaia de semnale.');
      sig.sh.getRange(target, i + 1).setValue(v);
    };
    if (f.nota) {
      if (!/^[1-5]$/.test(String(f.nota))) throw new Error('Increderea e de la 1 la 5.');
      put(COL.nota, Number(f.nota));
    }
    if (f.link) put(COL.link, String(f.link).trim());
    if (f.rreal !== undefined && f.rreal !== '') {
      if (isNaN(Number(f.rreal))) throw new Error('R-ul din contul real trebuie sa fie un numar.');
      put(COL.rreal, Number(f.rreal));
    }
    return { row: target };
  } finally {
    lock.releaseLock();
  }
}

// Filtrele salvate: un obiect {nume: filtre} (filtrele, cum le da pagina) in proprietatile fisierului Google; se
// vad la fel pe telefon si pe calculator. Un nume care exista deja se inlocuieste.
var PRESETS_KEY = 'filtreSalvate';
function getFilterPresets() {
  requireOwner_();
  var s = PropertiesService.getDocumentProperties().getProperty(PRESETS_KEY);
  return s ? JSON.parse(s) : {};
}
function changePresets_(fn) {
  requireOwner_();
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var all = getFilterPresets();
    fn(all);
    PropertiesService.getDocumentProperties().setProperty(PRESETS_KEY, JSON.stringify(all));
    return all;
  } finally {
    lock.releaseLock();
  }
}
function saveFilterPreset(name, filters) {
  name = String(name || '').trim();
  if (!name) throw new Error('Scrie un nume pentru filtre.');
  if (name.length > 60) throw new Error('Numele e prea lung (cel mult 60 de litere).');
  return changePresets_(function (all) { all[name] = filters; });
}
function deleteFilterPreset(name) {
  return changePresets_(function (all) { delete all[name]; });
}

if (typeof module !== 'undefined') module.exports = { gridsOf: gridsOf, rowToPayload: rowToPayload, changedKinds: changedKinds, tradeFromRow: tradeFromRow, idKeyFromText_: idKeyFromText_, idKey: idKey, isoDate: isoDate };

// ===== Rezumat.js =====
// "Rezumat rezultate" scris ca numere, fara formule (fisierul trebuie sa mearga si la zeci de mii de tranzactii).
// Sta in acelasi proiect Apps Script ca pagina de notare (Code.js) si se trimite la fel (README.md).
//
// Cand se pune la zi:
//   - cand se schimba un filtru (B4:B13 din "Rezumat rezultate") sau ceva de mana intr-o foaie de rezultate
//     (declansatorul instalat onSummaryEdit; un declansator simplu ar avea doar 30 de secunde);
//   - dupa o completare: Claude scrie ora completarii in "Setari si informatii utile" B16 (eligibilitate.py), iar la
//     fiecare 5 minute checkSummaryStamp vede ca s-a schimbat (Google nu porneste nimic la o scriere prin API);
//   - din meniul "Jurnal" al tabelului ("Pune la zi rezumatul acum").
// Declansatorii se pun singuri cand se deschide pagina de notare si lipsesc (doGet din Code.js) sau din meniul "Jurnal"
// ("Porneste punerea la zi automata a rezumatului"); prima data Google cere acordul.
//
// Tabelele: in coloana A a foii, titlul ("KC si Red Line (3 min)", ...), capul, apoi cate un rand pe money
// management cu numele lui (le scrie asezare.py). Programul cauta coloanele in foile de rezultate dupa NUME
// (numele variantei + ": R-uri obtinute" ...), nu dupa loc. Un nume negasit se scrie in rand ("Nu gasesc ...").
// Regulile sunt cele ale formulelor de dinainte (asezare.py, 02.12.2026).

var SUMMARY_SHEET = 'Rezumat rezultate';
var STAMP_CELL = 'B16';
var SUMMARY_STATUS_CELL = 'A14';
var R_PART = ': R-uri obtinute';
var NIGHTS_PART = ': nopti cu tranzactia deschisa (swap)';
var FORCED_PART = ': R-uri cu inchidere fortata la 15:55 ora New York';
var CHAIN_PART = ': eligibila in cont (overnight / intraday)';
// filtrul B13 si valorile din coloanele "eligibila in cont" (aceleasi ca in asezare.py si eligibilitate.py)
var CHAIN_ALL = 'Toate tranzactiile';
var CHAIN_NIGHT = 'Cont overnight';
var CHAIN_PROP = 'Cont intraday (inchidere fortata la 15:55 ora New York)';
var CH_BOTH = 'Ambele', CH_NIGHT = 'Overnight', CH_PROP = 'Intraday';
var DAYS = ['luni', 'marti', 'miercuri', 'joi', 'vineri'];
var SUMMARY_TABLES = {
  'KC si Red Line (3 min)': { sheet: 'Rezultate KC si Red Line', kind: 'a', group: 'Strategie' },
  '3PS (1H, 4H)': { sheet: 'Rezultate 3PS', kind: 'b', group: 'Time frame semnal 3PS' },
  'Bull Bear (Daily)': { sheet: 'Rezultate Bull Bear', kind: 'c', group: '' }
};
var FIX = {
  date: 'Data barului de semnal',
  time: 'Ora barului de semnal',
  luata: 'Tranzactia a fost luata in cont real / Prop?',
  fibtf: 'Time frame-ul pe care e tras Fib-ul pentru management'
};

// ---- partea de calcul (fara Google; se probeaza si in Node)

function lc(x) { return String(x == null ? '' : x).toLowerCase(); }
function isNum(x) { return typeof x === 'number' && !isNaN(x); }
function isAll(x) { return lc(x) === 'toate'; }

// Ziua saptamanii ca WEEKDAY(d,2): luni = 1 ... duminica = 7 (d = numarul zilei din Google Sheets)
function weekday2(d) {
  var w = new Date(Math.round((Math.floor(d) - 25569) * 86400000)).getUTCDay();
  return w === 0 ? 7 : w;
}

// f = filtrele: {strat, tf, luata, zi, from, to, dateFrom, dateTo, fibtf, chain}
// row = {d, o, g, t, l} (data si ora ca numere Google Sheets; o poate lipsi)
function rowPasses(row, f, kind) {
  if (!isNum(row.d)) return false;
  if (kind === 'a' && !isAll(f.strat) && lc(row.g) !== lc(f.strat)) return false;
  if (kind === 'b' && !isAll(f.tf) && lc(row.g) !== lc(f.tf)) return false;
  if (!isAll(f.luata) && lc(row.l) !== lc(f.luata)) return false;
  if (!isAll(f.zi)) {
    var zi = DAYS.indexOf(lc(f.zi)) + 1;
    if (weekday2(row.d) !== zi) return false;
  }
  if (kind !== 'c') {
    var hour = isNum(row.o) ? Math.floor(row.o * 24 + 1e-9) % 24 : 0;
    if (!(hour >= Number(f.from || 0) && hour <= Number(f.to || 0))) return false;
  }
  if (isNum(f.dateFrom) && !(row.d >= f.dateFrom)) return false;
  if (isNum(f.dateTo) && !(row.d <= f.dateTo)) return false;
  if (kind === 'a' && !isAll(f.fibtf) && lc(row.t) !== lc(f.fibtf)) return false;
  return true;
}

function chainPasses(h, chain) {
  if (lc(chain) === lc(CHAIN_ALL)) return true;
  if (lc(chain) === lc(CHAIN_NIGHT)) return lc(h) === lc(CH_BOTH) || lc(h) === lc(CH_NIGHT);
  return lc(h) === lc(CH_BOTH) || lc(h) === lc(CH_PROP);
}

// Statistica unui money management: rows = [{d, o, ..., v: {r, rf, z, h}}] (r = R-ul, rf = R-ul cu inchidere
// fortata, z = noptile, h = eligibila in cont). Intoarce cele 9 celule: numar, castigatoare %, BE %, pierzatoare %,
// R total, R mediu, cel mai lung sir de pierderi, cea mai mare scadere, inchise in aceeasi zi %.
function variantStats(rows, f, kind, key) {
  var prop = lc(f.chain) === lc(CHAIN_PROP);
  var picked = [];
  var q = 0, same = 0;
  rows.forEach(function (row, i) {
    var v = row.v[key];
    if (!v || !rowPasses(row, f, kind)) return;
    var c = prop ? v.rf : v.r;
    if (!isNum(c) || !chainPasses(v.h, f.chain)) return;
    picked.push({ t: row.d + (isNum(row.o) ? row.o : 0), c: c, i: i });
    if (isNum(v.z)) { q++; if (v.z === 0) same++; }
  });
  var n = picked.length;
  if (!n) return [0, '', '', '', '', '', '', '', ''];
  // in ordinea barului de semnal (la egalitate, ordinea randurilor)
  picked.sort(function (a, b) { return a.t - b.t || a.i - b.i; });
  var win = 0, be = 0, loss = 0, total = 0, streak = 0, longest = 0, cum = 0, peak = 0, dd = 0;
  picked.forEach(function (p) {
    if (p.c > 0) win++; else if (p.c === 0) be++; else loss++;
    total += p.c;
    streak = p.c < 0 ? streak + 1 : 0;
    if (streak > longest) longest = streak;
    cum += p.c;
    if (cum > peak) peak = cum;
    if (peak - cum > dd) dd = peak - cum;
  });
  return [n, win / n, be / n, loss / n, total, total / n, longest, dd, q ? same / q : ''];
}

// "X din Y": la cate intrari (cu filtrele tabelului KC si Red Line) pivotul a fost dincolo de barul de semnal
function pivotCount(rows, f, key) {
  var yes = 0, all = 0;
  rows.forEach(function (row) {
    if (!rowPasses(row, f, 'a')) return;
    var p = lc(row.p && row.p[key]);
    if (p === 'da') { yes++; all++; } else if (p === 'nu') { all++; }
  });
  return yes + ' din ' + all;
}

// ---- partea Google

function serialFromDate(value, tz) {
  var t = Utilities.formatDate(value, tz, 'yyyy-MM-dd HH:mm:ss').split(/[- :]/);
  return Date.UTC(+t[0], +t[1] - 1, +t[2], +t[3], +t[4], +t[5]) / 86400000 + 25569;
}

// "16.11.2026" -> numar; "16:30" -> parte din zi; altfel null
function serialFromShown(text) {
  var s = String(text);
  var m = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(s);
  if (m) return Date.UTC(+m[3], +m[2] - 1, +m[1]) / 86400000 + 25569;
  m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(s);
  if (m) return (+m[1] * 3600 + +m[2] * 60 + +(m[3] || 0)) / 86400;
  return null;
}

function readFilters(sh, tz) {
  var v = sh.getRange('B4:B13').getValues().map(function (r) { return r[0]; });
  var date = function (x) {
    if (x instanceof Date) return Math.floor(serialFromDate(x, tz));
    return isNum(x) ? x : null;
  };
  return { strat: v[0], tf: v[1], luata: v[2], zi: v[3], from: v[4], to: v[5], dateFrom: date(v[6]),
           dateTo: date(v[7]), fibtf: v[8], chain: v[9] };
}

// Randurile unei foi de rezultate, cu valorile money management-urilor cerute (dupa nume)
function readResults(ss, conf, names, pivots) {
  var sh = ss.getSheetByName(conf.sheet);
  if (!sh) throw new Error('Nu gasesc foaia "' + conf.sheet + '".');
  var last = sh.getLastRow(), width = sh.getLastColumn();
  var head = sh.getRange(1, 1, 1, width).getValues()[0].map(String);
  var col = function (name) { return head.indexOf(name); };
  var missing = [];
  var need = function (name) { var i = col(name); if (i < 0) missing.push(name); return i; };
  var cd = need(FIX.date), co = need(FIX.time), cl = need(FIX.luata);
  var cg = conf.group ? need(conf.group) : -1;
  var ct = conf.kind === 'a' ? need(FIX.fibtf) : -1;
  var cols = {};
  names.forEach(function (n) {
    cols[n] = { r: col(n + R_PART), rf: col(n + FORCED_PART), z: col(n + NIGHTS_PART), h: col(n + CHAIN_PART) };
  });
  var pcols = {};
  (pivots || []).forEach(function (p) { pcols[p] = col(p); });
  if (missing.length) throw new Error('Lipsesc coloanele din ' + conf.sheet + ': ' + missing.join('; '));
  var rows = [];
  if (last < 2) return { rows: rows, cols: cols, pcols: pcols };
  var data = sh.getRange(2, 1, last - 1, width).getValues();
  // data si ora dupa cum le arata tabelul (getValues ar da date mutate de fusul orar)
  var dShown = sh.getRange(2, cd + 1, last - 1, 1).getDisplayValues();
  var oShown = sh.getRange(2, co + 1, last - 1, 1).getDisplayValues();
  data.forEach(function (r, i) {
    var row = { d: serialFromShown(dShown[i][0]), o: serialFromShown(oShown[i][0]), l: r[cl],
                g: cg >= 0 ? r[cg] : '', t: ct >= 0 ? r[ct] : '', v: {}, p: {} };
    names.forEach(function (n) {
      var c = cols[n];
      if (c.r < 0) return;
      row.v[n] = { r: r[c.r], rf: c.rf >= 0 ? r[c.rf] : '', z: c.z >= 0 ? r[c.z] : '', h: c.h >= 0 ? r[c.h] : '' };
    });
    Object.keys(pcols).forEach(function (p) { if (pcols[p] >= 0) row.p[p] = r[pcols[p]]; });
    rows.push(row);
  });
  return { rows: rows, cols: cols, pcols: pcols };
}

function updateSummary() {
  var lock = LockService.getDocumentLock();
  lock.waitLock(60000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var tz = ss.getSpreadsheetTimeZone();
    var sh = ss.getSheetByName(SUMMARY_SHEET);
    if (!sh) throw new Error('Nu gasesc foaia "' + SUMMARY_SHEET + '".');
    var f = readFilters(sh, tz);
    var last = sh.getLastRow();
    var colA = sh.getRange(1, 1, last, 1).getValues().map(function (r) { return String(r[0]); });
    var r = 0;
    while (r < colA.length) {
      var conf = SUMMARY_TABLES[colA[r]];
      if (!conf) { r++; continue; }
      // randul titlului, capul, apoi money management-urile pana la un rand gol
      var start = r + 2, names = [], pivots = [], end = start;
      while (end < colA.length && colA[end] !== '') {
        var m = /^Intrari cu (.+) dincolo de barul de semnal$/.exec(colA[end]);
        if (m) pivots.push('A existat ' + m[1] + ' dincolo de barul de semnal?'); else names.push(colA[end]);
        end++;
      }
      var out;
      try {
        var res = readResults(ss, conf, names, pivots);
        out = names.map(function (n) {
          if (res.cols[n].r < 0) return ['Nu gasesc coloana "' + n + R_PART + '"', '', '', '', '', '', '', '', ''];
          return variantStats(res.rows, f, conf.kind, n);
        });
        pivots.forEach(function (p) {
          var line = res.pcols[p] < 0 ? 'Nu gasesc coloana "' + p + '"' : pivotCount(res.rows, f, p);
          out.push([line, '', '', '', '', '', '', '', '']);
        });
      } catch (e) {
        out = names.concat(pivots).map(function () { return [String(e.message), '', '', '', '', '', '', '', '']; });
      }
      if (out.length) sh.getRange(start + 1, 2, out.length, 9).setValues(out);
      r = end;
    }
    var stamp = ss.getSheetByName(SETTINGS_NAME).getRange(STAMP_CELL).getValue();
    PropertiesService.getDocumentProperties().setProperty('summaryStamp', String(stamp));
    sh.getRange(SUMMARY_STATUS_CELL).setValue('Pus la zi: ' + Utilities.formatDate(new Date(), tz, 'dd.MM.yyyy HH:mm:ss'));
  } finally {
    lock.releaseLock();
  }
}

// la fiecare 5 minute: daca s-a facut o completare de la ultima punere la zi
function handleCheckSummaryStamp_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var stamp = String(ss.getSheetByName(SETTINGS_NAME).getRange(STAMP_CELL).getValue());
  if (stamp !== PropertiesService.getDocumentProperties().getProperty('summaryStamp')) updateSummary();
}

// o schimbare de mana: un filtru din rezumat sau o celula dintr-o foaie de rezultate
function handleSummaryEdit_(e) {
  var sh = e.range.getSheet(), name = sh.getName();
  var isFilter = name === SUMMARY_SHEET && e.range.getColumn() <= 2 && e.range.getLastColumn() >= 2 &&
    e.range.getRow() <= 13 && e.range.getLastRow() >= 4;
  var isResults = Object.keys(SUMMARY_TABLES).some(function (k) { return SUMMARY_TABLES[k].sheet === name; });
  if (isFilter || isResults) updateSummary();
}

function startSummaryTriggers() {
  ensureSummaryTriggers();
  updateSummary();
}

// pune declansatorii daca lipsesc
function ensureSummaryTriggers() {
  var have = ScriptApp.getProjectTriggers().map(function (t) { return t.getHandlerFunction(); });
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  if (have.indexOf('onSummaryEdit') < 0) ScriptApp.newTrigger('onSummaryEdit').forSpreadsheet(ss).onEdit().create();
  if (have.indexOf('checkSummaryStamp') < 0) ScriptApp.newTrigger('checkSummaryStamp').timeBased().everyMinutes(5).create();
}

// Pentru proba in Node
if (typeof module !== 'undefined') {
  module.exports = { variantStats: variantStats, pivotCount: pivotCount, rowPasses: rowPasses, weekday2: weekday2,
                     CHAIN_ALL: CHAIN_ALL, CHAIN_NIGHT: CHAIN_NIGHT, CHAIN_PROP: CHAIN_PROP };
}

// SFARSITUL PROGRAMULUI
