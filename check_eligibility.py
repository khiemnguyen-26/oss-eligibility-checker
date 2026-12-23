"""Kiểm tra điều kiện Claude for Open Source bằng dữ liệu public (chỉ dùng stdlib).

Ví dụ:
  python check_eligibility.py <username>
  python check_eligibility.py <username> --repo owner/name --npm pkg1 --pypi pkg2

Token GitHub (không bắt buộc) lấy từ biến môi trường GITHUB_TOKEN.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
NOW = dt.datetime.now(dt.timezone.utc)


class Unknown(Exception):
    """Không lấy được dữ liệu: kết quả phải là '?', không được coi là trượt."""


def get(url):
    headers = {"User-Agent": "eligibility-check", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt == 1:
                print("  (bị giới hạn tốc độ, chờ 65 giây...)", file=sys.stderr)
                time.sleep(65)
                continue
            raise Unknown(f"HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise Unknown(str(e)) from e


def search(kind, query, page=1):
    q = urllib.parse.urlencode({"q": query, "per_page": 100, "page": page})
    return get(f"{API}/search/{kind}?{q}")


def since(days):
    return (NOW - dt.timedelta(days=days)).date().isoformat()


def mark(value):
    return {True: "ĐẠT", False: "CHƯA", None: "?"}[value]


def check(rows, group, name, fn):
    try:
        ok, detail = fn()
    except Unknown as e:
        ok, detail = None, f"không lấy được dữ liệu ({e})"
    rows.append((group, name, ok, detail))
    print(f"[{mark(ok):4}] {name}: {detail}")


def two_years_after(day):
    try:
        return day.replace(year=day.year + 2)
    except ValueError:  # 29/02
        return day.replace(year=day.year + 2, month=3, day=1)


def account_age(user):
    created = dt.datetime.fromisoformat(get(f"{API}/users/{user}")["created_at"].replace("Z", "+00:00"))
    due = two_years_after(created.date())
    return NOW.date() >= due, f"tạo ngày {created.date()}, đủ 2 năm từ {due}"


def recent_activity(user):
    d = since(90)
    commits = search("commits", f"author:{user} committer-date:>={d} is:public")["total_count"]
    prs = search("issues", f"type:pr author:{user} created:>={d} is:public")["total_count"]
    reviews = search("issues", f"type:pr reviewed-by:{user} -author:{user} updated:>={d} is:public")["total_count"]
    detail = f"{commits} commit, {prs} PR, {reviews} PR đã review (90 ngày)"
    if commits or prs or reviews:
        return True, detail
    return None, detail + "; kiểm tra thêm release bằng tay"


def licensed_project(user):
    repos = get(f"{API}/users/{user}/repos?per_page=100&sort=pushed")
    # Danh sách SPDX phổ biến được OSI công nhận, không đầy đủ.
    osi = {"MIT", "Apache-2.0", "GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0", "AGPL-3.0",
           "BSD-2-Clause", "BSD-3-Clause", "MPL-2.0", "ISC", "EPL-2.0", "Unlicense", "BSL-1.0", "Zlib"}
    found = [r["full_name"] for r in repos
             if not r["fork"] and (r.get("license") or {}).get("spdx_id") in osi]
    if found:
        return True, "repo có license: " + ", ".join(found[:5])
    return None, "không thấy trong 100 repo mới nhất; nếu bạn contribute cho project khác thì vẫn đạt"


def external_merged_prs(user):
    n = search("issues", f"type:pr author:{user} is:merged merged:>={since(365)} -user:{user} is:public")["total_count"]
    return n >= 100, f"{n}/100 PR (nhớ trừ repo thuộc org do chính bạn sở hữu)"


def external_contributors(repo):
    owner = repo.split("/")[0].lower()
    people, page = set(), 1
    while page <= 10:
        data = search("issues", f"repo:{repo} type:pr is:merged merged:>={since(365)}", page)
        for item in data["items"]:
            author = item.get("user") or {}
            if (author.get("type") != "Bot" and author.get("login", "").lower() != owner
                    and item.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR")):
                people.add(author.get("login"))
        if len(people) >= 20 or len(data["items"]) < 100:
            break
        page += 1
    ok = len(people) >= 20
    if not ok and page > 10:
        ok = None
    return ok, f"{len(people)}/20 external contributor"


def downloads(npm, pypi):
    total = 0
    for p in npm:
        total += get(f"https://api.npmjs.org/downloads/point/last-month/{urllib.parse.quote(p, safe='@/')}")["downloads"]
    for p in pypi:
        total += get(f"https://pypistats.org/api/packages/{urllib.parse.quote(p)}/recent")["data"]["last_month"]
    return total >= 200_000, f"{total:,}/200,000 lượt/tháng (chỉ tính package bạn khai)"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Kiểm tra điều kiện Claude for Open Source")
    ap.add_argument("username")
    ap.add_argument("--repo", action="append", default=[], help="owner/name bạn maintain")
    ap.add_argument("--npm", action="append", default=[])
    ap.add_argument("--pypi", action="append", default=[])
    a = ap.parse_args()
    u = urllib.parse.quote(a.username)
    rows = []

    check(rows, "base", "Tài khoản >= 2 năm", lambda: account_age(u))
    check(rows, "base", "Hoạt động public 90 ngày", lambda: recent_activity(a.username))
    check(rows, "base", "Project license OSI", lambda: licensed_project(u))
    check(rows, "track", "100+ merged PR vào repo người khác", lambda: external_merged_prs(a.username))
    for repo in a.repo:
        check(rows, "track", f"20+ external contributor ({repo})", lambda r=repo: external_contributors(r))
    if a.npm or a.pypi:
        check(rows, "track", "200k+ download/tháng", lambda: downloads(a.npm, a.pypi))

    base = [r[2] for r in rows if r[0] == "base"]
    if False in base:
        verdict = "CHƯA đủ điều kiện bắt buộc. Xem dòng [CHƯA]."
    elif any(r[2] for r in rows if r[0] == "track"):
        verdict = "Đạt ít nhất một tiêu chí Maintainer. Nộp theo Maintainer track."
    else:
        verdict = "Chưa thấy đạt tiêu chí Maintainer nào. Kiểm tra mục thủ công, hoặc nộp Ecosystem Impact."
    if None in base:
        verdict += " Còn mục bắt buộc [?] cần tự xác minh."

    manual = [
        "Từ 18 tuổi, sống ở nước có Claude.ai, không thuộc diện cấm vận",
        "Không phải nhân viên/contractor của Anthropic hay người nhà",
        "Repo >= 500 dependents hoặc >= 100 dependent packages (tab Insights > Dependency graph)",
        "Committer/maintainer của foundation hoặc language project",
        "OpenSSF criticality score >= 0.4",
    ]
    out = [f"# Kết quả kiểm tra: {a.username} ({NOW.date()})", "",
           "| Kết quả | Tiêu chí | Chi tiết |", "|---|---|---|"]
    out += [f"| {mark(ok)} | {name} | {detail} |" for _, name, ok, detail in rows]
    out += ["", "## Tự xác minh"] + [f"- [ ] {m}" for m in manual] + ["", "## Kết luận", verdict, ""]
    report = Path(__file__).with_name("report.md")
    report.write_text("\n".join(out), encoding="utf-8")
    print(f"\n{verdict}\nĐã ghi {report}")


if __name__ == "__main__":
    main()
