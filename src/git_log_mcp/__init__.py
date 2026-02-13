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

"""git-log-mcp package."""

from .server import mcp

__all__ = ["mcp"]
