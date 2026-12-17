"""LOUD analysis: VCT Americas 2026 Stage 2 + Valorant Champions 2026.

Data: https://www.kaggle.com/datasets/ryanluong1/valorant-champion-tour-2021-2023-data (MIT)
Usage: python loud.py <folder with the vct_2026/matches CSVs> <output .js file>
"""
import collections as C
import csv
import json
import math
import statistics as S
import sys

d, out_path = sys.argv[1], sys.argv[2]
TEAM = "LOUD"
S2, CH = "VCT 2026: Americas Stage 2", "Valorant Champions 2026"
# Averages and player percentiles are measured against all four Stage 2 leagues + Champions.
POOL = {S2, CH} | {f"VCT 2026: {r} Stage 2" for r in ("China", "EMEA", "Pacific")}
ROLES = {
    "Duelist": "jett neon raze reyna phoenix yoru iso waylay",
    "Initiator": "breach fade gekko kayo skye sova tejo",
    "Controller": "astra brimstone clove harbor omen viper miks",
    "Sentinel": "chamber cypher deadlock killjoy sage vyse veto",
}
ROLE = {a: role for role, s in ROLES.items() for a in s.split()}


def rows(name):
    with open(f"{d}/{name}", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["Tournament"] in POOL]


def key(r):
    return (r["Tournament"], r["Stage"], r["Match Type"], r["Match Name"], r["Map"])


def num(s):
    return float(s.rstrip("%")) if s and s.strip() else None


def rate(won, n):
    """Win % with a 95% Wilson confidence interval."""
    if not n:
        return {"won": 0, "n": 0, "pct": None, "lo": None, "hi": None}
    p, z = won / n, 1.96
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return {"won": won, "n": n, "pct": round(100 * p, 1),
            "lo": round(100 * (mid - half), 1), "hi": round(100 * (mid + half), 1)}


scopes = {"Both events": {S2, CH}, "Stage 2": {S2}, "Champions": {CH}}
maps = rows("maps_scores.csv")
ours = [m for m in maps if m["Tournament"] in (S2, CH) and TEAM in (m["Team A"], m["Team B"])]
our_keys = {key(m) for m in ours}
rounds_in = {key(m): int(m["Team A Score"]) + int(m["Team B Score"]) for m in maps}

won_round = {}  # (map key, round) -> winning team
for r in rows("win_loss_methods_round_number.csv"):
    if r["Outcome"] == "Win":
        won_round[key(r), int(r["Round Number"])] = r["Team"]

overview = [r for r in rows("overview.csv") if r["Map"] != "All Maps" and r["Side"] == "both"]
eco = rows("eco_rounds.csv")
vetoes = [r for r in csv.DictReader(open(f"{d}/draft_phase.csv", encoding="utf-8"))
          if r["Tournament"] in (S2, CH) and TEAM in r["Match Name"]]

# League-wide side averages per map
base_side = C.defaultdict(lambda: C.Counter())
for m in maps:
    for t in "AB":
        o = "B" if t == "A" else "A"
        b = base_side[m["Map"]]
        b["atk_w"] += int(m[f"Team {t} Attacker Score"] or 0)
        b["atk_n"] += int(m[f"Team {t} Attacker Score"] or 0) + int(m[f"Team {o} Defender Score"] or 0)


def team_stats(events):
    ms = [m for m in ours if m["Tournament"] in events]
    ks = {key(m) for m in ms}
    per = C.defaultdict(C.Counter)
    close = C.Counter()
    for m in ms:
        t, o = ("A", "B") if m["Team A"] == TEAM else ("B", "A")
        g = lambda side, col: int(m[f"Team {side} {col}"] or 0)
        c = per[m["Map"]]
        win = g(t, "Score") > g(o, "Score")
        c["maps"] += 1
        c["wins"] += win
        c["atk_w"] += g(t, "Attacker Score")
        c["atk_n"] += g(t, "Attacker Score") + g(o, "Defender Score")
        c["def_w"] += g(t, "Defender Score")
        c["def_n"] += g(t, "Defender Score") + g(o, "Attacker Score")
        if abs(g(t, "Score") - g(o, "Score")) <= 3:
            close["n"] += 1
            close["w"] += win
    by_map = []
    for name, c in sorted(per.items(), key=lambda x: -x[1]["maps"]):
        b = base_side[name]
        avg_atk = 100 * b["atk_w"] / b["atk_n"]
        by_map.append({"map": name, "wins": c["wins"], "maps": c["maps"],
                       "atk": rate(c["atk_w"], c["atk_n"]), "def": rate(c["def_w"], c["def_n"]),
                       "avgAtk": round(avg_atk, 1), "avgDef": round(100 - avg_atk, 1)})

    pistol, conv = C.Counter(), C.Counter()
    fkd = C.Counter()
    for r in overview:
        if key(r) in ks and r["Team"] == TEAM:
            fkd[key(r)] += int((num(r["First Kills"]) or 0) - (num(r["First Deaths"]) or 0))
    duel = {True: C.Counter(), False: C.Counter()}
    for m in ms:
        t, o = ("A", "B") if m["Team A"] == TEAM else ("B", "A")
        if fkd[key(m)]:
            c = duel[fkd[key(m)] > 0]
            c["n"] += 1
            c["w"] += int(m[f"Team {t} Score"]) > int(m[f"Team {o} Score"])
    for (k, n), winner in won_round.items():
        if k not in ks:
            continue
        w = winner == TEAM
        if n in (1, 13):
            pistol["n"] += 1
            pistol["w"] += w
            if w:
                conv["n"] += 1
                conv["w"] += won_round.get((k, n + 1)) == TEAM
    buys = C.defaultdict(C.Counter)
    for r in eco:
        if key(r) in ks and r["Team"] == TEAM and int(float(r["Round Number"])) not in (1, 13):
            buys[r["Type"]]["n"] += 1
            buys[r["Type"]]["w"] += r["Outcome"] == "Win"

    comps = C.defaultdict(list)
    for r in overview:
        if key(r) in ks and r["Team"] == TEAM:
            comps[key(r)].append(r["Agents"])
    comp_rec = C.defaultdict(C.Counter)
    for m in ms:
        c = comp_rec[m["Map"], " · ".join(sorted(comps[key(m)]))]
        t, o = ("A", "B") if m["Team A"] == TEAM else ("B", "A")
        c["n"] += 1
        c["w"] += int(m[f"Team {t} Score"]) > int(m[f"Team {o} Score"])
    v = C.defaultdict(C.Counter)
    for r in vetoes:
        if r["Tournament"] in events and r["Team"] == TEAM:
            v[r["Action"]][r["Map"]] += 1
    return {
        "maps": by_map, "close": rate(close["w"], close["n"]),
        "pistol": rate(pistol["w"], pistol["n"]), "conversion": rate(conv["w"], conv["n"]),
        "duelsWon": rate(duel[True]["w"], duel[True]["n"]), "duelsLost": rate(duel[False]["w"], duel[False]["n"]),
        "buys": {t: rate(c["w"], c["n"]) for t, c in buys.items()},
        "vetoes": {a: c.most_common() for a, c in v.items()},
        "comps": sorted(({"map": mp, "agents": ag, "wins": c["w"], "played": c["n"]}
                         for (mp, ag), c in comp_rec.items()), key=lambda x: -x["played"]),
    }


def summarize(rs):
    n = sum(rounds_in[key(r)] for r in rs)
    wavg = lambda col: sum(num(r[col]) * rounds_in[key(r)] for r in rs) / n
    tot = lambda col: sum(num(r[col]) or 0 for r in rs)
    return {"maps": len(rs), "rounds": n,
            "rating": wavg("Rating"), "acs": wavg("Average Combat Score"),
            "adr": wavg("Average Damage Per Round"), "kast": wavg("Kill, Assist, Trade, Survive %"),
            "kd": tot("Kills") / max(tot("Deaths"), 1),
            "fk": int(tot("First Kills")), "fd": int(tot("First Deaths")),
            "fkRate": 100 * tot("First Kills") / n, "survival": 100 * (1 - tot("Deaths") / n),
            "assists": tot("Assists") / n}


complete = [r for r in overview if key(r) in rounds_in and r["Agents"] in ROLE
            and all(num(r[c]) is not None for c in ("Rating", "Average Combat Score",
                    "Average Damage Per Round", "Kill, Assist, Trade, Survive %"))]
by_player_role = C.defaultdict(list)
for r in complete:
    by_player_role[r["Player"], ROLE[r["Agents"]]].append(r)
peer = {k: summarize(v) for k, v in by_player_role.items() if len(v) >= 8}

AXES = [("Rating", "rating"), ("Damage", "adr"), ("KAST", "kast"),
        ("Opening kills", "fkRate"), ("Survival", "survival"), ("Assists", "assists")]
kill_stats = [r for r in rows("kills_stats.csv") if key(r) in our_keys and r["Team"] == TEAM]
players = []
for name in sorted({r["Player"] for r in overview if r["Team"] == TEAM and key(r) in our_keys}):
    mine = [r for r in complete if r["Player"] == name and r["Team"] == TEAM and key(r) in our_keys]
    roles = C.Counter(ROLE[r["Agents"]] for r in mine)
    role = roles.most_common(1)[0][0]
    peers = [s for (p, ro), s in peer.items() if ro == role]
    me = peer.get((name, role))
    radar = [{"axis": label, "pct": round(100 * sum(s[f] < me[f] for s in peers) / max(len(peers) - 1, 1))}
             for label, f in AXES] if me else []

    def split(groups):
        return [{"name": g, **summarize(v)} for g, v in groups.items() if v]
    g_map, g_agent, g_event, g_result = (C.defaultdict(list) for _ in range(4))
    result = {}
    for m in ours:
        t, o = ("A", "B") if m["Team A"] == TEAM else ("B", "A")
        result[key(m)] = "Maps won" if int(m[f"Team {t} Score"]) > int(m[f"Team {o} Score"]) else "Maps lost"
    for r in mine:
        g_map[r["Map"]].append(r)
        g_agent[r["Agents"]].append(r)
        g_event["Champions" if r["Tournament"] == CH else "Stage 2"].append(r)
        g_result[result[key(r)]].append(r)
    ks_ = [r for r in kill_stats if r["Player"] == name]
    players.append({
        "name": name, "role": role, "roles": roles.most_common(), "peers": len(peers),
        "radar": radar, "all": summarize(mine),
        "ratingSD": S.stdev(num(r["Rating"]) for r in mine),
        "clutches": {f"1v{i}": int(sum(num(r[f"1v{i}"]) or 0 for r in ks_)) for i in range(1, 6)},
        "byEvent": split(g_event), "byResult": split(g_result),
        "byMap": split(g_map), "byAgent": split(g_agent),
    })

print("unknown agents:", {r["Agents"] for r in overview if r["Agents"] not in ROLE}, file=sys.stderr)

lc, lb = C.Counter(), C.defaultdict(C.Counter)
for (k, n), winner in won_round.items():
    if n in (1, 13) and (k, n + 1) in won_round:
        lc["n"] += 1
        lc["w"] += won_round[k, n + 1] == winner
for r in eco:
    if int(float(r["Round Number"])) not in (1, 13):
        lb[r["Type"]]["n"] += 1
        lb[r["Type"]]["w"] += r["Outcome"] == "Win"
data = {"team": {s_: team_stats(e) for s_, e in scopes.items()}, "players": players,
        "league": {"conversion": rate(lc["w"], lc["n"]),
                   "buys": {t: rate(c["w"], c["n"]) for t, c in lb.items()}}}


def rounded(x):
    if isinstance(x, float): return round(x, 2)
    if isinstance(x, dict): return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [rounded(v) for v in x]
    return x


with open(out_path, "w", encoding="utf-8") as f:
    f.write("const DATA = " + json.dumps(rounded(data), ensure_ascii=False, indent=1) + ";\n")

for s, t in data["team"].items():
    print(f"\n===== {s}")
    for m in t["maps"]:
        print(f'  {m["map"]:7} {m["wins"]}-{m["maps"]-m["wins"]}  atk {m["atk"]["pct"]}% (n={m["atk"]["n"]}, avg {m["avgAtk"]})  def {m["def"]["pct"]}% (n={m["def"]["n"]}, avg {m["avgDef"]})')
    for x in ("close", "pistol", "conversion", "duelsWon", "duelsLost"):
        print(f"  {x}: {t[x]}")
    for b, x in t["buys"].items(): print(f"  buy {b}: {x}")
    print("  vetoes:", t["vetoes"])
    if s == "Both events":
        for c in t["comps"]: print("  comp", c)
print("\nleague:", data["league"])
for p in players:
    a = p["all"]
    print(f'\n== {p["name"]} {p["role"]} {p["roles"]} peers={p["peers"]} rating={a["rating"]:.2f} acs={a["acs"]:.0f} adr={a["adr"]:.0f} kast={a["kast"]:.0f} kd={a["kd"]:.2f} fk/fd={a["fk"]}/{a["fd"]} sd={p["ratingSD"]:.2f} clutches={p["clutches"]}')
    print("  radar", {x["axis"]: x["pct"] for x in p["radar"]})
    for g in ("byEvent", "byResult", "byMap", "byAgent"):
        print(f"  {g}:", [(x["name"], x["maps"], round(x["rating"], 2)) for x in p[g]])
