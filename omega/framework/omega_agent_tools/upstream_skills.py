"""Reviewed, pinned adaptations of upstream skills. Local copy only; no install or execution."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

# The original bodies remain byte-identical in UPSTREAM-SKILL.md. The compact
# entrypoint preserves original frontmatter and uses a reviewed task-specific route.
RECIPES = {
"frontend-design": """Identify the subject, audience, real primary action, content and desired identity. Choose one coherent visual direction, type hierarchy, palette and layout that match the actual brief. Build functional responsive UI; avoid needless chrome, faux metrics or decorative labels. For imagery use rights-cleared relevant assets. Inspect the rendered page at mobile and desktop widths, keyboard focus, contrast, overflow and primary action. Fix concrete defects before delivery. Read the original design principles and process for high-ambition redesigns or if the first composition feels generic; do not indiscriminately load other design skills.""",
"doc-coauthoring": """Keep the upstream three-stage coauthoring process: establish audience, purpose, constraints, evidence and decision; agree a structure and refine sections; then test with a reader unfamiliar with the context. Ask only for missing decisions that change the draft. Preserve source facts, mark unresolved claims and revise concrete sections rather than reprinting the whole document each turn. In Japanese use natural register, precise particles and consistent terminology; in English prefer idiomatic concrete prose. For major proposals use the full reader-testing and refinement stages in the original. Do not imply independent reader testing if only self-review occurred.""",
"canvas-design": """Begin with a short visual philosophy that matches subject and intended audience. Derive composition, rhythm, scale, whitespace, color and typography from that philosophy. Create original artwork; use only necessary text and rights-cleared assets. Render requested PNG/PDF, inspect legibility, balance, margins, cropping and export dimensions; revise visual faults. Consult original canvas creation and multipage sections for complex posters, typography or print. Deliver the requested artifacts, not design commentary unless requested.""",
"gemini-frontend-design": """Select a visual identity tied to the specific brief. Choose the opening screen for the actual format (hero only when justified; dashboard or editor should prioritize work). Establish expressive typography, restrained UI, intentional imagery and motion with reduced-motion support. Deliver working UI, not a moodboard. Compare rendered desktop/mobile screens against brief, verify contrast, keyboard interaction, states and content. Resolve deficiencies before final. Use this skill as composition lead; consult Claude frontend principles only for unresolved design decisions, not duplicated full prompts.""",
"deep-research": """Scope timeframe, deliverable, evidence requirements and uncertainty. Partition broad work into disjoint source tracks; parallelize only when approved by the host/user and supported, otherwise execute bounded sequential tracks. Prefer primary sources; validate dates, units, definitions and counterevidence. Assign stable source IDs, distinguish retrieved excerpts from full-page verification; never invent citations or quotes. Stop at diminishing returns or configured budget, target consequential gaps once, and record unresolved contradictions. Synthesize in requested language with claim-linked citations and calibrated confidence; no fake subagents or verification. Read original workflow for expanded source-track orchestration.""",
"nano-banana-parallax": """Plan layers, occlusion, motion and contrast before generating. Establish subject-authentic style and a mobile-safe composition. Use user-authorized Gemini image generation and preserve actual alpha channels; if unavailable state the limitation and offer rights-cleared substitute assets without implying Gemini output. Keep 4K asset workflow, compositing, viewport/reduced-motion and pixel-contrast checks. Read original asset generation, stage engineering and prompt recipes before implementing any pipeline. Do not request or expose API keys in output or silently enable paid generation.""",
"claude-design": """Identify artifact type, audience, content and runtime capabilities; choose a composition before colors. Reuse the actual host's available tools and output a working standalone artifact, not a simulation of Claude's hosted UI. Keep one coherent direction through typography, spacing, motion and visuals. Apply responsive behavior, contrast, keyboard controls and functional prototype interactions. For decks use the upstream deck rules; for prototypes/variations use corresponding original sections. Run visual critique and real artifact test before completion; do not claim screenshot verification when unavailable. Avoid duplicate frontend guidance unless it resolves a specific defect.""",
"humanizer": """Preserve source meaning, viewpoint, voice, facts, named entities and intentional rhetorical patterns. Detect language and genre first. Japanese fiction: vary sentence endings and paragraph lengths organically; eliminate rote contrasts, repeated reactions and short-sentence/line-break inflation; maintain viewpoint knowledge, character-specific dialogue, sensory cause and effect, subtext, and scene progression. English fiction: favor idiomatic diction, concrete verbs, natural dialogue, viewpoint, sentence rhythm and selective detail; avoid generic intensifiers and translated-sounding syntax. For both, retain deliberate stylistic effects, do not invent opinions, experiences or facts in factual writing, and do not claim AI-authorship detection. For novel edits preserve canon, chapter boundary, character agency and requested density. Use a real user-owned sample when available. Edit only problematic passages, compare factual/continuity deltas, then re-read once. Read the original 34-pattern catalog when a full audit or detailed pattern diagnosis is requested.""",
"songwriting-and-ai-music": """Choose structure based on emotional turn and genre, not a default formula. Build hook and prosody together; Japanese mora, vowel flow and accent fit the melody; English stress, meter, natural rhyme and singability. Preserve emotional progression and character perspective. Avoid merely translating syllables; adapt with the intended meaning and meter. When producing generation prompts, separate lyrics/section tags from concise production direction (tempo, texture, arrangement, vocal character). Consult original rhyme, structure, phonetic and tool-specific sections on demand. Do not claim that an audio tool rendered or tested anything unless it did.""",
"creative-ideation": """Retain upstream routing: extract phase, domain and constraint; select a named method that addresses the actual bottleneck and consult its original method/reference file. Generate structurally distinct candidates, including one surprising but feasible direction. Avoid superficial adjective variations; compare against user goal, production cost and constraints, then revise selected candidate. For fiction use character objectives, consequences and causality; for visual design use composition and audience; for music use motif, timbre and arrangement. Do not force brainstorming when asked for execution.""",
"simple-english": """Use controlled English for technical instructions, not fiction or expressive copy. Classify procedure, description or warning. Keep approved vocabulary and consistent technical terms, active unambiguous verbs, clear referents and one action per step. Preserve units, part names, warnings and scope; do not weaken normative statements or invent steps. Consult the original rule catalog and vocabulary discipline before claiming an STE audit. Label simplified technical prose as such unless actual standards conformance has been verified. For Japanese-to-English, translate technical meaning and register before controlled-language checks.""",
"design-md": """Extract actual visual-system decisions: typography, color, spacing, components, interactions and accessibility. Produce canonical DESIGN.md tokens and rationale; preserve established tokens unless an explicit design revision requires change. Consult original section order and token types before authoring. If locally installed and approved, run the specified design.md lint/diff/export commands; do not fetch or run package code silently. Verify contrast and token references, report validation gaps, and only export formats requested. Prefer a token delta over re-sending the whole design system on every task.""",
"grounded-citations": """Maintain a source ledger with stable identifiers, URL, retrieval date, claim, source type and verification status. Cite the original primary evidence for material claims, cross-check key figures and record contradictions. Distinguish searchable excerpts from opened full text and direct quotes from paraphrase. Use original ledger tooling only if it exists and has been reviewed; otherwise maintain a manual structured ledger and do not claim script validation. For high-stakes claims open and check the source; mark gaps rather than filling from memory. Consult the full original procedure for multi-platform sweeps and fact-checking mode.""",
"research-paper-writing": """Treat research question, contribution, evidence and evaluation as the primary thread. Separate literature review, methods, experiments, results and limitations; maintain explicit evidence and experiment IDs. Read upstream phase-specific references before implementing experiments or preparing a submission; do not load the entire long paper pipeline for a one-section edit. Verify bibliographic metadata and actual citation support. Avoid fabricated results, p-values, citations or author claims. Use natural Japanese/English academic prose, consistent notation, uncertainty and reproducibility checks. Follow venue-specific requirements only after checking current official instructions."""
}

# Generated from the repository connector's pinned Git blobs (2026-12-19).
CATALOG = [{'repo': 'anthropics/skills', 'ref': 'c82f95bc9d46711013adb11f692bcd915f559ce0', 'path': 'skills/frontend-design/SKILL.md', 'sha': 'a5333457c414d20d625f307df945842c0952ecc3'}, {'repo': 'anthropics/skills', 'ref': 'c82f95bc9d46711013adb11f692bcd915f559ce0', 'path': 'skills/doc-coauthoring/SKILL.md', 'sha': 'a5a69839ef4a161131d80b6daef10037a9686f4a'}, {'repo': 'anthropics/skills', 'ref': 'c82f95bc9d46711013adb11f692bcd915f559ce0', 'path': 'skills/canvas-design/SKILL.md', 'sha': '9f63fee82de84cd4230e1d0e322247b61eb4c94c'}, {'repo': 'google-gemini/demolab', 'ref': '482f4ef68d6faf4daca4443aca7a63d073f8f21d', 'path': 'skills/gemini-frontend-design/SKILL.md', 'sha': 'a9dbdc92e08e7ba7dfba3f5cc00b077bf662e357'}, {'repo': 'google-gemini/demolab', 'ref': '482f4ef68d6faf4daca4443aca7a63d073f8f21d', 'path': 'skills/deep-research/SKILL.md', 'sha': '840a26b78cb9c270529560fe009b686b91e48b4c'}, {'repo': 'google-gemini/demolab', 'ref': '482f4ef68d6faf4daca4443aca7a63d073f8f21d', 'path': 'skills/nano-banana-parallax/SKILL.md', 'sha': '97f81a657c609f87b12313172f8cad823d2f7558'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'skills/creative/claude-design/SKILL.md', 'sha': '1e6382d9ea632998b9d90559977d9f4c18a7f41e'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'skills/creative/humanizer/SKILL.md', 'sha': '74510278b1606a7b59214f42c358f0c5822b286b'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'skills/creative/songwriting-and-ai-music/SKILL.md', 'sha': '148e3d3e3b46cbfc3ab7117ce154aa23febe308b'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'optional-skills/creative/creative-ideation/SKILL.md', 'sha': '003f7f49781a6bb0a092315be1eb2ad19392e509'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'optional-skills/creative/simple-english/SKILL.md', 'sha': '251051f0bfa6b04a7a6a97652868fccf44b20415'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'optional-skills/creative/design-md/SKILL.md', 'sha': 'e8f56a1f3e508d25f64988771e76aead1c08914d'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'skills/research/grounded-citations/SKILL.md', 'sha': '5997f97d970ded7423985bd4d1f101f33854cf11'}, {'repo': 'NousResearch/hermes-agent', 'ref': '050b618bfbc732d0c5c8ad3994a3bd121758d752', 'path': 'optional-skills/research/research-paper-writing/SKILL.md', 'sha': 'c04be5fba3283806357b53140147a3187ee70b20'}]

def blob_sha(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def catalog():
    return [{**entry,"name":Path(entry["path"]).parent.name,
             "distribution":"reviewed local adaptation; preserve upstream licenses and attribution"}
            for entry in CATALOG]

def transform(entry, original):
    if blob_sha(original)!=entry["sha"]:
        raise ValueError("Upstream changed; review and pin the new source before applying")
    source=original.decode("utf-8")
    match=re.match(r"\A(---\r?\n.*?\r?\n---\r?\n)",source,re.S)
    if not match:raise ValueError("Unsupported upstream frontmatter")
    name=Path(entry["path"]).parent.name
    header=match.group(1)
    body=f"""
# {name} — Zenith Agent optimized upstream edition

Modified from {entry['repo']} at {entry['ref']}, path `{entry['path']}`.
Original author, metadata and license are retained; this is not a vendor release.

## Task route (load first)

{RECIPES[name]}

## Progressive disclosure

The complete original is preserved in `UPSTREAM-SKILL.md` (Git blob `{entry['sha']}`).
Read the relevant original sections and existing references/scripts before running its
specialized workflows. The compact route does not replace tool-specific instructions,
precedence rules, license conditions, or required checks. If the task is complex or
the abbreviated route is insufficient, load the corresponding original sections.
Never invent unavailable tools or run unreviewed scripts. Report unavailable checks.
"""
    return (header+body).encode("utf-8")

def optimize(source, output, repository, names=(), apply=False):
    root=Path(source)
    dest=Path(output)
    if root.is_symlink() or not root.is_dir():raise ValueError("Source must be a reviewed local upstream checkout")
    root=root.resolve()
    if dest.exists() or dest.is_symlink():raise ValueError("Output must be new")
    if dest.resolve().is_relative_to(root):raise ValueError("Output must be outside the source checkout")
    selected=[x for x in catalog() if x["repo"]==repository and (not names or x["name"] in names)]
    if not selected or set(names)-{x["name"] for x in selected}:raise ValueError("Unknown reviewed skill for this repository")
    prepared=[];reports=[]
    for entry in selected:
        path=root/entry["path"]
        if not path.is_file() or any(p.is_symlink() for p in [path,*path.parents] if p==root or root in p.parents):
            raise ValueError(f"Missing or unsafe pinned source: {entry['path']}")
        if path.stat().st_size>1024*1024:raise ValueError("Source skill too large")
        original=path.read_bytes()
        optimized=transform(entry,original)
        files={}
        for p in path.parent.rglob("*"):
            if p.is_symlink():raise ValueError(f"Symlink in skill: {p}")
            if p.is_dir():continue
            if not p.is_file() or p.stat().st_size>16*1024*1024:raise ValueError("Unsupported resource")
            rel=p.relative_to(path.parent)
            if rel == Path("UPSTREAM-SKILL.md") or rel==Path("zenith-provenance.json"):raise ValueError("Source already modified")
            files[rel]=p
        for license_name in ("LICENSE","LICENSE.txt","LICENSE.md","NOTICE","NOTICE.txt","COPYING"):
            p=root/license_name
            if p.is_file():
                if p.is_symlink() or p.stat().st_size>1024*1024:raise ValueError("Unsafe license")
                files[Path("UPSTREAM-REPO-"+license_name) if Path(license_name) in files else Path(license_name)]=p
        if sum(p.stat().st_size for p in files.values())>128*1024*1024:raise ValueError("Resource budget exceeded")
        report={**entry,"source_bytes":len(original),"entrypoint_bytes":len(optimized),
                "entrypoint_byte_reduction_pct":round(100*(1-len(optimized)/len(original)),2),
                "original_sha256":hashlib.sha256(original).hexdigest(),"optimized_sha256":hashlib.sha256(optimized).hexdigest(),
                "resources":len(files)-1,"status":"local adaptation; review before installation"}
        prepared.append((entry,files,original,optimized,report));reports.append(report)
    if apply:
        dest.mkdir(parents=True,mode=0o700)
        for entry,files,original,optimized,report in prepared:
            folder=dest/entry["name"];folder.mkdir()
            total=0
            for rel,p in files.items():
                if rel==Path("SKILL.md"):continue
                total+=p.stat().st_size
                if total>128*1024*1024:raise ValueError("Resource budget exceeded")
                target=folder/rel;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(p.read_bytes())
            (folder/"UPSTREAM-SKILL.md").write_bytes(original)
            (folder/"SKILL.md").write_bytes(optimized)
            (folder/"zenith-provenance.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return {"applied":apply,"repository":repository,"skills":reports,
            "note":"UTF-8 entrypoint size, not tokenizer or API billing measurement; reading original adds context"}
