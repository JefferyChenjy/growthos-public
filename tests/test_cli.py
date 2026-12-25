from growthos.cli import main
from growthos.crawler.fetcher import Crawl
from growthos.pipeline import normalize
from .test_rules import clean


def test_cli(site, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert normalize("fixture.test") == "https://fixture.test/"
    assert main(["rules", "list"]) == main(["rules", "explain", "TECH-001"]) == 0
    assert main(["config", "check"]) == 0
    for flag in (["--max-pages", "501"], ["--no-respect-robots"], ["--format", "exe"]):
        assert main(["audit", "fixture.test", *flag]) == 2
    assert main(["audit", "file:///tmp"]) == 2
    assert main(["audit", "127.0.0.1"]) == 3
    assert not list(tmp_path.rglob("report.*"))
    c = clean(site)

    def run(self, url):
        assert self.depth == 1 and self.limit == 3
        self.__dict__.update(c.__dict__)

    monkeypatch.setattr(Crawl, "run", run)
    (tmp_path / "growthos.toml").write_text(
        'data_dir="local"\n[crawl]\nmax_depth=1\nmax_pages=2'
    )
    args = [
        "audit",
        "fixture.test",
        "--no-ai",
        "--output-dir",
        "out",
        "--max-pages",
        "3",
    ]
    assert main(args) == main(args) == 0
    assert len(list(tmp_path.rglob("report.*"))) == 6
