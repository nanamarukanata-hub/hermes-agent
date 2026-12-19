import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omega_agent_tools import active_skills, catalog_runtime, resource_locks, context, independent, terminal
from omega_agent_tools import orchestrator as orch

class TerminalTests(unittest.TestCase):
    def test_responsive_dashboard_and_ansi(self):
        data={"version":"0.9.0","agents":{name:{"found":False} for name in orch.AGENTS},
              "apis":{"openrouter":{"credential_configured":False,"policy":"free-model"},
                      "lmstudio":{"credential_configured":None,"policy":"local"}}}
        for width in (24,40,80,120):
            text=terminal.dashboard(data,width)
            self.assertTrue(all(terminal.cells(s)<=width for s in text.splitlines()),text)
            self.assertIn("MISSING",text)
            self.assertIn("not tested",text.replace("\n"," "))
            self.assertNotIn("\x1b",text)
        self.assertIn("\x1b[",terminal.dashboard(data,80,True))
    def test_json_and_slash(self):
        for argv in (["dashboard","--json"],["--json","dashboard"],["--json","/dashboard"]):
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(orch.main(argv),0)
                result=json.loads(stream.getvalue())
                self.assertFalse(result["network_checked"])
                self.assertEqual(set(result["agents"]),set(orch.AGENTS))
    def test_no_color(self):
        with patch.dict(os.environ,{"NO_COLOR":""}):
            self.assertFalse(terminal.use_color(type("TTY",(),{"isatty":lambda self:True})()))
    def test_console_rejects_nested_and_searches(self):
        with patch("builtins.input",side_effect=[":commands review","console",":quit"]), contextlib.redirect_stdout(io.StringIO()) as stdout,contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(terminal.console(True),0)
            self.assertIn("/ultrareview",stdout.getvalue())
            self.assertIn("Nested console",stderr.getvalue())

class Optimizations(unittest.TestCase):
    def test_cache_invalidation_and_mutation(self):
        with tempfile.TemporaryDirectory() as d,patch.object(catalog_runtime,"ROOT",Path(d)):
            p=Path(d)/"one.json"
            base={"repo":"sample/repo","ref":"a"*40,"scope":"test","rows":[["a/SKILL.md","b"*40,1]]}
            p.write_text(json.dumps(base))
            first=catalog_runtime.entries()
            first[0]["id"]="corrupted"
            self.assertNotEqual(catalog_runtime.entries()[0]["id"],"corrupted")
            base["rows"].append(["b/SKILL.md","c"*40,2]);p.write_text(json.dumps(base))
            self.assertEqual(len(catalog_runtime.entries()),2)
    def test_lock_cache_copy(self):
        rows=resource_locks.locks();key=next(iter(rows));rows[key]["files"]=-1
        self.assertGreaterEqual(resource_locks.locks()[key]["files"],0)
    def test_all_official_source_bytes_preserved(self):
        for row in active_skills.registry():
            if row["bundled"]:
                item=active_skills.activate(row["qualified_name"])
                self.assertEqual("".join(x[2] for x in item.sections),item.original)
    def test_long_multibyte_context(self):
        text="日本語𠮷"*16000
        chunks=list(context._chunks(text))
        self.assertEqual("".join(c[2] for c in chunks),text)
        self.assertTrue(all(len(c[2].encode())<=2048 for c in chunks))
    def test_compaction_retains_latest_ids_and_fair_budget(self):
        messages=[{"role":"system","content":"s"},{"role":"user","content":"task"},
                  {"role":"assistant","tool_calls":[{"id":"a"},{"id":"b"}],"content":None},
                  {"role":"tool","tool_call_id":"a","content":'日本語"\\'*20000},
                  {"role":"tool","tool_call_id":"b","content":"b"*20000}]
        result=independent._compact(messages,16000)
        self.assertLessEqual(independent._message_bytes(result),16000)
        self.assertEqual([m["tool_call_id"] for m in result if m["role"]=="tool"],["a","b"])
        self.assertTrue(all(len(m["content"])>100 for m in result if m["role"]=="tool"))
