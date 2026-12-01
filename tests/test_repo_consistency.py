"""Repository structural, legal-consistency, and privacy-claim tests."""

import json
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_frontmatter(text: str) -> dict[str, str]:
    assert text.startswith("---\n"), "Missing YAML frontmatter start delimiter"
    end_idx = text.find("\n---", 4)
    assert end_idx != -1, "Missing YAML frontmatter end delimiter"
    block = text[4:end_idx]
    data: dict[str, str] = {}
    for line in block.splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            data[key.strip()] = val.strip()
    return data


def _gemini_dir() -> Path | None:
    for candidate in (".gemini", "dot-gemini"):
        path = REPO_ROOT / candidate
        if path.is_dir():
            return path
    return None


def _gemini_doc() -> Path | None:
    for candidate in ("GEMINI.md", "GEMINI.md"):
        path = REPO_ROOT / candidate
        if path.is_file():
            return path
    return None


def test_plugin_json_and_changelog_version_match():
    plugin = json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    for key in ("name", "version", "description"):
        assert key in plugin and isinstance(plugin[key], str) and plugin[key]
    if "repository" in plugin:
        assert isinstance(plugin["repository"], str)

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(r"^## \[([0-9]+\.[0-9]+\.[0-9]+[^\]]*)\]", changelog, re.MULTILINE)
    assert match is not None, "No semver release heading found in CHANGELOG.md"
    assert plugin["version"] == match.group(1)


def test_agent_frontmatter_and_tools():
    expected_agents = ("reader", "format", "drafter", "verifier", "refiner", "overseer")
    for agent in expected_agents:
        path = REPO_ROOT / "agents" / agent / f"{agent}.md"
        assert path.is_file(), f"Missing agent spec: {path}"
        text = path.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        assert fm.get("name") == agent
        assert fm.get("description")
        tools = {t.strip() for t in fm.get("allowed-tools", "").split(",") if t.strip()}
        assert "Read" in tools
        assert "pair_md_to_docx.sh" in text

        if agent == "reader":
            assert "Write" in tools, "Reader must declare Write to output case-facts.md"
        if agent == "verifier":
            assert "Edit" not in tools, "Verifier must not mutate draft-v1.md"

    overseer_text = (REPO_ROOT / "agents" / "overseer" / "overseer.md").read_text(encoding="utf-8")
    assert "draft-v2.md" in overseer_text
    assert "final-draft.md" in overseer_text

    refiner_text = (REPO_ROOT / "agents" / "refiner" / "refiner.md").read_text(encoding="utf-8")
    assert "Times New Roman 14 pt" in refiner_text
    assert "Times New Roman 12 pt" not in refiner_text


def test_gemini_toml_commands_and_docs():
    gdir = _gemini_dir()
    assert gdir is not None, "Missing .gemini or dot-gemini directory"
    commands_dir = gdir / "commands"
    toml_files = sorted(commands_dir.glob("*.toml"))
    assert len(toml_files) == 7

    for path in toml_files:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
        assert isinstance(parsed.get("description"), str) and parsed["description"]
        prompt = parsed.get("prompt", "")
        assert isinstance(prompt, str) and prompt
        for forbidden in ("bench-config.md", "state-config.md", "{{bench_config", "ailawfirm-india"):
            assert forbidden not in prompt, f"Forbidden token {forbidden!r} in {path}"
            assert forbidden not in parsed["description"], f"Forbidden token {forbidden!r} in {path} description"

    gdoc = _gemini_doc()
    assert gdoc is not None
    gdoc_text = gdoc.read_text(encoding="utf-8")
    for forbidden in ("bench-config.md", "state-config.md", "{{bench_config", "ailawfirm-india", "`.claude/`"):
        assert forbidden not in gdoc_text, f"Forbidden token {forbidden!r} in {gdoc.name}"

    readme_gemini = (REPO_ROOT / "README_GEMINI.md").read_text(encoding="utf-8")
    for forbidden in ("state-config.md", "ailawfirm-india", "`CLAUDE.md`"):
        assert forbidden not in readme_gemini


def test_skills_and_exemplars_consistency():
    skill_files = sorted((REPO_ROOT / "skills").glob("*/SKILL.md"))
    assert len(skill_files) == 13
    for path in skill_files:
        text = path.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        assert fm.get("name")
        assert fm.get("description")
        assert "HON BLE" not in text, f"Stripped apostrophe typo in {path}"
        assert "Under Certificate of Posting" not in text, f"Discontinued UPC reference in {path}"
        assert "UPC receipt" not in text, f"Discontinued UPC reference in {path}"

    maharashtra = (REPO_ROOT / "state-config" / "exemplars" / "maharashtra.md").read_text(encoding="utf-8")
    assert "[bench city]" not in maharashtra
    assert "| 16(1)(e) | Unlawful sub-letting" in maharashtra
    assert "| 16(1)(b) | Erection of permanent structure" in maharashtra

    delhi = (REPO_ROOT / "state-config" / "exemplars" / "delhi.md").read_text(encoding="utf-8")
    assert "| 14(1)(d) | Non-residence for 6 months" in delhi
    assert "| 14(1)(g) | Building / re-building" in delhi
    assert "| 14(1)(h) | Tenant acquired other residence" in delhi
    assert "| 14(1)(j) | Substantial damage" in delhi

    up = (REPO_ROOT / "state-config" / "exemplars" / "uttar-pradesh.md").read_text(encoding="utf-8")
    assert "| 20(2)(e) | Sub-letting" in up

    tn = (REPO_ROOT / "state-config" / "exemplars" / "tamil-nadu.md").read_text(encoding="utf-8")
    assert "BEFORE THE RENT COURT" in tn

    wb = (REPO_ROOT / "state-config" / "exemplars" / "west-bengal.md").read_text(encoding="utf-8")
    assert "CIVIL JUDGE (JUNIOR DIVISION)" in wb

    common = (REPO_ROOT / "skills" / "_drafting_common" / "SKILL.md").read_text(encoding="utf-8")
    assert "Article 61" not in common
    assert "<case-type>_draft-v<N>_<YYYY-MM-DD>.docx" not in common

    non_payment = (REPO_ROOT / "skills" / "eviction-non-payment-of-rent-draft" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "Order VIII Rule 10 CPC" not in non_payment


def test_no_false_privacy_claims():
    files_to_check = [
        REPO_ROOT / "README.md",
        REPO_ROOT / "PRIVACY.md",
        REPO_ROOT / "NOTICE.md",
        REPO_ROOT / "README_GEMINI.md",
        REPO_ROOT / "skills" / "_drafting_common" / "SKILL.md",
        *sorted((REPO_ROOT / "agents").glob("*/*.md")),
    ]
    forbidden_claims = (
        "never leaves your machine",
        "cloud llm vendors never see",
        "desanitize()",
        "the underlying ai runtime never holds raw",
        "the underlying ai never holds real values",
        "runs entirely on the user's machine",
        "in-memory token map that never touches disk",
    )
    for path in files_to_check:
        lowered = path.read_text(encoding="utf-8").lower()
        for phrase in forbidden_claims:
            assert phrase not in lowered, f"False privacy claim {phrase!r} found in {path}"
