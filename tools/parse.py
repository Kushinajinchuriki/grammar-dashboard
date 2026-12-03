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
            if not re.match(r"^\|\s*:-:", lines[k]):
                rows.append(split_row(lines[k]))
            k += 1
        # drop the empty markdown header row
        if rows and all(not plain(c) for c in rows[0]):
            rows = rows[1:]
        blocks.append(("t", rows))
        continue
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


def parse_head(cell):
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
        if hint: info.append(["Say it", hint])
        if info: it["info"] = info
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
skip_until_table = False
for bi, blk in enumerate(blocks):
    kind = blk[0]
    if kind == "h":
        lvl, txt = blk[1], plain(blk[2].replace("*", ""))
        if not txt: continue
        if txt.startswith("Verb Conjugations"):
            new_group("Verb conjugations", "Konjugation"); continue
        if txt == "German verbs":
            new_group("Verb lists", "Verben"); new_topic("How to read the verb lists"); continue
        if txt == "Preposition":
            new_group("Prepositions", "Präpositionen"); continue
        if txt == "Wechselpräpositionen":
            new_group("Wechselpräpositionen", "two-way prepositions"); new_topic("Wechselpräpositionen: overview"); continue
        if txt.startswith("Adjektive"):
            new_group("Adjectives", "Adjektive"); new_topic("Komparativ und Superlativ"); continue
        if txt.startswith("Conjunctions"):
            new_group("Conjunctions & connectors", "Konjunktionen"); new_topic("Konjunktionen"); continue
        if txt == "Connectors":
            new_topic("Connectors (Konnektoren)"); continue
        if txt == "Dativ": new_topic("Dativ prepositions"); continue
        if txt == "Akkusativ": new_topic("Akkusativ prepositions"); continue
        t = re.sub(r"^\d+\.\s*", "", txt)
        new_topic(t)
        continue
    if kind == "p":
        txt = blk[1].strip()
        pl = plain(txt.replace("*", ""))
        if not pl or pl in ("German verbs",): continue
        if pl.startswith("replacing nouns with personal pronouns"):
            new_topic("Personalpronomen & gefallen")
        elif pl.startswith("RB - Conjugation"):
            new_topic("Present · Präteritum · Perfekt"); continue
        elif pl == "Time Expression":
            new_topic("Time expressions"); continue
        elif pl.startswith("Time related noun"):
            new_topic("More prepositions")
        elif pl.startswith("connector pairs"):
            new_topic("Connector pairs (Zweiteilige Konnektoren)"); continue
        elif pl.startswith("Memory Trick"):
            pass
        elif pl.startswith("Yes! ✅ All three") or pl.startswith("Yes\\! ✅"):
            continue
        topic()["notes"].append(md_inline(txt.replace("\\*", "*")))
        continue
    rows = blk[1]
    if not rows: continue
    h0 = [plain(c) for c in rows[0]]
    T = topic()
    if is_conj(rows):
        conj_table(rows)
    elif h0[:2] == ["Verb", "Präteritum (er/sie)"]:
        verb_table(rows)
    elif h0[:2] == ["Nom", "nominative (yellow): only a subject, no object · der / ein / ich"]:
        T["notes"].append("<b>Case colours:</b> " + " · ".join("<b>%s</b> %s" % (html_esc(plain(r[0])), html_esc(plain(r[1]))) for r in rows))
    elif h0[:2] == ["Verb", "Prefix"]:
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": "", "sp": [["de", c[0]], ["de", c[4]]],
                                             "info": [["Partizip II", c[4]], ["Built as", "%s + %s + %s" % (c[1], c[2], c[3])]]})
    elif "dativ prepositions" in T["title"].lower():
        prep_table(rows, "Dativ")
    elif T["title"] == "Akkusativ prepositions" and h0[1:3] == ["der (masc.)", "das (neut.)"]:
        T["notes"].append("<b>Akkusativ articles:</b> " + " · ".join(
            "%s: %s" % (html_esc(plain(r[0])), html_esc(" / ".join(plain(x) for x in r[1:5]))) for r in rows[1:]))
        simple_rows(rows[1:], lambda c, r: {"t": " · ".join(c[1:5]), "en": c[0] + " articles (Akkusativ)",
                                             "sp": [["de", ", ".join(x for x in c[1:5] if x != "–")], ["en", c[0] + " articles"]],
                                             "info": [["der / das / die / plural", " · ".join(c[1:5])]]})
    elif T["title"] == "Akkusativ prepositions":
        prep_table(rows, "Akkusativ")
    elif T["title"].startswith("Wechselpräpositionen"):
        wechsel_table(rows)
    elif T["title"] == "Time expressions":
        simple_rows(rows[1:], lambda c, r: {"t": c[1], "en": c[0], "sp": [["de", c[1]], ["en", c[0]]], "info": [["Case", "Dativ"]]})
    elif T["title"] == "More prepositions":
        simple_rows(rows, lambda c, r: {"t": c[0] if c[0] != "entlage" else "entlang", "en": c[1],
                                         "sp": [["de", c[0] if c[0] != "entlage" else "entlang"], ["en", c[1]]], "info": [["Case", c[2]]]})
    elif T["title"] == "Personalpronomen & gefallen":
        simple_rows(rows[1:], lambda c, r: {"t": c[0] + "  /  " + c[1], "en": "singular → gefällt · plural → gefallen",
                                             "sp": [["de", c[0] + " " + c[1]]], "info": [["Singular", c[0]], ["Plural", c[1]]]})
    elif T["title"].startswith("For sein") or (len(rows) == 1 and len(rows[0]) <= 2):
        T["notes"].append(rich(rows[0][0]))
    elif T["title"] == "Komparativ und Superlativ":
        grp = [""]
        def adj(c, r):
            if c[0] and not c[1] and not c[2]:
                grp[0] = c[0]; return None
            if c[0].startswith("+ Grundform"): return None
            return {"t": c[0], "en": c[3], "sp": [["de", clean_de(c[0])], ["de", clean_de(c[1])], ["de", clean_de(c[2])], ["en", c[3]]],
                    "info": [["Komparativ", c[1]], ["Superlativ", c[2]], ["Rule", grp[0]]]}
        simple_rows(rows, adj)
    elif T["title"] == "Making comparisons (Vergleiche)":
        simple_rows(rows[1:], lambda c, r: {"t": c[2], "en": c[1], "sp": [["en", c[1].split("→")[-1].strip()], ["de", c[3]]],
                                             "ex": [c[3]], "info": [["Level", c[0]]]})
    elif T["title"].startswith("Opposites"):
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": c[2], "sp": [["de", clean_de(c[0])], ["de", clean_de(c[1])], ["en", c[2].replace("↔", ",")]],
                                             "info": [["Comparative", c[1]]]})
    elif T["title"] == "Konjunktionen":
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
    elif T["title"].startswith("Connectors"):
        def conn(c, r):
            if c[0] == "Meaning": return None
            words = [w.strip() for w in c[1].split(",") if "=" not in w and w.strip()]
            extra = [w.strip() for w in c[1].split(",") if "=" in w]
            return {"t": ", ".join(words), "en": c[0] + " — " + c[2], "sp": [["de", ", ".join(words).lower()], ["en", c[0] + ": " + c[2]]],
                    "info": [["Use", c[0]]] + ([["Tip", " · ".join(extra)]] if extra else [])}
        simple_rows(rows, conn)
    elif T["title"].startswith("Connector pairs"):
        simple_rows(rows[1:], lambda c, r: {"t": c[0], "en": c[1], "sp": [["de", clean_de(c[0])], ["en", c[1].replace("…", ",")]], "ex": [c[2]]})
    else:
        print("UNHANDLED table in", T["title"], h0[:4], file=sys.stderr)

# ---------- finalise ----------
for g in GROUPS:
    g["topics"] = [t for t in g["topics"] if t["items"] or t["notes"]]
    for t in g["topics"]:
        for it in t["items"]:
            it["t"] = it["t"].strip()
            it["sp"] = [[l, s.strip()] for l, s in it.get("sp", []) if s and s.strip()]
            if "info" in it:
                it["info"] = [[a, b] for a, b in it["info"] if b and b.strip()]
            if "ex" in it:
                it["ex"] = [re.sub(r"([a-zäöüß][.!?])([A-ZÄÖÜ])", r"\1 \2", e) for e in it["ex"] if e and e.strip()]
            key = g["name"] + "|" + t["title"] + "|" + it["t"]
            it["id"] = hashlib.md5(key.encode()).hexdigest()[:10]
        ids = {}
        for it in t["items"]:
            n = ids.get(it["id"], 0); ids[it["id"]] = n + 1
            if n: it["id"] += "-%d" % n

for g in GROUPS:
    for t in g["topics"]:
        t["notes"] = [re.sub(r"([a-zäöüß][.!?])([A-ZÄÖÜ])", r"\1 \2", n) for n in t["notes"] if n.strip() not in ("Tips",)]
import datetime
total = sum(len(t["items"]) for g in GROUPS for t in g["topics"])
try:
    prev = json.load(open(OUT, encoding="utf-8"))
    prev_total = sum(len(t["items"]) for g in (prev["groups"] if isinstance(prev, dict) else prev) for t in g["topics"])
except Exception:
    prev_total = 0
if total < 20 or (prev_total and total < prev_total * 0.6):
    sys.exit("Refusing to overwrite data.json: only %d entries parsed (was %d). Is the doc still shared by link?" % (total, prev_total))
json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"), "groups": GROUPS},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
for g in GROUPS:
    print("##", g["name"])
    for t in g["topics"]:
        print("   ", t["title"], "|", len(t["items"]), "items |", len(t["notes"]), "notes")
