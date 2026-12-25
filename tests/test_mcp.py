import asyncio
import sys
import time
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

URL = "https://fixture.test/"
MOCK = """
import httpx
from growthos.crawler import safety
from growthos.crawler.fetcher import Crawl
from growthos.service import server
safety.resolve=lambda h:['8.8.8.8'] if h=='fixture.test' else [h]
def request(req):
    return httpx.Response(200 if req.url.path=='/' else 404,text='<title>Synthetic</title>',headers={'Content-Type':'text/html'})
original=Crawl.run
def run(self,start):
    self.transport=httpx.MockTransport(request)
    return original(self,start)
Crawl.run=run
server.run(transport='stdio')
"""


def test_stdio(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "growthos.toml").write_text('data_dir="store"')
    asyncio.run(client())


async def client():
    async with (
        stdio_client(
            StdioServerParameters(command=sys.executable, args=["-c", MOCK])
        ) as (reader, writer),
        ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=10)) as c,
    ):
        await c.initialize()
        tools = {t.name: t for t in (await c.list_tools()).tools}
        assert {"google_properties","google_evidence"} <= tools.keys()
        assert len(tools) == 7 and "cost" in tools["audit_site"].description
        assert set(tools["audit_site"].inputSchema["properties"]) == {
            "url",
            "max_pages",
            "use_ai",
        }
        for params in [
            {"url": URL, "respect_robots": False},
            {"url": URL, "api_key": None},
            {"url": URL, "max_pages": 51},
            {"url": "http://127.0.0.1"},
        ]:
            assert (await c.call_tool("audit_site", params)).isError

        async def call(name, **kwargs):
            start = time.monotonic()
            r = await c.call_tool(name, kwargs)
            print(name, time.monotonic() - start)
            assert not r.isError
            return r.structuredContent

        key = (await call("audit_site", url=URL))["report_id"]
        assert (await call("list_reports"))["reports"][0]["report_id"] == key
        assert len((await call("list_rules"))["rules"]) == 35
        f = (await call("get_report", report_id=key))["findings"][0]
        assert (
            await call("explain_finding", report_id=key, finding_id=f["finding_id"])
        )["actions"]
        assert (await c.call_tool("get_report", {"report_id": "missing"})).isError
