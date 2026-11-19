import re

from push_contempt_mcp import installa_skill


def test_le_skill_del_repo_hanno_frontmatter_valido():
    skill = installa_skill.skill_disponibili()
    assert {p.name for p in skill} >= {
        "upload-products",
        "optimize-product-seo",
        "competitor-inspiration",
        "improve-product-content",
        "write-blog-articles",
        "publish-and-organize",
        "shop-checkup",
        "backup-catalog",
    }
    for cartella in skill:
        testo = (cartella / "SKILL.md").read_text(encoding="utf-8")
        intestazione = re.match(r"^---\n(.*?)\n---\n", testo, re.S)
        assert intestazione, cartella
        campi = dict(r.split(": ", 1) for r in intestazione.group(1).splitlines())
        assert campi["name"] == cartella.name
        assert 50 < len(campi["description"]) < 1024


def test_tool_citati_nelle_skill_esistono():
    import asyncio

    from mcp import Client

    from push_contempt_mcp.server import mcp

    async def nomi():
        async with Client(mcp) as client:
            return {t.name for t in (await client.list_tools()).tools}

    esistenti = asyncio.run(nomi())
    for cartella in installa_skill.skill_disponibili():
        testo = (cartella / "SKILL.md").read_text(encoding="utf-8")
        citati = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)\(", testo))
        assert citati and citati <= esistenti, (cartella.name, citati - esistenti)


def test_installa_e_reinstalla_senza_toccare_altre_skill(tmp_path):
    altra = tmp_path / "altra-skill"
    altra.mkdir()
    (altra / "SKILL.md").write_text("mia")

    nomi = installa_skill.installa(tmp_path)
    (tmp_path / nomi[0] / "SKILL.md").write_text("vecchia")
    installa_skill.installa(tmp_path)

    assert (tmp_path / nomi[0] / "SKILL.md").read_text() != "vecchia"
    assert (altra / "SKILL.md").read_text() == "mia"
