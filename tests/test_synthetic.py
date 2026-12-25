import json
from pathlib import Path

import pytest

from growthos.report.build import build
from .synthetic.sites import MARKETS, market, U, resources, page


def audit(site, routes):
    crawl, calls = site(routes, depth=5)
    report = build(crawl, disabled=True)
    assert not report.meta.mode.ai_enabled
    assert {path for path, _ in calls} == set(routes)
    return report, crawl


def ranking(report):
    rules = {f.finding_id: f.rule_id for f in report.findings}
    return [
        (a.priority_rank, [rules[k] for k in a.finding_ids]) for a in report.action_plan
    ]


@pytest.mark.parametrize("name", MARKETS)
@pytest.mark.parametrize("variant", ["clean", "broken"])
def test_scorecard(site, name, variant):
    manifest = json.loads(
        (Path(__file__).parent / "synthetic" / name / "manifest.json").read_text()
    )[variant]
    expected = {
        (rule, path, *target)
        for defect in manifest["defects"].values()
        for path, rule, *target in defect
    }
    runs = []
    for run in range(2):
        report, crawl = audit(site, market(name, variant == "broken"))
        for path, *_ in MARKETS[name][1]:
            assert crawl.pages[U + path[1:]].html
        slow = {
            p.url.path: p.response_ms
            for p in report.site_overview.slowest_pages
            if p.response_ms
        }
        assert slow == manifest["slow_ms"]
        # Two broken destinations can share one source and grouped finding.
        actual = set()
        for finding in report.findings:
            for evidence in finding.evidence:
                key = (finding.rule_id, evidence.url.path)
                if finding.rule_id == "TECH-011":
                    key += (
                        json.loads(evidence.observed)[0].removeprefix(U.rstrip("/")),
                    )
                actual.add(key)
        assert {
            (f.rule_id, u.path) for f in report.findings for u in f.affected_urls
        } == {k[:2] for k in actual}
        if run == 0:
            hits = len(expected & actual)
            score = (
                f"recall {hits}/{len(expected)} precision {hits}/{len(actual)}"
                if expected or actual
                else "0 findings"
            )
            print(f"{name}/{variant} {score}")
        assert actual == expected
        assert sorted(report.meta.mode.partial_reasons) == sorted(
            U + reason for reason in manifest["partial"]
        )
        runs.append(ranking(report))
    assert runs[0] == runs[1]
    assert bool(runs[0]) == bool(expected)
    print(f"{name}/{variant} stable ranking")


def test_shells_do_not_implicate_rendered_peer(site):
    routes = market("transport", False)
    html = routes["/"][1]
    routes["/"] = (
        200,
        html.replace(
            "</footer>", '<a href="/app">App</a><a href="/app2">Map</a></footer>'
        ),
    )
    for path in ("/app", "/app2"):
        routes[path] = (
            200,
            html.split("<main>")[0].replace('href="/"', f'href="{path}"')
            + '<div id="root"></div><script src="/bundle.js"></script></body></html>',
        )
    report, _ = audit(site, routes)
    assert {str(u) for u in report.site_overview.js_rendering_suspected_urls} == {
        U + "app",
        U + "app2",
    }
    assert any("2 suspected JavaScript shells" in s for s in report.limitations)
    assert not report.findings


def test_protected_email_is_not_a_broken_page(site):
    routes = market("transport", False)
    routes["/"] = (
        200,
        routes["/"][1].replace("tel:123", "/cdn-cgi/l/email-protection#abcdef"),
    )
    report, _ = audit(site, routes)
    assert not report.findings
    assert not report.meta.mode.partial
    routes["/"] = (200, routes["/"][1].replace("protection#abcdef", "protection-help"))
    routes["/cdn-cgi/l/email-protection-help"] = (404, "")
    report, _ = audit(site, routes)
    assert {f.rule_id for f in report.findings} == {"TECH-003", "TECH-011", "CONV-003"}


@pytest.mark.parametrize("incomplete", [False, True])
def test_localized_alternates(site, incomplete):
    locales = {
        "en": (
            "Synthetic lesson plans",
            "Book",
            "About",
            MARKETS["local"][2]
            + " Bring a notebook and a pencil to class and meet our team of experienced teachers.",
        ),
        "zh": (
            "模拟课程安排",
            "预约",
            "关于",
            "这是一个模拟教学中心，学生可以选择适合自己的上课时间。每次上课之前，老师会先了解学生遇到的问题，然后通过例子解释解题的步骤。学生可以独立练习，也可以提出问题。课程结束后，家长可以和老师讨论在家复习的方法。请提前告诉我们孩子需要哪些学习材料，以便老师准备。",
        ),
        "ms": (
            "Jadual kelas simulasi",
            "Tempah",
            "Tentang",
            "Pusat tuisyen simulasi ini menyediakan kelas untuk murid yang ingin belajar dalam kumpulan kecil. Guru akan bertanya tentang masalah yang dihadapi oleh setiap murid di sekolah sebelum memulakan latihan. Murid boleh membawa buku sendiri dan meminta bantuan apabila mereka kurang faham. Pada akhir setiap sesi guru akan menyediakan nota ringkas untuk ibu bapa supaya mereka dapat membantu anak mengulang kaji di rumah. Sila beritahu kami lebih awal jika anak anda memerlukan bahan tambahan atau tempat duduk yang sesuai. Untuk memilih masa yang sesuai sila hubungi pejabat kami melalui telefon pada waktu pagi atau datang ke pusat kami selepas waktu sekolah bersama anak anda.",
        ),
    }
    paths = {"en": "/", "zh": "/zh", "ms": "/ms"}
    routes = resources()
    nav = "".join(f'<a href="{path}">{lang}</a>' for lang, path in paths.items())
    for lang, (title, cta, trust, body) in locales.items():
        extra = "".join(
            f'<link rel="alternate" hreflang="{code}" href="{path}">'
            for code, path in paths.items()
            if not (incomplete and lang == "zh" and code == "ms")
        )
        routes[paths[lang]] = page(
            paths[lang],
            title,
            body,
            nav + f'<a href="tel:123">{cta}</a><a href="#about">{trust}</a>',
            lang=lang,
            extra=extra,
        )
    report, crawl = audit(site, routes)
    assert not report.findings
    assert {x.value for x in report.business_profile.languages} == set(paths)
    for lang, path in paths.items():
        expected = paths.copy()
        if incomplete and lang == "zh":
            del expected["ms"]
        assert dict(crawl.pages[U + path[1:]].fields["hreflang"]) == expected


def test_external_email_protection_path_is_not_contact(site):
    routes = market("transport", False)
    external = "https://fixture.test.example/cdn-cgi/l/email-protection#abcdef"
    routes["/"] = (200, routes["/"][1].replace("tel:123", external))
    report, _ = audit(site, routes)
    assert [f.rule_id for f in report.findings] == ["CONV-003"]
    assert all(
        "fixture.test.example" not in str(a.url)
        for a in report.business_profile.conversion_actions
    )


@pytest.mark.parametrize("target", ["/areas/port", "https://other.example/"])
def test_wrong_canonical_evidence(site, target):
    routes = market("transport", False)
    routes["/"] = (
        200,
        routes["/"][1].replace(
            'rel="canonical" href="/"', f'rel="canonical" href="{target}"'
        ),
    )
    report, _ = audit(site, routes)
    assert [f.rule_id for f in report.findings] == ["TECH-007"]
    evidence = report.findings[0].evidence[0]
    assert str(evidence.url) == U
    assert json.loads(evidence.observed)[0] == [
        target if target.startswith("https") else U + "areas/port"
    ]


@pytest.mark.parametrize("suffix", ["?sort=name", "/page/2/"])
def test_canonical_consolidation(site, suffix):
    routes = market("transport", False)
    routes["/"] = (
        200,
        routes["/"][1].replace('href="/fleet"', f'href="/fleet{suffix}"'),
    )
    if suffix.startswith("/"):
        routes["/fleet" + suffix] = routes.pop("/fleet")
    report, _ = audit(site, routes)
    assert not report.findings


@pytest.mark.parametrize(
    "label",
    [
        "Preserve settings",
        "Enrolment policy",
        "Demo notes",
        "Booking policy",
        "Reservations FAQ",
        "Notebook",
        "Sign-up policy",
    ],
)
def test_pricing_navigation_is_not_a_cta(site, label):
    routes = market("saas", False)
    status, html = routes["/pricing"]
    routes["/pricing"] = status, html.replace("Request a demo", label)
    report, _ = audit(site, routes)
    assert [f.rule_id for f in report.findings] == ["CONV-001"]
    assert [u.path for u in report.findings[0].affected_urls] == ["/pricing"]


@pytest.mark.parametrize(
    "label",
    [
        "Reservations",
        "Reservation",
        "Bookings",
        "Booking",
        "Enrolments",
        "Enrollments",
        "Enrolment",
        "Sign-ups",
    ],
)
def test_action_navigation_counts_as_cta(site, label):
    routes = market("saas", False)
    status, html = routes["/pricing"]
    routes["/pricing"] = (
        status,
        html.replace(
            "<button>Request a demo</button>", f'<a href="#start">{label}</a>'
        ),
    )
    report, _ = audit(site, routes)
    assert not report.findings


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/plans", True),
        ("/en/pricing", True),
        ("/fr-CA/plans/", True),
        ("/zh-Hant-TW/pricing", True),
        ("/pt_BR/plans", True),
        ("/blog/pricing", False),
        ("/en/plans/archive", False),
        ("/pricing-guide", False),
        ("/docs/plans", False),
    ],
)
def test_pricing_path_scope(site, path, expected):
    routes = market("saas", False)
    status, home = routes["/"]
    routes["/"] = status, home.replace('href="/pricing"', f'href="{path}"')
    status, html = routes.pop("/pricing")
    routes[path] = (
        status,
        html.replace('href="/pricing"', f'href="{path}"').replace(
            "<button>Request a demo</button>", ""
        ),
    )
    report, _ = audit(site, routes)
    assert [(f.rule_id, u.path) for f in report.findings for u in f.affected_urls] == (
        [("CONV-001", path)] if expected else []
    )
