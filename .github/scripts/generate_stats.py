#!/usr/bin/env python3
"""Gera assets/stats-overview.svg e assets/stats-languages.svg para o README do perfil.

Roda no GitHub Actions (ver stats.yml). Variáveis de ambiente:
  GH_STATS_TOKEN         token (PAT classic com repo + read:user conta contribuições e linguagens privadas)
  GH_LOGIN               usuário (padrão: da0hn)
  INCLUDE_PRIVATE_LANGS  "true"/"false" - somar bytes de repositórios privados nas linguagens (padrão: true)
  EXCLUDE_LANGS          lista separada por vírgula (padrão: HTML,CSS)
  --mock                 não chama a API; usa números de exemplo (teste local)
Só números agregados vão para os SVGs: nenhum nome de repositório privado aparece.
"""
import datetime, html, json, os, sys, urllib.request

LOGIN = os.environ.get("GH_LOGIN", "da0hn")
TOKEN = os.environ.get("GH_STATS_TOKEN", "")
INCLUDE_PRIVATE = os.environ.get("INCLUDE_PRIVATE_LANGS", "true").lower() == "true"
EXCLUDE = {x.strip().lower() for x in os.environ.get("EXCLUDE_LANGS", "HTML,CSS").split(",") if x.strip()}
OUT = os.environ.get("OUT_DIR", "assets")

C = {"bg": "#0d1117", "bar": "#161b22", "border": "#30363d", "fg": "#c9d1d9", "dim": "#8b949e",
     "green": "#7ee787", "blue": "#79c0ff", "track": "#21262d"}
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"


def gql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"},
    )
    data = json.load(urllib.request.urlopen(req, timeout=60))
    if "errors" in data:
        raise SystemExit("GraphQL: " + json.dumps(data["errors"])[:500])
    return data["data"]


def fetch():
    base = gql("""query($l:String!){ user(login:$l){ createdAt pullRequests{totalCount} issues{totalCount} } }""", {"l": LOGIN})["user"]
    stars, langs, cursor = 0, {}, None
    while True:
        d = gql("""query($l:String!,$c:String){ user(login:$l){ repositories(ownerAffiliations:OWNER, isFork:false, first:50, after:$c){
            pageInfo{hasNextPage endCursor}
            nodes{ stargazerCount isPrivate languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name color } } } } } } }""",
            {"l": LOGIN, "c": cursor})["user"]["repositories"]
        for r in d["nodes"]:
            stars += r["stargazerCount"]
            if r["isPrivate"] and not INCLUDE_PRIVATE:
                continue
            for e in r["languages"]["edges"]:
                n = e["node"]["name"]
                if n.lower() in EXCLUDE:
                    continue
                cur = langs.setdefault(n, {"size": 0, "color": e["node"]["color"] or "#8b949e"})
                cur["size"] += e["size"]
        if not d["pageInfo"]["hasNextPage"]:
            break
        cursor = d["pageInfo"]["endCursor"]
    created = datetime.datetime.fromisoformat(base["createdAt"].replace("Z", "+00:00"))
    now = datetime.datetime.now(datetime.timezone.utc)
    total, days, commits_last_year = 0, {}, 0
    year = created.year
    while year <= now.year:
        a = max(created, datetime.datetime(year, 1, 1, tzinfo=datetime.timezone.utc))
        b = min(now, datetime.datetime(year, 12, 31, 23, 59, 59, tzinfo=datetime.timezone.utc))
        cc = gql("""query($l:String!,$a:DateTime!,$b:DateTime!){ user(login:$l){ contributionsCollection(from:$a,to:$b){
            contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }""",
            {"l": LOGIN, "a": a.isoformat(), "b": b.isoformat()})["user"]["contributionsCollection"]["contributionCalendar"]
        total += cc["totalContributions"]
        for w in cc["weeks"]:
            for dday in w["contributionDays"]:
                days[dday["date"]] = dday["contributionCount"]
        year += 1
    start = now - datetime.timedelta(days=365)
    ly = gql("""query($l:String!,$a:DateTime!,$b:DateTime!){ user(login:$l){ contributionsCollection(from:$a,to:$b){ totalCommitContributions } } }""",
             {"l": LOGIN, "a": start.isoformat(), "b": now.isoformat()})["user"]["contributionsCollection"]
    commits_last_year = ly["totalCommitContributions"]
    streak, day = 0, now.date()
    if days.get(day.isoformat(), 0) == 0:
        day -= datetime.timedelta(days=1)
    while days.get(day.isoformat(), 0) > 0:
        streak += 1
        day -= datetime.timedelta(days=1)
    return {"stars": stars, "commits": commits_last_year, "prs": base["pullRequests"]["totalCount"],
            "issues": base["issues"]["totalCount"], "total": total, "streak": streak, "langs": langs}


def mock():
    return {"stars": 37, "commits": 365, "prs": 78, "issues": 124, "total": 10671, "streak": 4,
            "langs": {"Java": {"size": 105, "color": "#b07219"}, "Kotlin": {"size": 22, "color": "#A97BFF"},
                      "TypeScript": {"size": 14, "color": "#3178c6"}, "JavaScript": {"size": 14, "color": "#f1e05a"},
                      "Dart": {"size": 13, "color": "#00B4AB"}, "C++": {"size": 8, "color": "#f34b7d"}}}


def card(title, body, height):
    e = html.escape
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="420" height="%d" viewBox="0 0 420 %d" role="img" aria-label="%s">'
            '<rect x="0.5" y="0.5" width="419" height="%d" rx="8" fill="%s" stroke="%s"/>'
            '<path d="M1,8 a7,7 0 0 1 7,-7 h404 a7,7 0 0 1 7,7 v22 h-418 z" fill="%s"/>'
            '<circle cx="16" cy="16" r="5" fill="#ff5f56"/><circle cx="34" cy="16" r="5" fill="#ffbd2e"/><circle cx="52" cy="16" r="5" fill="#27c93f"/>'
            '<text x="210" y="20" text-anchor="middle" font-family="%s" font-size="12" fill="%s">%s</text>%s</svg>'
            % (height, height, e(title), height - 1, C["bg"], C["border"], C["bar"], FONT, C["dim"], e(title), body))


def overview(s):
    rows = [("Stars earned", s["stars"]), ("Commits (last year)", s["commits"]), ("Pull requests", s["prs"]),
            ("Issues", s["issues"]), ("Contributions (all time)", s["total"]),
            ("Current streak", "%d day%s" % (s["streak"], "" if s["streak"] == 1 else "s"))]
    body, y = "", 60
    for label, val in rows:
        v = format(val, ",") if isinstance(val, int) else str(val)
        body += ('<text x="20" y="%d" font-family="%s" font-size="13" fill="%s">%s</text>'
                 '<text x="400" y="%d" text-anchor="end" font-family="%s" font-size="13" font-weight="700" fill="%s">%s</text>'
                 % (y, FONT, C["dim"], html.escape(label), y, FONT, C["fg"], html.escape(v)))
        y += 23
    return card("gabriel@da0hn: ~/stats", body, 190)


def languages(s):
    items = sorted(s["langs"].items(), key=lambda kv: -kv[1]["size"])[:6]
    total = sum(v["size"] for _, v in s["langs"].items()) or 1
    body, y = "", 60
    for name, v in items:
        pct = 100.0 * v["size"] / total
        body += ('<text x="20" y="%d" font-family="%s" font-size="13" fill="%s">%s</text>'
                 '<rect x="130" y="%d" width="200" height="8" rx="4" fill="%s"/>'
                 '<rect x="130" y="%d" width="%.1f" height="8" rx="4" fill="%s"/>'
                 '<text x="400" y="%d" text-anchor="end" font-family="%s" font-size="13" font-weight="700" fill="%s">%.1f%%</text>'
                 % (y, FONT, C["fg"], html.escape(name), y - 8, C["track"], y - 8, max(2.0, pct * 2.0), v["color"], y, FONT, C["fg"], pct))
        y += 23
    return card("gabriel@da0hn: ~/languages", body, 190)


def main():
    s = mock() if "--mock" in sys.argv else fetch()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats-overview.svg"), "w", encoding="utf-8") as f:
        f.write(overview(s))
    with open(os.path.join(OUT, "stats-languages.svg"), "w", encoding="utf-8") as f:
        f.write(languages(s))
    print("ok:", {k: v for k, v in s.items() if k != "langs"}, "langs:", len(s["langs"]))


if __name__ == "__main__":
    main()
