# git-log-mcp - FastMCP server exposing a `git_log` tool
#
# Written in 2026 by Amir Yalon <amir@seekingalpha.com>
#
# To the extent possible under law, the author(s) have dedicated all copyright
# and related and neighboring rights to this software to the public domain
# worldwide. This software is distributed without any warranty.
#
# You should have received a copy of the CC0 Public Domain Dedication along
# with this software. If not, see
# <http://creativecommons.org/publicdomain/zero/1.0/>.

import asyncio

from pydantic import ValidationError

from git_log_mcp.server import (
    GitLogError,
    IdentityFilters,
    MessageFilters,
    PickaxeFilters,
    TraversalFilters,
    _map_kwargs,
    mcp,
)


def test_pickaxe_kwargs_mapping() -> None:
    kwargs = _map_kwargs(
        traversal=TraversalFilters(max_count=10),
        identity=IdentityFilters(),
        message=MessageFilters(),
        pickaxe=PickaxeFilters(search_string="needle"),
    )

    assert kwargs["S"] == "needle"
    assert kwargs["max_count"] == 10


def test_grep_and_identity_mapping() -> None:
    kwargs = _map_kwargs(
        traversal=TraversalFilters(),
        identity=IdentityFilters(author="Alice", all_match=True),
        message=MessageFilters(grep=["fix", "hotfix"], regexp_ignore_case=True),
        pickaxe=PickaxeFilters(),
    )

    assert kwargs["author"] == "Alice"
    assert kwargs["all_match"] is True
    assert kwargs["grep"] == ["fix", "hotfix"]
    assert kwargs["regexp_ignore_case"] is True


def test_with_patch_mapping() -> None:
    kwargs = _map_kwargs(
        traversal=TraversalFilters(),
        identity=IdentityFilters(),
        message=MessageFilters(),
        pickaxe=PickaxeFilters(),
        with_patch=True,
    )

    assert kwargs["patch"] is True


def test_invalid_pickaxe_combination_raises() -> None:
    try:
        PickaxeFilters(search_string="a", grep_diff="b")
    except ValidationError as exc:
        err = exc.errors()[0]
        assert err["loc"] == ()
        assert (
            "search_string (-S) and grep_diff (-G) are mutually exclusive" in err["msg"]
        )
        assert isinstance(err["ctx"]["error"], GitLogError)
    else:
        raise AssertionError(
            "Expected ValidationError for mutually exclusive pickaxe filters"
        )


def test_tool_schema_exposes_top_level_parameter_descriptions() -> None:
    async def _get_parameters() -> dict:
        tool = await mcp.get_tool("git_log")
        return tool.parameters

    params = asyncio.run(_get_parameters())

    properties = params.get("properties", {})

    assert "request" not in properties
    assert properties["repo_path"]["description"].startswith(
        "Path to the git repository to query"
    )
    assert properties["rev"]["description"].startswith("Revision selector or range")
    assert properties["paths"]["description"].startswith("Pathspec list")
    assert "identity" not in properties
    assert "message" not in properties
    assert "pickaxe" not in properties
    assert "traversal" not in properties
    assert properties["author"]["description"].startswith("Author name/email pattern")
    assert properties["grep"]["description"].startswith("Commit-message regex filters")
    assert properties["search_string"]["description"].startswith(
        "Pickaxe string filter"
    )
    assert properties["max_count"]["description"].startswith(
        "Maximum number of commits to return"
    )
    assert properties["with_patch"]["description"].startswith(
        "Include the patch/diff for each listed commit"
    )


def test_tool_schema_has_no_nested_filter_defs() -> None:
    async def _get_parameters() -> dict:
        tool = await mcp.get_tool("git_log")
        return tool.parameters

    params = asyncio.run(_get_parameters())
    defs = params.get("$defs", {})

    assert "IdentityFilters" not in defs
    assert "MessageFilters" not in defs
    assert "PickaxeFilters" not in defs
    assert "TraversalFilters" not in defs
