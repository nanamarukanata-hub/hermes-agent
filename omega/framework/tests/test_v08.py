import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from omega_agent_tools import catalog_runtime as c,resource_locks as r,hooks,compat,providers,quality,independent,orchestrator as o
from omega_agent_tools.upstream_skills import blob_sha
class SourceTests(unittest.TestCase):
    def test_locks_cover_all(self):
        rows=c.entries();self.assertEqual(len(rows),828);self.assertEqual(len(r.locks()),827)
        self.assertTrue(all(r.expected(x)["files"]>=1 for x in rows))
    def test_extract_preserves_small_and_prioritizes(self):
        small="# Short\nHello"
        text,ids,complete=c.compact_route(small,c.split_sections(small))
        self.assertEqual(text,small);self.assertTrue(complete)
        big="# Introduction\n"+("A"*5000)+"\n## Mandatory security\nDo not upload secrets.\n## Installation\n"+("B"*5000)+"\n## Workflow\nUse the original exact syntax.\n"
        route,ids,complete=c.compact_route(big,c.split_sections(big),"security workflow")
        self.assertLessEqual(len(route.encode()),4600);self.assertFalse(complete);self.assertIn("Do not upload secrets",route);self.assertIn("Use the original exact syntax",route)
        self.assertEqual("".join(x[2] for x in c.split_sections(big)),big)
    def test_resource_verification_real_git_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.DEVNULL).decode().strip()
            git("init","-q");base=root/"skills"/"test";base.mkdir(parents=True);orig=base/"SKILL.md";res=base/"reference.txt";orig.write_text("# Test");res.write_text("resource")
            git("add",".");git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
            pin=git("rev-parse","HEAD");row={"id":"fixture","repo":"fixture/repo","ref":pin,"path":"skills/test/SKILL.md","sha":blob_sha(b"# Test")}
            tree=r._git_tree(root,pin,"skills/test");expected={"files":len(tree),"digest":r.tree_digest(tree),"known_bytes":100,"nonregular":0}
            with patch.object(r,"expected",return_value=expected):
                report=r.verify(row,root);self.assertTrue(report["complete"]);self.assertEqual(report["content_verified"],2)
                res.write_text("tampered");self.assertFalse(r.verify(row,root)["complete"])
                res.write_text("resource");(base/"untracked.txt").write_text("extra")
                self.assertFalse(r.verify(row,root)["complete"])
    def test_bad_tree_reject(self):
        with tempfile.TemporaryDirectory() as d,patch.object(r,"expected",return_value={"files":1,"digest":"bad","known_bytes":1}),patch.object(r,"_git_tree",return_value=[]):
            with self.assertRaisesRegex(ValueError,"tree mismatch"):r.verify({"id":"x","path":"a/b/SKILL.md","ref":"a"*40},d)
class HookTests(unittest.TestCase):
    def test_denied_no_file_change_and_warning(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"hooks.json"
            p.write_text(json.dumps({"schema":1,"rules":[{"id":"protect","event":"before","tool":"write_file","path":"important.txt","action":"deny"},{"id":"note","event":"after","tool":"read_file","action":"warn"}]}))
            config=hooks.load(p);work=independent.Workspace(root,True,hooks=config)
            file=root/"important.txt";file.write_text("original")
            with self.assertRaisesRegex(independent.AgentError,"denied"):work.invoke("write_file",{"path":"./important.txt","text":"modified","expected_sha256":independent.sha("original")})
            self.assertEqual(file.read_text(),"original");self.assertEqual(work.invoke("read_file",{"path":"important.txt"})["text"],"original")
            self.assertEqual([x["id"] for x in work.hook_events],["protect","note"])
    def test_after_deny_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"h.json";p.write_text(json.dumps({"schema":1,"rules":[{"id":"bad","event":"after","tool":"*","action":"deny"}]}))
            with self.assertRaises(hooks.HookError):hooks.load(p)
    def test_hook_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"h.json";p.write_text('{"schema":1,"rules":[]}')
            with contextlib.redirect_stdout(io.StringIO()) as out:self.assertEqual(o.main(["/hooks","validate",str(p)]),0)
            self.assertTrue(json.loads(out.getvalue())["valid"])
class ApiAndScheduleTests(unittest.TestCase):
    def test_cloudflare_endpoint_and_paid_guard(self):
        with patch.dict(os.environ,{"CLOUDFLARE_ACCOUNT_ID":"a"*32},clear=True):
            self.assertIn("/accounts/"+("a"*32)+"/ai/v1/chat/completions",providers.endpoint("cloudflare"))
            with self.assertRaises(providers.ProviderError):providers.model_for("cloudflare","@cf/meta/llama-3.1-8b-instruct")
            self.assertEqual(providers.model_for("cloudflare","@cf/meta/llama-3.1-8b-instruct",True),"@cf/meta/llama-3.1-8b-instruct")
            with self.assertRaises(providers.ProviderError):providers.model_for("cloudflare","openai/gpt-5",True)
        with patch.dict(os.environ,{"CLOUDFLARE_ACCOUNT_ID":"../../bad"},clear=True):
            with self.assertRaises(providers.ProviderError):providers.endpoint("cloudflare")
    def test_native_explicit_model(self):
        plan=quality.native_run(["opencode"],["reasoning"],models={"opencode":"opencode/tidepool-alpha-free"})
        self.assertEqual(plan["requested_models"]["opencode"],"opencode/tidepool-alpha-free")
        with self.assertRaises(ValueError):quality.native_run(["codex"],models={"opencode":"x"})
    def test_schedule_preview_and_run(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"queue.json";dst=Path(d)/"result.json"
            data=compat.schedule_create(src,"2026-12-19T09:00:00Z","draft",None,True);ident=data["jobs"][0]["id"];now="2026-12-19T10:00:00Z"
            self.assertFalse(compat.schedule_run(src,ident,dst,"openrouter",now=now)["executed"]);self.assertFalse(dst.exists())
            with self.assertRaisesRegex(ValueError,"share-task"):compat.schedule_run(src,ident,dst,"openrouter",now=now,execute=True)
            with patch.dict(os.environ,{"OPENROUTER_API_KEY":"fixture"}):
                report=compat.schedule_run(src,ident,dst,"openrouter",now=now,execute=True,share_task=True,query=lambda *a,**kw:{"output":"draft","usage":{"total_tokens":10}})
            self.assertEqual(report["status"],"ok");self.assertTrue(report["jobs"][0]["completed"])
            self.assertFalse(json.loads(src.read_text())["jobs"][0]["completed"]);self.assertEqual(compat.schedule_due(dst,now)["due"],[])
if __name__=="__main__":unittest.main()
