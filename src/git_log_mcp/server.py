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

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastmcp import FastMCP
from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError, NoSuchPathError
from pydantic import BaseModel, Field, ValidationError, model_validator


class GitLogError(ValueError):
    """Raised for invalid git_log input combinations."""


class IdentityFilters(BaseModel):
    author: str | None = Field(default=None, description="Author pattern")
    all_match: bool = Field(
        default=False, description="Require all --grep/identity filters to match"
    )


class MessageFilters(BaseModel):
    grep: list[str] = Field(
        default_factory=list,
    )
    regexp_ignore_case: bool = Field(default=False)
    extended_regexp: bool = Field(default=False)
    fixed_strings: bool = Field(default=False)

    @model_validator(mode="after")
    def validate_regex_modes(self) -> "MessageFilters":
        if self.extended_regexp and self.fixed_strings:
            raise GitLogError(
                "extended_regexp and fixed_strings are mutually exclusive"
            )
        return self


class PickaxeFilters(BaseModel):
    search_string: str | None = Field(
        default=None,
    )
    grep_diff: str | None = Field(
        default=None,
    )

    @model_validator(mode="after")
    def validate_pickaxe(self) -> "PickaxeFilters":
        if self.search_string and self.grep_diff:
            raise GitLogError(
                "search_string (-S) and grep_diff (-G) are mutually exclusive"
            )
        return self


class TraversalFilters(BaseModel):
    max_count: int | None = Field(default=100, ge=1)
    skip: int | None = Field(default=0, ge=0)
    since: str | None = Field(default=None)
    until: str | None = Field(default=None)


def _map_kwargs(
    traversal: TraversalFilters,
    identity: IdentityFilters,
    message: MessageFilters,
    pickaxe: PickaxeFilters,
    with_patch: bool = False,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}

    t = traversal
    i = identity
    m = message
    p = pickaxe

    for key in ("max_count", "skip", "since", "until"):
        value = getattr(t, key)
        if value is not None:
            kwargs[key] = value

    if i.author:
        kwargs["author"] = i.author
    if i.all_match:
        kwargs["all_match"] = True

    if m.grep:
        kwargs["grep"] = m.grep
    for key in ("regexp_ignore_case", "extended_regexp", "fixed_strings"):
        if getattr(m, key):
            kwargs[key] = True

    if p.search_string:
        kwargs["S"] = p.search_string
    if p.grep_diff:
        kwargs["G"] = p.grep_diff
    if with_patch:
        kwargs["patch"] = True

    return kwargs


mcp = FastMCP("git-log-mcp")


@mcp.tool(
    name="git_log",
    description=(
        "Use this tool to investigate when a code/configuration change happened and infer why it happened from commit history. "
        "Choose it when you need commit timelines, authorship context, or intent signals from commit messages and diffs for a specific module or identifier. "
        "It is not for repository file content reads or branch manipulation; it is for history analysis and change attribution."
    ),
)
def git_log(
    repo_path: Annotated[
        str,
        Field(
            description=(
                "Path to the git repository to query. "
                "Use this to point history analysis at the correct project root when your current working directory is not the target repo."
            )
        ),
    ] = ".",
    rev: Annotated[
        str,
        Field(
            description=(
                "Revision selector or range, such as HEAD, main..feature, or A...B. "
                "Use this to narrow history to the branch, comparison window, or ancestry span relevant to your investigation before adding deeper filters."
            )
        ),
    ] = "HEAD",
    paths: Annotated[
        list[str] | None,
        Field(
            description=(
                "Pathspec list (files, directories, or glob patterns) used to scope commits to relevant code areas. "
                "Use this first to reduce noise; if results are noisy, add or tighten paths (for example `src/service/**` or `*.py`) before applying grep or diff filters."
            ),
        ),
    ] = None,
    author: Annotated[
        str | None,
        Field(
            description=(
                "Author name/email pattern matched against commit identity metadata. "
                "Use this when ownership is known or suspected and you need to isolate one contributor after path/message filtering."
            )
        ),
    ] = None,
    all_match: Annotated[
        bool,
        Field(
            description=(
                "Require all identity/message filters to match instead of allowing partial matches. "
                "Use this to tighten precision when combining author and grep filters that otherwise return overly broad results."
            )
        ),
    ] = False,
    grep: Annotated[
        list[str] | None,
        Field(
            description=(
                "Commit-message regex filters used to match intent cues such as ticket IDs, feature terms, bug labels, or 'revert'. "
                "Use this after path scoping to infer why changes happened; if results are still noisy, add author or date limits, then refine regex specificity."
            )
        ),
    ] = None,
    regexp_ignore_case: Annotated[
        bool,
        Field(
            description=(
                "Controls whether message grep matching ignores case differences. "
                "Use true for exploratory searches across inconsistent commit message style, and disable it when exact case carries meaning."
            )
        ),
    ] = True,
    extended_regexp: Annotated[
        bool,
        Field(
            description=(
                "Enables POSIX extended regex behavior for message grep patterns. "
                "Use this when grep patterns need richer regex constructs beyond basic matching semantics."
            )
        ),
    ] = False,
    fixed_strings: Annotated[
        bool,
        Field(
            description=(
                "Treats grep patterns as literal strings rather than regex. "
                "Use this for exact tokens (for example a ticket key) when regex interpretation adds accidental matches."
            )
        ),
    ] = False,
    search_string: Annotated[
        list[str] | None,
        Field(
            description=(
                "Pickaxe string filter that returns commits where the occurrence count of the exact text changed in the diff. "
                "Use this to track introduction/removal of a stable identifier after scoping by paths; if too broad, add date/author filters."
            )
        ),
    ] = None,
    grep_diff: Annotated[
        list[str] | None,
        Field(
            description=(
                "Pickaxe regex filter that finds commits whose added/removed lines match a structural code pattern. "
                "Use this when you know shape changes (signature edits, condition rewrites, renames) but not an exact token, and pair it with paths for precision."
            )
        ),
    ] = None,
    max_count: Annotated[
        int | None,
        Field(
            ge=1,
            description=(
                "Maximum number of commits to return. "
                "Use smaller values for iterative investigation loops and increase only after filters are well scoped."
            ),
        ),
    ] = 10,
    skip: Annotated[
        int | None,
        Field(
            ge=0,
            description=(
                "Number of matching commits to skip before returning results. "
                "Use this for pagination when reviewing long histories in batches without changing your filter strategy."
            ),
        ),
    ] = 0,
    since: Annotated[
        str | None,
        Field(
            description=(
                "Lower date bound (newer than) for commit traversal. "
                "Use this to focus on known release windows or incident periods after applying path/message filters."
            )
        ),
    ] = None,
    until: Annotated[
        str | None,
        Field(
            description=(
                "Upper date bound (older than) for commit traversal. "
                "Use this with since to bracket a time window when narrowing investigations to specific milestones."
            )
        ),
    ] = None,
    with_patch: Annotated[
        bool,
        Field(
            description=(
                "Include the patch/diff for each listed commit. "
                "Enabling this increases output volume; use it when you need to inspect the actual code changes in commits. "
                "It is also useful for viewing changes in a single commit when paired with rev and max_count=1. "
                "To reduce output size, limit scope with paths and, whenever possible, pickaxe filters (search_string/grep_diff)."
            )
        ),
    ] = False,
) -> dict[str, Any]:
    """Return commit history using typed rev-list-like filters.

    This tool intentionally excludes stdin/object-usage plumbing modes.
    """

    try:
        identity = IdentityFilters(author=author, all_match=all_match)
        message = MessageFilters(
            grep=grep or [],
            regexp_ignore_case=regexp_ignore_case,
            extended_regexp=extended_regexp,
            fixed_strings=fixed_strings,
        )
        pickaxe = PickaxeFilters(search_string=search_string, grep_diff=grep_diff)
        traversal = TraversalFilters(
            max_count=max_count, skip=skip, since=since, until=until
        )
    except ValidationError as exc:
        return {
            "ok": False,
            "error": {
                "type": "validation_error",
                "message": str(exc),
            },
        }

    try:
        repo = Repo(Path(repo_path).resolve(), search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        return {
            "ok": False,
            "error": {
                "type": "repository_error",
                "message": str(exc),
            },
        }

    log_args: list[str] = [rev, "--", *(paths or [])]
    log_kwargs = _map_kwargs(
        traversal=traversal,
        identity=identity,
        message=message,
        pickaxe=pickaxe,
        with_patch=with_patch,
    )

    try:
        log = repo.git.log(*log_args, **log_kwargs)
    except GitCommandError as exc:
        return {
            "ok": False,
            "error": {
                "type": "git_command_error",
                "message": str(exc),
                "status": exc.status,
                "stderr": exc.stderr,
            },
        }

    return {
        "ok": True,
        "log": log,
    }


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
