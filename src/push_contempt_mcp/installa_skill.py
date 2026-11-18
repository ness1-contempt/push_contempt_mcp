"""Install the skills shipped in the repo's `skills/` folder for Claude Code.

    uv run push_contempt_mcp_install_skills              # into ~/.claude/skills
    uv run push_contempt_mcp_install_skills <folder>     # e.g. .claude/skills of a project

Each skill is a folder with a SKILL.md: an existing copy is replaced, so running it again after
`git pull` updates the skills. Other skills in the destination are not touched.
"""

import shutil
import sys
from pathlib import Path

CARTELLA_SKILL = Path(__file__).resolve().parents[2] / "skills"


def skill_disponibili(origine: Path = CARTELLA_SKILL) -> list[Path]:
    """The skill folders shipped with the server (those containing a SKILL.md)."""
    return sorted(p for p in origine.iterdir() if (p / "SKILL.md").is_file())


def installa(destinazione: Path, origine: Path = CARTELLA_SKILL) -> list[str]:
    """Copy every skill into `destinazione`, replacing older copies. Returns their names."""
    destinazione.mkdir(parents=True, exist_ok=True)
    installate = []
    for skill in skill_disponibili(origine):
        bersaglio = destinazione / skill.name
        if bersaglio.exists():
            shutil.rmtree(bersaglio)
        shutil.copytree(skill, bersaglio)
        installate.append(skill.name)
    return installate


def main() -> None:
    destinazione = (
        Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path.home() / ".claude" / "skills"
    )
    nomi = installa(destinazione)
    print(f"{len(nomi)} skills installed in {destinazione}: {', '.join(nomi)}")
    print("Restart Claude Code to load them.")
