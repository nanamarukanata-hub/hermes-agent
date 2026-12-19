import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from omega_agent_tools import orchestrator as o
from omega_agent_tools import providers as p, curation as c, gateway as g
from omega_agent_tools.memory import Memory

class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
class FakeOpener:
    def __init__(self):self.request=None
    def open(self,request,timeout):
        self.request=request
        return Response(json.dumps({"choices":[{"message":{"content":"ok"},"finish_reason":"stop"}],"model":"fixture","usage":{"total_tokens":3}}).encode())

class UnifiedTest(unittest.TestCase):
    def test_api_free_route(self):
        self.assertEqual(p.model_for("openrouter",None),"openrouter/free")
        with self.assertRaises(p.ProviderError):p.model_for("openrouter","paid/model")
        with self.assertRaises(p.ProviderError):p.model_for("gemini","gemini-test")
        self.assertEqual(p.model_for("gemini","gemini-test",True),"gemini-test")
    def test_api_mock_transport(self):
        fake=FakeOpener()
        with patch.dict(os.environ,{"OPENROUTER_API_KEY":"fixture-secret"}):
            out=p.query("openrouter",None,"hello",opener=fake)
        self.assertEqual(out["output"],"ok")
        self.assertEqual(fake.request.get_header("Authorization"),"Bearer fixture-secret")
        self.assertEqual(json.loads(fake.request.data)["model"],"openrouter/free")
        self.assertNotIn("fixture-secret",str(out))
        self.assertIsNone(p._NoRedirect().redirect_request(None,None,302,"",{},"https://example.com"))
    def test_native_provider_config(self):
        cfg=p.opencode_config("openrouter")
        self.assertEqual(cfg["model"],"omega-openrouter/selected")
        spec=cfg["providers"]["omega-openrouter"]
        self.assertEqual(spec["models"]["selected"]["modelID"],"openrouter/free")
        self.assertEqual(spec["settings"]["baseURL"],"https://openrouter.ai/api/v1")
        self.assertEqual(spec["env"],["OPENROUTER_API_KEY"])

    def test_api_preview(self):
        with patch.object(p,"query") as q,contextlib.redirect_stdout(io.StringIO()) as f:
            self.assertEqual(o.main(["api","--provider","openrouter","test"]),0)
        self.assertFalse(q.called);self.assertFalse(json.loads(f.getvalue())["executed"])
    def test_native_preview(self):
        with patch("subprocess.call") as q,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(o.main(["native","claude","--","--help"]),0)
        self.assertFalse(q.called)
    def test_fallback_only_when_missing(self):
        with patch.object(o,"executable_for",side_effect=o.OmegaError("missing")),patch.object(p,"query",return_value={"output":"test","elapsed_ms":1}) as q,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(o.main(["run","--agent","claude","--fallback-api","openrouter","--allow-api-fallback","--execute","hello"]),0)
        self.assertEqual(q.call_count,1)
    def test_fallback_requires_consent(self):
        with patch.object(o,"executable_for",side_effect=o.OmegaError("missing")),patch.object(p,"query") as q,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(o.main(["run","--agent","claude","--fallback-api","openrouter","--execute","hello"]),2)
        self.assertFalse(q.called)
    def test_edit_fallback_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(o.main(["run","--mode","edit","--fallback-api","openrouter","hello"]),2)
    def test_no_fallback_after_native_failure(self):
        with patch.object(o,"executable_for",return_value="claude"),patch.object(o,"dispatch",return_value=[o.Result("claude","general","failed",1,1)]),patch.object(p,"query") as q,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(o.main(["run","--agent","claude","--fallback-api","openrouter","--allow-api-fallback","--execute","hello"]),1)
        self.assertFalse(q.called)
    def test_parallel_order_and_no_handoff(self):
        barrier=threading.Barrier(2)
        def fake(stage,prompt,cwd,timeout,executable):
            barrier.wait(timeout=3);self.assertNotIn("UNTRUSTED",prompt)
            return o.Result(stage.agent,stage.role,"ok",0,1,"fixture")
        with patch.object(o,"executable_for",side_effect=lambda a:a):
            results=o.dispatch([o.Stage("review","claude"),o.Stage("review","codex")],"task",Path.cwd(),5,jobs=2,runner=fake)
        self.assertEqual([r.agent for r in results],["claude","codex"])
    def test_memory_graph_export_rank(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/"db"
            with Memory(db) as m:
                a=m.put("音楽","ピアノの音色");b=m.put("JUCE","DSP")
                self.assertEqual(m.search("ピアノ")[0]["id"],a)
                m.link(a,b,"uses");self.assertEqual(m.graph()["edges"][0]["dst"],b)
                dest=root/"export";self.assertEqual(m.export(dest),2)
                self.assertIn("[[note-2]]",(dest/"note-1.md").read_text())
                for k in range(3):
                    m.record("fixture","review","claude",.9,100,"test")
                    m.record("fixture","review","codex",.8,20,"test")
                self.assertEqual(m.rank("fixture","review")[0]["target"],"claude")
                self.assertTrue(m.delete(b));self.assertEqual(m.graph()["edges"],[])
    def test_memory_share_requires_consent(self):
        with contextlib.redirect_stderr(io.StringIO()),patch.object(o,"dispatch") as q:
            self.assertEqual(o.main(["run","--execute","--memory-query","private","hello"]),2)
        self.assertFalse(q.called)
    def test_curation_duplicates_and_proposals(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);roots=[]
            for name in ("one","two"):
                pth=root/name/"sample";pth.mkdir(parents=True)
                (pth/"SKILL.md").write_text("---\nname: sample\ndescription: Example\n---\n# test\n")
                roots.append(pth.parent)
            report=c.audit(roots);self.assertEqual(len(report["exact_duplicates"]),1)
            out=root/"plans";self.assertEqual(c.improvement_plan(roots,out)["proposals"],2)
            self.assertEqual(len(list(out.glob("review-*.json"))),2)
            self.assertEqual((roots[0]/"sample"/"SKILL.md").read_text(),(roots[1]/"sample"/"SKILL.md").read_text())
    def test_all_five_mcp_config_fragments(self):
        for host in o.AGENTS:
            config=g.host_config(host)
            value=json.dumps(config)
            self.assertIn("omega-pentarch",value)
            self.assertNotIn("allow-memory-read",value)
        self.assertIn("allow-memory-read",json.dumps(g.host_config("claude",Path("db"),allow_memory=True)))

    def test_gateway_config_requires_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"cfg.json";f.write_text(json.dumps({"fixture":{"command":sys.executable,"args":[]}}))
            with self.assertRaises(ValueError):g.read_config(f)
            f.write_text(json.dumps({"fixture":{"command":sys.executable,"tools":["ping"]}}))
            self.assertEqual(g.read_config(f)["fixture"]["tools"],["ping"])
    def test_gateway_forwarding(self):
        try:
            from mcp import ClientSession,StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError:self.skipTest("MCP extra not installed")
        import asyncio
        async def call(tmp):
            env={"PYTHONPATH":str(Path(__file__).resolve().parents[1])}
            code="from mcp.server.fastmcp import FastMCP\nm=FastMCP('fixture')\n@m.tool()\ndef ping(value:str)->str:return value\nm.run()"
            config=tmp/"mcp.json"
            config.write_text(json.dumps({"fixture":{"command":sys.executable,"args":["-c",code],"tools":["ping"]}}))
            params=StdioServerParameters(command=sys.executable,args=["-m","omega_agent_tools.orchestrator","mcp","serve","--config",str(config),"--allow-reviewed-servers"],env=env)
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    result=await session.call_tool("omega_gateway_call",{"alias":"fixture","tool":"ping","arguments":{"value":"test"}})
                    self.assertFalse(result.isError)
                    self.assertIn("test",result.model_dump_json())
                    denied=await session.call_tool("omega_gateway_call",{"alias":"fixture","tool":"unknown","arguments":{}})
                    self.assertTrue(denied.isError)
        with tempfile.TemporaryDirectory() as d:asyncio.run(asyncio.wait_for(call(Path(d)),30))

    def test_gateway_native_mcp(self):
        try:
            from mcp import ClientSession,StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError:self.skipTest("MCP extra not installed")
        import asyncio
        async def call():
            env={"PYTHONPATH":str(Path(__file__).resolve().parents[1])}
            params=StdioServerParameters(command=sys.executable,args=["-m","omega_agent_tools.orchestrator","mcp","serve"],env=env)
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    tools=await session.list_tools()
                    self.assertIn("omega_catalog",{t.name for t in tools.tools})
                    result=await session.call_tool("omega_catalog")
                    self.assertFalse(result.isError)
        asyncio.run(asyncio.wait_for(call(),20))
if __name__=="__main__":unittest.main()
