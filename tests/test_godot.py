"""Godot / GDScript support: tags, autoload + res:// links, scenes, scanning."""

from __future__ import annotations

from pathlib import Path

import pytest

from privrepomap import godot
from privrepomap.filescan import find_src_files, is_secret_file, read_text
from privrepomap.repomap import RepoMap

_QUIET = {"info": lambda *a: None, "warning": lambda *a: None, "error": lambda *a: None}


@pytest.fixture()
def godot_repo(tmp_path: Path) -> Path:
    """A tiny Godot 4 project nested one level below the repo root."""
    proj = tmp_path / "game"
    (proj / "scripts").mkdir(parents=True)
    (proj / "scenes").mkdir()
    (proj / ".godot").mkdir()
    (proj / "project.godot").write_text(
        '[application]\n\nconfig/name="Mini"\n\n'
        '[autoload]\n\nGame="*res://scripts/game.gd"\n\n[display]\n',
        encoding="utf-8",
    )
    (proj / "scripts" / "game.gd").write_text(
        "extends Node\n"
        "signal message(text: String)\n"
        "const MAX_HP := 10\n"
        "enum Phase { TAVERN, DUNGEON }\n"
        "var score := 0\n"
        "func now() -> float:\n"
        "\tvar local_tmp := 1.0\n"
        "\treturn local_tmp\n",
        encoding="utf-8",
    )
    (proj / "scripts" / "rpg.gd").write_text(
        "class_name Rpg\n"
        "extends RefCounted\n"
        "const ATTR_CAP := 5\n"
        "static func roll(v: Viking) -> int:\n"
        "\treturn ATTR_CAP\n",
        encoding="utf-8",
    )
    (proj / "scripts" / "viking.gd").write_text(
        "class_name Viking\n"
        "extends CharacterBody3D\n"
        'const Fx = preload("res://scripts/fx.gd")\n'
        "@export var speed: float = 4.0\n"
        "class Pack:\n"
        "\tvar slots := 3\n"
        "func _ready() -> void:\n"
        "\tvar t := Game.now()\n"
        "\tvar cap := Rpg.ATTR_CAP\n"
        "\tGame.message.emit('hi')\n"
        "func _on_pressed() -> void:\n"
        "\tpass\n",
        encoding="utf-8",
    )
    (proj / "scripts" / "fx.gd").write_text(
        "extends Node\nfunc spark() -> void:\n\tpass\n", encoding="utf-8"
    )
    (proj / "scenes" / "main.tscn").write_text(
        '[gd_scene load_steps=2 format=3 uid="uid://abc"]\n\n'
        '[ext_resource type="Script" path="res://scripts/viking.gd" id="1_v"]\n\n'
        '[node name="Main" type="Node3D"]\nscript = ExtResource("1_v")\n\n'
        '[connection signal="pressed" from="Btn" to="." method="_on_pressed"]\n',
        encoding="utf-8",
    )
    # Editor sidecars that must not be scanned.
    (proj / "scripts" / "game.gd.uid").write_text("uid://xyz\n", encoding="utf-8")
    (proj / "icon.svg.import").write_text('[remap]\nimporter="texture"\n', encoding="utf-8")
    (proj / ".godot" / "cache.gd").write_text("func cached():\n\tpass\n", encoding="utf-8")
    return tmp_path


def _tags(root: Path, rel: str):
    mapper = RepoMap(root=str(root), file_reader_func=read_text, output_handler_funcs=_QUIET)
    return mapper.get_tags(str(root / rel), rel)


def _names(tags, kind):
    return {t.name for t in tags if t.kind == kind}


def test_gdscript_definitions(godot_repo):
    game = _tags(godot_repo, "game/scripts/game.gd")
    defs = _names(game, "def")
    assert {"message", "MAX_HP", "Phase", "TAVERN", "DUNGEON", "score", "now"} <= defs
    assert "local_tmp" not in defs  # function locals are not definitions

    viking = _tags(godot_repo, "game/scripts/viking.gd")
    vdefs = _names(viking, "def")
    assert {"Viking", "speed", "Pack", "slots", "_ready", "Fx"} <= vdefs
    assert "t" not in vdefs and "cap" not in vdefs


def test_gdscript_references(godot_repo):
    refs = _names(_tags(godot_repo, "game/scripts/viking.gd"), "ref")
    assert {"Game", "now", "Rpg", "ATTR_CAP", "message", "emit", "CharacterBody3D"} <= refs
    rpg_refs = _names(_tags(godot_repo, "game/scripts/rpg.gd"), "ref")
    assert "Viking" in rpg_refs  # type annotation
    assert "ATTR_CAP" in rpg_refs  # bare operand: `return ATTR_CAP`


def test_autoload_and_res_links(godot_repo):
    game = _tags(godot_repo, "game/scripts/game.gd")
    assert "Game" in _names(game, "def")
    assert "res://scripts/game.gd" in _names(game, "def")
    viking_refs = _names(_tags(godot_repo, "game/scripts/viking.gd"), "ref")
    assert "res://scripts/fx.gd" in viking_refs  # preload path


def test_scene_links(godot_repo):
    scene = _tags(godot_repo, "game/scenes/main.tscn")
    refs = _names(scene, "ref")
    assert {"res://scripts/viking.gd", "pressed", "_on_pressed"} <= refs
    assert _names(scene, "def") == {"res://scenes/main.tscn"}


def test_scan_skips_godot_sidecars(godot_repo):
    rels = {Path(f).relative_to(godot_repo).as_posix() for f in find_src_files(str(godot_repo))}
    assert "game/scripts/viking.gd" in rels
    assert "game/scenes/main.tscn" in rels
    assert not any(r.endswith((".uid", ".import")) for r in rels)
    assert not any("/.godot/" in r for r in rels)
    assert is_secret_file("export_credentials.cfg")


def test_autoload_graph_ranks_game_and_hides_link_tags(godot_repo):
    # An orphan script: nothing references it by name, path or autoload.
    (godot_repo / "game" / "scripts" / "orphan.gd").write_text(
        "extends Node\nfunc lonely() -> void:\n\tpass\n", encoding="utf-8"
    )
    mapper = RepoMap(map_tokens=4096, root=str(godot_repo), file_reader_func=read_text,
                     output_handler_funcs=_QUIET)
    ranked, report = mapper.get_ranked_tags([], find_src_files(str(godot_repo)))
    assert report.references_extracted
    file_rank = {}
    for score, tag in ranked:
        file_rank[tag.rel_fname] = max(score, file_rank.get(tag.rel_fname, 0.0))
    # game.gd has no class_name: only the autoload name links callers to it.
    assert file_rank["game/scripts/game.gd"] > file_rank["game/scripts/orphan.gd"]
    # viking.gd is attached by the scene and typed in rpg.gd.
    assert file_rank["game/scripts/viking.gd"] > file_rank["game/scripts/orphan.gd"]

    text, _ = mapper.get_repo_map(other_files=find_src_files(str(godot_repo)))
    assert "game/scripts/game.gd" in text
    assert "func now()" in text
    # Link tags are graph-only: scenes (which define nothing else) never render.
    assert "main.tscn" not in text


def test_res_path_helpers(godot_repo):
    proj = godot_repo / "game"
    f = proj / "scripts" / "rpg.gd"
    assert godot.find_project_root(str(f)) == str(proj.resolve())
    assert godot.res_path(str(f), str(proj.resolve())) == "res://scripts/rpg.gd"
    assert godot.autoloads(str(proj)) == {"res://scripts/game.gd": "Game"}
    assert godot.is_link_name("res://x.gd") and not godot.is_link_name("Game")
    # Outside a Godot project there are no link tags.
    assert godot.extract_tags("/nonexistent/x.gd", "extends Node\n") == []


def test_search_puts_exact_definition_before_its_references(godot_repo):
    """A heavily referenced class must not sink under its own refs."""
    from privrepomap.server import _run_search_identifiers

    scripts = godot_repo / "game" / "scripts"
    for i in range(15):  # many busy callers of Rpg, all cross-linked
        (scripts / f"caller_{i}.gd").write_text(
            "extends Node\n"
            f"func c{i}() -> int:\n\treturn Rpg.ATTR_CAP + Game.now() + Rpg.roll(null)\n",
            encoding="utf-8",
        )
    out = _run_search_identifiers(str(godot_repo), "Rpg", max_results=3)
    first = out["results"][0]
    assert (first["kind"], first["file"], first["name"]) == ("def", "game/scripts/rpg.gd", "Rpg")
    # A line naming Rpg twice is one hit, not two.
    many = _run_search_identifiers(str(godot_repo), "Rpg", max_results=100)["results"]
    keys = [(r["file"], r["line"], r["name"], r["kind"]) for r in many]
    assert len(keys) == len(set(keys))
    # Path tags stay hidden unless a path is searched for.
    assert all(not r["name"].startswith("res://") for r in out["results"])
    by_path = _run_search_identifiers(str(godot_repo), "res://scripts/rpg.gd", max_results=3)
    assert by_path["results"][0]["file"] == "game/scripts/rpg.gd"


def test_same_res_path_in_two_projects_links_within_its_own_project(tmp_path):
    for name in ("a", "b"):
        proj = tmp_path / name
        proj.mkdir()
        (proj / "project.godot").write_text("[application]\n", encoding="utf-8")
        (proj / "shared.gd").write_text("extends Node\nfunc s() -> void:\n\tpass\n",
                                        encoding="utf-8")
    (tmp_path / "a" / "main.tscn").write_text(
        '[gd_scene format=3]\n\n'
        '[ext_resource type="Script" path="res://shared.gd" id="1"]\n',
        encoding="utf-8",
    )
    mapper = RepoMap(root=str(tmp_path), file_reader_func=read_text, output_handler_funcs=_QUIET)
    seen = []
    orig = __import__("privrepomap.repomap", fromlist=["compute_pagerank"]).compute_pagerank

    def _capture(graph, **kw):
        seen.extend((u, v) for u, v in graph.edges())
        return orig(graph, **kw)

    import privrepomap.repomap as rm
    rm_compute = rm.compute_pagerank
    rm.compute_pagerank = _capture
    try:
        mapper.get_ranked_tags([], find_src_files(str(tmp_path)))
    finally:
        rm.compute_pagerank = rm_compute
    assert ("a/main.tscn", "a/shared.gd") in seen
    assert ("a/main.tscn", "b/shared.gd") not in seen


def test_project_godot_edits_apply_without_touching_script(godot_repo):
    proj = godot_repo / "game"
    script = "game/scripts/game.gd"
    assert "Game" in _names(_tags(godot_repo, script), "def")  # warms the disk cache

    cfg = proj / "project.godot"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("Game=", "GameRenamed="),
                   encoding="utf-8")
    defs = _names(_tags(godot_repo, script), "def")
    assert "GameRenamed" in defs and "Game" not in defs
    assert "now" in defs  # tree-sitter tags still served

    cfg.unlink()  # no longer a Godot project: no link tags at all
    assert not any(godot.is_link_name(n) for n in _names(_tags(godot_repo, script), "def"))


def test_oversized_project_godot_is_not_read(godot_repo, monkeypatch):
    from privrepomap import filescan

    cfg = godot_repo / "game" / "project.godot"
    monkeypatch.setattr(filescan, "MAX_FILE_BYTES", cfg.stat().st_size - 1)
    assert filescan.read_text(str(cfg)) is None
    assert godot.autoloads(str(godot_repo / "game")) == {}


def test_plain_search_hides_res_refs_but_path_search_returns_them(godot_repo):
    from privrepomap.server import _run_search_identifiers

    # "fx" matches no identifier, only the preload("res://scripts/fx.gd") path.
    plain = _run_search_identifiers(str(godot_repo), "fx.gd", max_results=50)["results"]
    assert plain == []
    by_path = _run_search_identifiers(str(godot_repo), "res://scripts/fx.gd",
                                      max_results=50)["results"]
    kinds = {(r["kind"], r["file"]) for r in by_path}
    assert ("def", "game/scripts/fx.gd") in kinds
    assert ("ref", "game/scripts/viking.gd") in kinds
