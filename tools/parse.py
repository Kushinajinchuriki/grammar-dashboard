import json, re, sys, hashlib

SRC = sys.argv[1]
OUT = sys.argv[2]
md = open(SRC, encoding="utf-8").read()
md = md.replace("ð¡", "💡")
def norm_table_line(l):
    if not l.startswith("|"):
        return l
    l = re.sub(r"<br\s*/?>", "&#10;", l)
    return re.sub(r"(?<!\\)\*", r"\\*", l)


md = re.sub(r"^\[image\d+\]:\s*<data:[^>]*>\s*$", "", md, flags=re.M)      # embedded picture data
md = re.sub(r"!\[[^\]]*\](\[[^\]]*\]|\([^)]*\))", "", md)                 # picture references
md = re.sub(r"^[ \t*_]*$", "", md, flags=re.M)                                    # lines left with only ** after that
lines = [norm_table_line(l) for l in md.split("\n")]

STAR = "\x01"
NL = "\x02"


def unesc(s):
    s = s.replace("\\*", STAR).replace("&#10;", NL)
    for a, b in [("\\\\\\!", "!"), ("\\\\-", "-"), ("\\\\+", "+"), ("\\\\=", "="), ("\\!", "!"),
                 ("\\|", "|"), ("\\[", "["), ("\\]", "]"), ("\\-", "-"), ("\\+", "+"), ("\\=", "="),
                 ("\\.", "."), ("\\_", "_"), ("\\#", "#"), ("\\", "")]:
        s = s.replace(a, b)
    return s


def runs(s):
    """Tokenize an unescaped cell into style runs [(bold, italic, text)]."""
    out, b, i, buf = [], False, False, []
    k = 0
    while k < len(s):
        if s[k] == STAR:
            n = 0
            while k < len(s) and s[k] == STAR:
                n += 1; k += 1
            if buf:
                out.append((b, i, "".join(buf))); buf = []
            while n >= 2:
                b = not b; n -= 2
            if n == 1:
                i = not i
            continue
        buf.append(s[k]); k += 1
    if buf:
        out.append((b, i, "".join(buf)))
    return out


def plain(s):
    s = s.replace(STAR, "").replace(NL, " ")
    s = s.replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", s).strip()


def html_esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rich(s):
    """Cell -> small safe HTML with <b> for bold, newlines -> space."""
    parts = []
    for b, i, t in runs(s):
        t = html_esc(t.replace(NL, " "))
        if b and t.strip():
            parts.append("<b>" + t + "</b>")
        else:
            parts.append(t)
    h = "".join(parts)
    h = re.sub(r"</b>(\s*)<b>", r"\1", h)
    return re.sub(r"\s+", " ", h).strip()


def split_row(line):
    line = line.strip()
    if line.startswith("|"): line = line[1:]
    if line.endswith("|"): line = line[:-1]
    cells, cur, k = [], [], 0
    while k < len(line):
        if line[k] == "\\" and k + 1 < len(line):
            cur.append(line[k:k + 2]); k += 2; continue
        if line[k] == "|":
            cells.append("".join(cur)); cur = []; k += 1; continue
        cur.append(line[k]); k += 1
    cells.append("".join(cur))
    return [unesc(c) for c in cells]


# ---------- block walk ----------
blocks = []  # ("h", level, text) | ("p", text) | ("t", rows)
k = 0
while k < len(lines):
    l = lines[k]
    if l.startswith("|"):
        rows = []
        while k < len(lines) and lines[k].startswith("|"):
            cells = [c.strip() for c in lines[k].strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?|", c) for c in cells):
                rows.append(split_row(lines[k]))
            k += 1
        # drop the empty markdown header row
        if rows and all(not plain(c) for c in rows[0]):
            rows = rows[1:]
        blocks.append(("t", rows))
        continue
    l = re.sub(r"\\([`_{}\[\]()#+\-.!=|>~<])", r"\1", l)
    m = re.match(r"^(#+)\s*(.*)$", l)
    if m:
        blocks.append(("h", len(m.group(1)), m.group(2).strip()))
    elif l.strip():
        blocks.append(("p", l.rstrip()))
    k += 1


def md_inline(t):
    t = html_esc(t)
    t = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", t)
    t = t.replace("*", "")
    t = t.replace("\\!", "!").replace("\\", "")
    return t.strip()


# ---------- structure ----------
GROUPS = []
cur_group = None
cur_topic = None


def new_group(name, en=""):
    global cur_group, cur_topic
    cur_group = {"name": name, "en": en, "topics": []}
    GROUPS.append(cur_group)
    cur_topic = None


def new_topic(title):
    global cur_topic
    cur_topic = {"title": title, "notes": [], "items": []}
    cur_group["topics"].append(cur_topic)
    return cur_topic


def topic():
    if cur_group is None:
        new_group("Notes")
    if cur_topic is None:
        new_topic(cur_group["name"])
    return cur_topic


PRON = {"ich", "du", "er/sie/es", "er/es/sie", "wir", "ihr", "sie/sie", "er / sie / es", "sie / sie", "pronoun", "person"}
CASE_RE = r"(Dat\s*\+\s*Akk|Akk/nil|Nom|Akk|Dat|nil|Modal|Gen)"


def speak_pron(p):
    p = plain(p)
    return re.sub(r"\s*/\s*", ", ", p)


def clean_de(t):
    t = re.sub(r"\([^)]*\)", "", t)
    t = t.replace("…", " ").replace("...", " ").replace("|", "").replace("⚠️", "").replace("⚠", "")
    t = re.sub(r"\s*/\s*", ", ", t)
    t = t.replace("↔", ",").replace("→", ",")
    return re.sub(r"\s+", " ", t).strip(" ,")


def to_en(e):
    e = e.strip()
    if e and not e.lower().startswith("to ") and " " not in e.split("/")[0].strip():
        return "to " + e
    return e


def norm_case(c):
    """'+ D + AKK' -> 'Dat + Akk', '+ NOM' -> 'Nom', 'nil' / 'no object' -> 'no object'."""
    c = c.strip().lstrip("+").strip()
    if not c: return ""
    if re.fullmatch(r"(nil|no object)", c, flags=re.I): return "no object"
    c = re.sub(r"\bNOM\b", "Nom", c); c = re.sub(r"\bAKK\b", "Akk", c)
    c = re.sub(r"\b(DAT|D)\b", "Dat", c); c = re.sub(r"\bGEN\b", "Gen", c)
    c = re.sub(r"\bnil\b", "no object", c)
    return re.sub(r"\s*\+\s*", " + ", c).strip()


def parse_head(cell):
    rs = [(b, i, t.replace(NL, " ")) for b, i, t in runs(cell) if t.strip()]
    if any(i for b, i, t in rs):
        # new style:  sein *to be* + NOM  /  arbeiten *to work* nil  /  wollen *to want* Modal
        en = " ".join(t.strip() for b, i, t in rs if i).strip()
        before, after, seen_i = [], [], False
        for b, i, t in rs:
            if i: seen_i = True
            elif seen_i: after.append(t)
            else: before.append(t)
        name = re.sub(r"\s+", " ", " ".join(before)).replace("⚠️", "").strip()
        rest = re.sub(r"\s+", " ", " ".join(after)).strip()
        hint = ""
        m = re.search(r"\(([^)]*)\)", rest)
        if m:
            hint = m.group(1).strip(); rest = (rest[:m.start()] + rest[m.end():]).strip()
        case = "Modal" if re.fullmatch(r"modal", rest, flags=re.I) else norm_case(rest)
        if hint and re.search(r"[A-Z]{3}|=", hint): hint = "also: " + norm_case(hint)
        return name, en, case, hint
    t = plain(cell)
    en = ""
    m = re.search(r"\(([^)]*)\)", t)
    if m:
        en = m.group(1).strip()
        rest = (t[:m.start()] + " " + t[m.end():]).strip()
    else:
        rest = t
    case = ""
    mc = re.search(r"\s" + CASE_RE + r"\b", " " + rest)
    hint = ""
    if mc:
        case = mc.group(1)
        name = (" " + rest)[:mc.start()].strip()
        hint = (" " + rest)[mc.end():].strip()
    else:
        name = rest
        if m:
            hint = t[m.end():].strip()
            name = t[:m.start()].strip()
    name = name.replace("⚠️", "").strip()
    if case == "nil": case = "no object"
    return name, en, case, hint


def split_form(cell):
    rs = runs(cell)
    s = "".join(t for _, _, t in rs)
    # rebuild with bold flags
    chars = []
    for b, i, t in rs:
        chars += [(c, b) for c in t]
    txt = "".join(c for c, _ in chars)
    if NL in txt:
        cut = txt.index(NL)
        de, en = chars[:cut], txt[cut + 1:]
    elif "(" in txt:
        cut = txt.index("(")
        de, en = chars[:cut], txt[cut:]
    else:
        # "sitze I sit" style: no separator but english after space? keep all as German
        de, en = chars, ""
    # build html for de
    h, open_ = [], False
    for c, b in de:
        if b and not open_ and c.strip(): h.append("<b>"); open_ = True
        if not b and open_: h.append("</b>"); open_ = False
        h.append(html_esc(c))
    if open_: h.append("</b>")
    de_html = re.sub(r"\s+", " ", "".join(h)).strip()
    de_html = re.sub(r"<b>\s*</b>", "", de_html)
    de_html = re.sub(r"\s+</b>", "</b> ", de_html).strip()
    de_txt = re.sub(r"\s+", " ", "".join(c for c, _ in de)).strip()
    en = plain(en)
    hint = ""
    if en.startswith("("):
        d, j = 0, 0
        for j, ch in enumerate(en):
            d += ch == "("; d -= ch == ")"
            if d == 0: break
        en, hint = en[1:j].strip(), en[j + 1:].strip()
    return de_txt, de_html, en, hint


def conj_table(rows):
    head = rows[0]
    body = [r for r in rows[1:] if any(plain(c) for c in r)]
    EXROW = ("beispiel", "beispiele", "example", "examples", "")
    exrows = [r for r in body if plain(r[0]).lower().strip(" :") in EXROW]
    body = [r for r in body if r not in exrows]
    ex_col = None
    for ci, h in enumerate(head):
        if plain(h).lower() == "example": ex_col = ci
    for ci in range(1, len(head)):
        if ci == ex_col or not plain(head[ci]):
            continue
        name, en, case, hint = parse_head(head[ci])
        forms, spk = [], []
        for r in body:
            if ci >= len(r): continue
            p = re.sub(r"\s*\(.*\)$", "", plain(r[0]))
            de_txt, de_html, fen, fh = split_form(r[ci])
            if not de_txt: continue
            forms.append([p, de_html, fen])
            spk.append(speak_pron(p) + " " + clean_de(de_txt))
        if not forms: continue
        name = name.replace("|", "|")
        if name[:1].isupper() and "—" not in name: name = name[0].lower() + name[1:]
        it = {"t": name, "en": en, "case": case}
        sp = [["de", clean_de(name)]]
        if en: sp.append(["en", to_en(en)])
        sp.append(["de", ". ".join(spk) + "."])
        it["sp"] = sp
        it["forms"] = forms
        info = []
        if case: info.append(["Case", case])
        if hint: info.append(["Say it" if not hint.startswith("also:") else "Note", hint])
        if info: it["info"] = info
        exs = [plain(r[ci]) for r in exrows if ci < len(r) and plain(r[ci])]
        if exs: it["ex"] = exs
        topic()["items"].append(it)
    if ex_col is not None:
        exs = [plain(r[ex_col]) for r in body if ex_col < len(r) and plain(r[ex_col])]
        topic()["notes"].append("<b>Examples:</b> " + " · ".join(html_esc(e) for e in exs))


def verb_table(rows):
    for r in rows[1:]:
        if len(r) < 7 or not plain(r[0]): continue
        verb, prat, perf, ex, en, case, notes = [plain(c) for c in r[:7]]
        it = {"t": verb, "en": en, "case": case}
        sp = [["de", clean_de(verb)]]
        if prat: sp.append(["de", clean_de(prat)])
        if perf: sp.append(["de", clean_de(perf)])
        if en: sp.append(["en", en])
        it["sp"] = sp
        info = [["Präteritum", prat], ["Perfekt", perf]]
        if case: info.append(["Case", case])
        if notes: info.append(["Notes", notes])
        it["info"] = info
        if ex: it["ex"] = [ex]
        topic()["items"].append(it)


def prep_table(rows, case_default):
    cur = None
    for r in rows:
        c = [plain(x) for x in r] + [""] * 6
        if not any(c): continue
        if c[0].lower() == "preposition": continue
        m = re.match(r"^(?:[A-Z]\s*[–-]\s*)?(.+)$", c[0])
        is_new = bool(re.match(r"^[A-Z]\s*[–-]\s", c[0])) or (c[0][:1].islower())
        if is_new:
            name = m.group(1).strip()
            if re.match(r"^\w+ \+ \w+$", c[1]):
                cur = {"t": name, "en": c[2], "uses": [], "contr": c[1], "case": c[4] or c[3]}
                if c[3] and c[3] not in ("Dativ", "Akkusativ"): cur["uses"].append([c[2], c[3]])
            else:
                cur = {"t": name, "en": c[1], "uses": [[c[1], c[2]]], "case": c[3] or case_default}
            topic()["items"].append(cur)
        elif cur:
            cur["uses"].append([c[0], c[1]])
    for it in topic()["items"]:
        if "uses" not in it: continue
        uses = [u for u in it.pop("uses") if u[0] or u[1]]
        meanings = []
        for u in uses:
            if u[0] and u[0] not in meanings: meanings.append(u[0])
        it["en"] = " · ".join(meanings) if meanings else it["en"]
        sp = [["de", clean_de(it["t"])]]
        if it.get("contr"):
            sp.append(["de", it["contr"].replace("+", "plus")])
        if it["en"]: sp.append(["en", "; ".join(meanings) or it["en"]])
        it["sp"] = sp
        it["ex"] = [u[1] for u in uses if u[1]]
        it["uses"] = [[u[0], u[1]] for u in uses]
        info = []
        if it.get("contr"): info.append(["Short for", it.pop("contr")])
        if it.get("case"): info.append(["Case", it["case"]])
        it["info"] = info


WECHSEL = {"in", "auf", "über", "unter", "an", "vor", "hinter", "neben", "zwischen"}
CASE_PAT = re.compile(r"^(Akk \+ Dativ|Akk only|Dativ only|no case change)$")


def pairs(cell):
    rs = [(b, i, t.replace(NL, " ")) for b, i, t in runs(cell)]
    out, de = [], None
    for b, i, t in rs:
        t = t.strip()
        if not t or set(t) <= set("— -"): continue
        if b:
            de = t
        elif i and de is not None:
            out.append([de, t]); de = None
        elif de is None:
            out.append([t, ""])
    if de: out.append([de, ""])
    return out


def usage(cell):
    rs = [(b, i, t.replace(NL, " ")) for b, i, t in runs(cell)]
    while rs and not rs[0][2].strip(): rs = rs[1:]
    head, desc, case, ex = "", "", "", []
    k = 0
    if rs and rs[0][0]:
        head = rs[0][2].strip(); k = 1
    while k < len(rs) and not rs[k][0] and not rs[k][1]:
        desc += rs[k][2]; k += 1
    while k < len(rs) and not rs[k][2].strip(): k += 1
    if k < len(rs) and rs[k][0] and CASE_PAT.match(rs[k][2].strip()):
        case = rs[k][2].strip(); k += 1
    exs = "".join(t for _, _, t in rs[k:])
    return head, desc.strip(), case, re.sub(r"\s+", " ", exs).strip()


def wechsel_table(rows):
    global cur_topic
    for r in rows[1:]:
        c0 = plain(r[0]) if r else ""
        if c0.lower() in WECHSEL:
            new_topic(c0.capitalize() + " (Wechselpräposition)")
            cur_topic["prep"] = c0.lower()
            r = r[1:]
        elif c0 == "" and len(r) > 1 and plain(r[1]).startswith("•"):
            topic()["notes"] += ["• " + rich(x).strip("• ") for x in re.split(r"•", r[1]) if plain(x)]
            continue
        elif c0.startswith("•"):
            topic()["notes"] += ["• " + rich(x).strip("• ") for x in re.split(r"•", r[0]) if plain(x)]
            continue
        elif c0 == "":
            r = r[1:]
        elif len(r) > 1 and "+" in plain(r[1]) and len(c0.split()) == 1:
            it = {"t": c0, "en": plain(r[2]), "case": plain(r[4]) if len(r) > 4 else ""}
            it["sp"] = [["de", c0], ["de", plain(r[1]).replace("+", "plus")], ["en", plain(r[2])]]
            it["ex"] = [plain(r[3])]
            it["info"] = [["Short for", plain(r[1])], ["Case", it["case"]]]
            topic()["items"].append(it)
            continue
        if not r or not plain(r[0]): continue
        head, desc, case, ex = usage(r[0])
        akk = pairs(r[1]) if len(r) > 1 else []
        dat = pairs(r[2]) if len(r) > 2 else []
        prep = topic().get("prep", "")
        c3 = plain(r[3]) if len(r) > 3 else ""
        if not re.search(r"Akk|Dat", c3): c3 = ""
        it = {"t": prep + " · " + head if head else prep, "en": head + (" — " + desc if desc else ""), "case": case or c3}
        sp = [["de", prep], ["en", head + (". " + desc if desc else "")]]
        if akk: sp.append(["de", "Wohin? " + ". ".join(clean_de(a[0]) for a in akk) + "."])
        if dat: sp.append(["de", "Wo? " + ". ".join(clean_de(a[0]) for a in dat) + "."])
        it["sp"] = sp
        if ex: it["ex"] = [ex]
        it["pairs"] = {"Akk · Wohin?": akk, "Dativ · Wo?": dat}
        it["info"] = [["Case", it["case"]]] if it["case"] else []
        topic()["items"].append(it)


def simple_rows(rows, mapper):
    for r in rows:
        c = [plain(x) for x in r] + [""] * 6
        if not any(c): continue
        it = mapper(c, r)
        if it: topic()["items"].append(it)


def is_conj(rows):
    if len(rows) < 3: return False
    firsts = [re.sub(r"\s*\(.*\)$", "", plain(r[0])).lower() for r in rows[1:]]
    return sum(f in PRON for f in firsts) >= 4


# ---------- walk ----------
def clean_title(t):
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)          # markdown links -> text
    t = t.replace("[", "").replace("]", "")
    t = plain(t.replace("\\*", "*").replace("\\#", "#").replace("#", ""))
    return t.strip(" :")


def runs_text(cell, want_bold):
    return " ".join(t.replace(NL, " ").strip() for b, i, t in runs(cell) if bool(b) == want_bold and t.strip())


def is_header_row(c):
    return all(c) and all(len(x) <= 32 and not re.search(r"[.!?]$", x) for x in c)


def group_case():
    n = cur_group["name"].lower() if cur_group else ""
    return "Dativ" if "dativ" in n else "Akkusativ" if "akkusativ" in n else "Genitiv" if "genitiv" in n else ""


def pattern_table(rows):
    """Sentence-pattern tables (Satzbau): col0 = PATTERN NAME + formula, col1 = bold German + italic English.
    A row with only an italic title (or ######) starts a new section; a bold-only row is a sub-group."""
    sub = ""
    for r in rows:
        if not r or not plain(r[0]):
            continue
        raw0 = r[0]
        c1 = r[1] if len(r) > 1 else ""
        rs = [(b, i, t.replace(NL, " ")) for b, i, t in runs(raw0) if t.strip()]
        if not plain(c1):
            if "######" in raw0.replace("\\#", "#") or (rs and all(i and not b for b, i, t in rs)):
                new_topic(clean_title(raw0)); sub = ""
            else:
                sub = plain(raw0).strip(" :")
            continue
        text = re.sub(r"\s+", " ", " ".join(t.strip() for b, i, t in rs)).strip()
        words, label = text.split(" "), []
        while words and not re.search(r"[a-zäöüß]", words[0]):
            label.append(words.pop(0))
        label = " ".join(label).strip(" —-")
        formula = " ".join(words)
        de = " ".join(t.replace(NL, " ").strip() for b, i, t in runs(c1)
                      if not i and t.strip() and (b or re.fullmatch(r"[\s/·,;]+", t)))
        en = " ".join(t.replace(NL, " ").strip() for b, i, t in runs(c1) if i and t.strip()).strip(" ·")
        de = re.sub(r"\s+([.?!,])", r"\1", re.sub(r"\s*/\s*", " / ", de)).strip(" ·/")
        en = re.sub(r"\s*·\s*(·\s*)+", " · ", en)
        name = (label[:1] + label[1:].lower()) if label else formula
        name = re.sub(r"\b(aduso|tekamolo)\b", lambda m: m.group(1).upper(), name, flags=re.I)
        it = {"t": name, "en": formula if label else "", "sp": [["de", de]] + ([["en", en]] if en else []),
              "info": ([["Group", sub]] if sub else []) + ([["Example", plain(c1)]] if not de else [])}
        if de: it["ex"] = [de + (" — " + en if en and not en.startswith("was ") else "")]
        if en.startswith("was "): it["info"].append(["Question words", en])
        topic()["items"].append(it)


def generic_table(rows):
    """Any table we don't know: one entry per row. A short header row labels the columns."""
    rows = [r for r in rows if any(plain(c) for c in r)]
    if not rows: return
    width = max(len(r) for r in rows)
    first = [plain(c) for c in rows[0]]
    hdr = None
    if len(rows) > 2 and is_header_row([x for x in first if x] or ["x."]) and len([x for x in first if x]) >= 2:
        hdr, rows = first, rows[1:]
    if width == 1 or all(len([c for c in r if plain(c)]) <= 1 for r in rows):
        for r in rows:
            topic()["notes"].append(rich(r[0]))
        return
    for r in rows:
        c = [plain(x) for x in r] + [""] * width
        if not c[0]: continue
        de, en = c[0], c[1]
        if "→" in de and "→" in en:          # "Du hast ein Auto. → Hast du ein Auto?"
            pass
        if "→" in de:      # "Du hast ein Auto. → Hast du ein Auto?" : read as two sentences
            say_de, say_en = re.sub(r"\s*→\s*", " ", de), re.sub(r"\s*→\s*", " ", en)
        else:
            say_de, say_en = (clean_de(de) if len(de) < 60 else de), en
        it = {"t": de, "en": en, "sp": [["de", say_de], ["en", say_en]]}
        info = []
        for k in range(2, width):
            if c[k]:
                info.append([(hdr[k] if hdr and k < len(hdr) and hdr[k] else "More"), c[k]])
        if info: it["info"] = info
        topic()["items"].append(it)


BOLD_LINE = re.compile(r"^\s*\*\*([^*].*?)\*\*\s*:?\s*$")
SPECIAL_TOPIC_LINES = {"rb - conjugation": "Present · Präteritum · Perfekt"}
KEEP_TOPIC_LINES = {"time related noun": "More prepositions"}

nb = len(blocks)
for bi, blk in enumerate(blocks):
    kind = blk[0]
    if kind == "h":
        lvl, txt = blk[1], clean_title(blk[2])
        if not txt: continue
        if lvl <= 2:
            new_group(txt)
        else:
            new_topic(re.sub(r"^\d+\.\s*", "", txt))
        continue
    if kind == "p":
        txt = blk[1].strip()
        pl = plain(txt.replace("\\*", "*"))
        if not pl: continue
        nxt = blocks[bi + 1] if bi + 1 < nb else None
        low = pl.lower()
        if low in SPECIAL_TOPIC_LINES or any(low.startswith(k) for k in SPECIAL_TOPIC_LINES):
            new_topic(next(v for k, v in SPECIAL_TOPIC_LINES.items() if low.startswith(k))); continue
        if any(low.startswith(k) for k in KEEP_TOPIC_LINES):
            new_topic(next(v for k, v in KEEP_TOPIC_LINES.items() if low.startswith(k)))
            topic()["notes"].append(md_inline(txt.replace("\\*", "*"))); continue
        is_list = bool(re.match(r"^\s*([*+\-•]|\d+[.)])\s+", txt)) and not BOLD_LINE.match(re.sub(r"^\s*[*+\-•]\s+", "", txt))
        if not is_list and (BOLD_LINE.match(txt) or re.match(r"^[A-ZÄÖÜa-zäöü][\w ()\-–,/]{2,60}$", pl)) and nxt and nxt[0] == "t" and len(pl) < 70 \
                and cur_group is not None:
            new_topic(re.sub(r"^\d+\.\s*", "", pl.rstrip(":"))); continue
        topic()["notes"].append(md_inline(txt.replace("\\*", "*")))
        continue
    rows = blk[1]
    if not rows: continue
    h0 = [plain(c) for c in rows[0]] + ["", "", "", "", ""]
    T = topic()
    gname = (cur_group["name"] if cur_group else "").lower()
    if is_conj(rows):
        conj_table(rows)
    elif h0[:2] == ["Verb", "Präteritum (er/sie)"]:
        verb_table(rows)
    elif h0[0] == "Nom" and h0[1].startswith("nominative"):
        T["notes"].append("<b>Case colours:</b> " + " · ".join("<b>%s</b> %s" % (html_esc(plain(r[0])), html_esc(plain(r[1]))) for r in rows))
    elif h0[:2] == ["Verb", "Prefix"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": "", "sp": [["de", c[0]], ["de", c[4]]],
                                             "info": [["Partizip II", c[4]], ["Built as", "%s + %s + %s" % (c[1], c[2], c[3])]]})
    elif ("wechsel" in gname or "wechsel" in T["title"].lower()) and \
            (T.get("prep") or any(plain(r[0]).lower() in WECHSEL for r in rows if r)):
        wechsel_table(rows)
    elif h0[1:3] == ["der (masc.)", "das (neut.)"]:
        simple_rows(rows[1:], lambda c, r: {"t": " · ".join(c[1:5]), "en": c[0] + " articles",
                                             "sp": [["de", ", ".join(x for x in c[1:5] if x and x != "–")], ["en", c[0] + " articles"]],
                                             "info": [["der / das / die / plural", " · ".join(c[1:5])]]})
    elif ("präposition" in gname or "preposition" in gname or "präposition" in T["title"].lower()) and \
            any(re.match(r"^[A-Z]\s*[–-]\s", plain(r[0])) for r in rows):
        prep_table(rows, group_case() or "Dativ")
    elif h0[:3] == ["English", "German", "Dativ"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[1], "en": c[0], "sp": [["de", c[1]], ["en", c[0]]], "info": [["Case", "Dativ"]]})
    elif h0[:2] == ["Singular → gefällt", "Plural → gefallen"] or h0[0].startswith("Singular"):
        simple_rows(rows[1:], lambda c, r: {"t": c[0] + "  /  " + c[1], "en": "singular → gefällt · plural → gefallen",
                                             "sp": [["de", c[0] + " " + c[1]]], "info": [["Singular", c[0]], ["Plural", c[1]]]})
    elif len(rows) == 1 and len([c for c in rows[0] if plain(c)]) <= 1:
        T["notes"].append(rich(rows[0][0]))
    elif h0[:2] == ["Grundform", "Komparativ"] or (h0[1] == "Komparativ"):
        grp = [""]
        def adj(c, r):
            if c[0] and not c[1] and not c[2]:
                grp[0] = c[0]; return None
            if c[0].startswith("+ Grundform") or c[0] == "Grundform": return None
            return {"t": c[0], "en": c[3], "sp": [["de", clean_de(c[0])], ["de", clean_de(c[1])], ["de", clean_de(c[2])], ["en", c[3]]],
                    "info": [["Komparativ", c[1]], ["Superlativ", c[2]], ["Rule", grp[0]]]}
        simple_rows(rows, adj)
    elif h0[0] == "Level":
        simple_rows(rows[1:], lambda c, r: {"t": c[2], "en": c[1], "sp": [["en", c[1].split("→")[-1].strip()], ["de", c[3]]],
                                             "ex": [c[3]], "info": [["Level", c[0]]]})
    elif h0[:2] == ["Opposites", "Comparative"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": c[2], "sp": [["de", clean_de(c[0])], ["de", clean_de(c[1])], ["en", c[2].replace("↔", ",")]],
                                             "info": [["Comparative", c[1]]]})
    elif h0[0] == "Group" and "verb" in h0[1].lower():
        simple_rows(rows[1:], lambda c, r: {"t": c[2], "en": c[0] + ": " + c[1],
                                             "sp": [["de", clean_de(c[2])], ["en", c[1]]], "ex": [c[3]], "info": [["Group", c[0]]]})
    elif h0[:4] == ["Meaning", "German", "English", "Order"]:
        orders = {"A": "position 0: nothing changes", "B": "verb to the end", "C": "position 1: verb straight after (inversion)"}
        simple_rows(rows[1:], lambda c, r: {"t": c[1], "en": c[2], "sp": [["de", clean_de(c[1])], ["en", c[2]]], "ex": [c[4]],
                                             "info": [["Meaning", c[0]], ["Word order", (c[3] + " · " + orders[c[3]]) if c[3] in orders else c[3]]]})
    elif h0[:3] == ["German", "English meaning", "Grammar clue"]:
        mode = ["list"]
        def conj(c, r):
            if c[0] == "German": return None
            if c[0] == "Word":
                mode[0] = "aduso"; new_topic("ADUSO: aber, denn, und, sondern, oder"); return None
            if mode[0] == "list":
                return {"t": c[0], "en": c[1], "sp": [["de", c[0]], ["en", c[1]]], "info": [["Grammar clue", c[2]]]}
            return {"t": c[0].lower(), "en": c[1], "sp": [["de", c[0].lower()], ["en", c[1]]], "ex": [c[2]], "info": [["Position", "position 0: the verb stays in 2nd place"]]}
        for r in rows:
            c = [plain(x) for x in r] + [""] * 4
            it = conj(c, r)
            if it: topic()["items"].append(it)
    elif h0[:3] == ["Meaning", "Connectors", "English"]:
        def conn(c, r):
            if c[0] == "Meaning": return None
            words = [w.strip() for w in c[1].split(",") if "=" not in w and w.strip()]
            extra = [w.strip() for w in c[1].split(",") if "=" in w]
            return {"t": ", ".join(words), "en": c[0] + " — " + c[2], "sp": [["de", ", ".join(words).lower()], ["en", c[0] + ": " + c[2]]],
                    "info": [["Use", c[0]]] + ([["Tip", " · ".join(extra)]] if extra else [])}
        simple_rows(rows, conn)
    elif h0[:3] == ["Pattern", "Meaning", "Example"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": c[1], "sp": [["de", clean_de(c[0])], ["en", c[1].replace("…", ",")]], "ex": [c[2]]})
    elif h0[:2] == ["Words", "Difference"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": "", "sp": [["de", clean_de(c[0])]], "info": [["Difference", c[1]]]})
    elif any("######" in (r[0] if r else "").replace("\\#", "#") for r in rows) or \
            ("satzbau" in gname and len(rows[0]) == 2 and any(re.match(r"^[A-ZÄÖÜ/ —+\-]{6,}\s", plain(r[0])) for r in rows)):
        pattern_table(rows)
    else:
        generic_table(rows)

# ---------- finalise ----------
def item_kind(it):
    return "c" if "forms" in it else "w" if "pairs" in it else "u" if "uses" in it else "x"


for g in GROUPS:
    g["topics"] = [t for t in g["topics"] if t["items"] or t["notes"]]
    for t in g["topics"]:
        t["notes"] = [re.sub(r"([a-zäöüß][.!?])([A-ZÄÖÜ])", r"\1 \2", n) for n in t["notes"] if n.strip() not in ("Tips", "")]
        for it in t["items"]:
            it["t"] = it["t"].strip()
            it.setdefault("en", "")
            it["sp"] = [[l, s.strip()] for l, s in it.get("sp", []) if s and s.strip()]
            if "info" in it:
                it["info"] = [[a, b] for a, b in it["info"] if b and b.strip()]
            if "ex" in it:
                it["ex"] = [re.sub(r"([a-zäöüß][.!?])([A-ZÄÖÜ])", r"\1 \2", e) for e in it["ex"] if e and e.strip()]
GROUPS = [g for g in GROUPS if g["topics"]]

# Stable ids: they depend on the entry itself, not on the heading it sits under,
# so renaming or moving a heading in the doc keeps the learner's progress.
seen = {}
for g in GROUPS:
    for t in g["topics"]:
        for it in t["items"]:
            key = item_kind(it) + "|" + it["t"].lower() + "|" + it["en"].lower()
            base = "e" + hashlib.md5(key.encode()).hexdigest()[:9]
            n = seen.get(base, 0); seen[base] = n + 1
            it["id"] = base + ("-%d" % n if n else "")

import datetime
total = sum(len(t["items"]) for g in GROUPS for t in g["topics"])
prev = None
try:
    prev = json.load(open(OUT, encoding="utf-8"))
    prev_total = sum(len(t["items"]) for g in (prev["groups"] if isinstance(prev, dict) else prev) for t in g["topics"])
except Exception:
    prev_total = 0
if total < 20 or (prev_total and total < prev_total * 0.6):
    sys.exit("Refusing to overwrite data.json: only %d entries parsed (was %d). Is the doc still shared by link?" % (total, prev_total))

# Map ids from earlier versions to today's, so saved piles follow their entries.
by_t = {}
for g in GROUPS:
    for t in g["topics"]:
        for it in t["items"]:
            by_t.setdefault((it["t"].lower(), it["en"].lower()), it["id"])
            by_t.setdefault((it["t"].lower(), None), it["id"])
alias = {}
olds = [prev] + [json.load(open(p, encoding="utf-8")) for p in sys.argv[3:]]
for old in olds:
    if not old: continue
    if isinstance(old, dict):
        for a, b in (old.get("alias") or {}).items():
            alias[a] = b
    for g in (old["groups"] if isinstance(old, dict) else old):
        for t in g["topics"]:
            for it in t["items"]:
                new = by_t.get((it["t"].lower(), it.get("en", "").lower())) or by_t.get((it["t"].lower(), None))
                if new and new != it["id"]:
                    alias[it["id"]] = new
live = {it["id"] for g in GROUPS for t in g["topics"] for it in t["items"]}
for a in list(alias):
    b = alias[a]
    hops = 0
    while b in alias and b not in live and hops < 10:
        b = alias[b]; hops += 1
    if b in live and a not in live: alias[a] = b
    else: del alias[a]

json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"), "groups": GROUPS, "alias": alias},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
for g in GROUPS:
    print("##", g["name"])
    for t in g["topics"]:
        print("   ", t["title"], "|", len(t["items"]), "items |", len(t["notes"]), "notes")
print("TOTAL", total, "aliases", len(alias))
