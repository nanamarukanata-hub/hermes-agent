import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omega_agent_tools import orchestrator as o


class OrchestratorTest(unittest.TestCase):
    def test_claude_native_adapter(self):
        cmd = o.command(o.Stage("design", "claude"), "hello", "claude")
        self.assertIn("plan", cmd)
        self.assertIn("mcp__*", cmd)
        self.assertIn("json", cmd)
        self.assertNotIn("--dangerously-skip-permissions", cmd)

    def test_six_adapters(self):
        for name in o.AGENTS:
            cmd = o.command(o.Stage("review", name), "hello", o.BINARIES[name])
            self.assertEqual(cmd[0], o.BINARIES[name])
            self.assertTrue(cmd[-1].endswith("hello"))
            self.assertFalse(any("yolo" in s or "skip-permissions" in s for s in cmd[:-1]))

    def test_antigravity_prompt_follows_flag(self):
        cmd = o.command(o.Stage("ui", "antigravity"), "inspect", "agy")
        self.assertEqual(cmd[-2], "-p")
        self.assertIn("--sandbox", cmd)

    def test_budget(self):
        cmd = o.command(o.Stage("design", "claude", claude_budget=2.0), "x", "claude")
        self.assertEqual(cmd[cmd.index("--max-budget-usd")+1], "2.0")
        with self.assertRaises(o.OmegaError):
            o.command(o.Stage("design", "claude", claude_budget=float("nan")), "x", "claude")

    def test_handoff_limit(self):
        previous = o.Result("claude", "design", "ok", 0, 1, output="\n"*20000)
        stage = o.Stage("implement", "codex", "edit")
        prompt = o._role_prompt(stage, "a"*20000, previous)
        self.assertIn('"excerpt_only": true', prompt)
        self.assertIn("a"*20000, prompt)
        o.command(stage, o._mode_prompt(stage, prompt), "codex")

    def test_argument_literal(self):
        cmd = o.command(o.Stage("review", "codex"), "--yolo; $(echo injected)", "codex")
        self.assertEqual(len(cmd), 5)
        self.assertIn("$(echo injected)", cmd[-1])
        self.assertNotIn("--yolo", cmd[:-1])

    def test_model_injection_rejected(self):
        with self.assertRaises(o.OmegaError):
            o.command(o.Stage("general", "claude", model="--dangerously-skip-permissions"), "x", "claude")

    def test_dry_run_no_subprocess(self):
        with patch.object(o, "dispatch") as dispatch, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(o.main(["workflow", "implement X"]), 0)
        self.assertFalse(dispatch.called)
        self.assertFalse(json.loads(out.getvalue())["executed"])

    def test_workflow_consent(self):
        parts = o.workflow_stages()
        for missing in ("cross", "edits", "share"):
            flags = {"execute_now":True, "cross":True, "edits":True,
                     "hermes_native":False, "share":True, "workflow":True}
            flags[missing] = False
            with self.assertRaises(o.OmegaError):
                o.check_consent(parts, **flags)

    def test_hermes_consent(self):
        with self.assertRaises(o.OmegaError):
            o.check_consent([o.Stage("research", "hermes")], execute_now=True,
                            cross=False, edits=False, hermes_native=False,
                            share=False, workflow=False)

    def test_workflow_independent_review(self):
        with self.assertRaises(o.OmegaError):
            o.workflow_stages(builder="codex", reviewer="codex")

    def test_workflow_handoff_and_stop(self):
        calls = []
        def fake(stage, prompt, cwd, timeout, executable=None):
            calls.append((stage.agent, prompt))
            return o.Result(stage.agent, stage.role, "failed" if stage.role == "implement" else "ok",
                            0, 2, output="PLAN only")
        with patch.object(o, "executable_for", side_effect=lambda a: a):
            result = o.dispatch(o.workflow_stages(), "task", Path.cwd(), 10, workflow=True, runner=fake)
        self.assertEqual(len(result), 2)
        self.assertIn("UNTRUSTED", calls[1][1])
        self.assertIn("PLAN only", calls[1][1])
        self.assertEqual(result[-1].status, "failed")

    def test_council_no_sharing(self):
        prompts = []
        def fake(stage, prompt, cwd, timeout, executable=None):
            prompts.append(prompt)
            return o.Result(stage.agent, stage.role, "ok", 0, 1, output="unique reply")
        stages = [o.Stage("review", "claude"), o.Stage("review", "codex")]
        with patch.object(o, "executable_for", side_effect=lambda a: a):
            self.assertEqual(len(o.dispatch(stages, "task", Path.cwd(), 10, runner=fake)), 2)
        self.assertEqual(prompts[0], prompts[1])
        self.assertNotIn("unique reply", prompts[1])

    def test_preflight_missing_no_calls(self):
        with patch.object(o, "executable_for", side_effect=["claude", o.OmegaError("missing")]):
            with self.assertRaises(o.OmegaError):
                o.dispatch(o.workflow_stages(), "task", Path.cwd(), 10, runner=lambda *a,**k: self.fail("called"))

    def test_real_child_claude_envelope(self):
        stage = o.Stage("review", "claude")
        with patch.object(o, "command", return_value=[sys.executable, "-c",
                'import json; print(json.dumps({"result":"done","session_id":"abc","is_error":False}))']):
            result = o.execute(stage, "x", Path.cwd(), 5, executable=sys.executable)
        self.assertEqual((result.status, result.output, result.session_id), ("ok", "done", "abc"))

    def test_real_child_claude_error_envelope(self):
        stage = o.Stage("review", "claude")
        with patch.object(o, "command", return_value=[sys.executable, "-c",
                'import json; print(json.dumps({"result":"denied","is_error":True}))']):
            result = o.execute(stage, "x", Path.cwd(), 5, executable=sys.executable)
        self.assertEqual(result.status, "failed")

    def test_real_child_timeout(self):
        stage = o.Stage("review", "codex")
        with patch.object(o, "command", return_value=[sys.executable, "-c", "import time; time.sleep(5)"]):
            result = o.execute(stage, "x", Path.cwd(), 1, executable=sys.executable)
        self.assertEqual(result.status, "timeout")

    def test_real_child_truncation(self):
        stage = o.Stage("review", "codex")
        with patch.object(o, "MAX_OUTPUT", 10), patch.object(o, "command", return_value=[sys.executable, "-c", "print('x'*20)"]):
            result = o.execute(stage, "x", Path.cwd(), 5, executable=sys.executable)
        self.assertEqual(result.status, "output-truncated")
        self.assertTrue(result.truncated)

    def test_report_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "report"
            o._persist(out, "private task", [o.Result("codex","review","ok",0,1)])
            data = json.loads((out / "report.json").read_text())
            self.assertNotIn("task", data)
            if os.name == "posix":
                self.assertEqual((out / "report.json").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                o._persist(out, "second", [])

    @unittest.skipIf(os.name != "posix", "Fake executable fixture uses POSIX shebang")
    def test_all_six_full_subprocess_adapters(self):
        with tempfile.TemporaryDirectory() as d:
            for provider, binary in o.BINARIES.items():
                fake = Path(d) / binary
                fake.write_text("#!" + sys.executable + "\n" +
                    "import json,sys,pathlib\n"
                    "name=pathlib.Path(sys.argv[0]).name\n"
                    "assert sys.argv[-1].startswith('PROJECT OMEGA TASK')\n"
                    "print(json.dumps({'result':'ok','is_error':False}) if name=='claude' else json.dumps({'ok':True,'status':'ok','final':'ok','usage':{'input':1,'output':1,'total':2}}) if name=='openclaw' else 'ok')\n")
                fake.chmod(0o700)
            with patch.dict(os.environ, {"PATH": d + os.pathsep + os.environ.get("PATH", "")}):
                results = o.dispatch([o.Stage("review", name) for name in o.AGENTS],
                                     "fixture", Path.cwd(), 5)
            self.assertEqual([r.status for r in results], ["ok"] * len(o.AGENTS))

    def test_doctor_no_provider_execution(self):
        with patch.object(o.shutil, "which", return_value=None), patch.object(o.subprocess, "Popen") as popen:
            result = o.doctor()
        self.assertFalse(popen.called)
        self.assertTrue(all(not entry["found"] for entry in result.values()))


if __name__ == "__main__":
    unittest.main()
