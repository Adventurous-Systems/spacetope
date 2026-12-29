"""The versioned contract with programs that read spacetope's output (PLAN M18a, docs/CONTRACT.md): the version
number, the JSON Schemas of the files, and the error object with one exit code per kind. No kernel, no solver."""
from __future__ import annotations

import json
from pathlib import Path

CONTRACT = 1   # additive changes keep it, breaking ones raise it
SCHEMAS = ("brief", "options", "placement", "doors")

# One exit code per kind. 0 is success. 1 stays with "it ran and the answer is no" (`realise` on a placement that does
# not verify) and with a crash; 2 stays with argparse, for a command line it cannot read.
EXIT_CODES = {"invalid_brief": 3, "unsupported": 4, "infeasible": 5, "not_found": 6, "timeout": 7}


class ContractError(Exception):
    """A failure a consumer can act on: `kind` is a key of EXIT_CODES."""

    def __init__(self, kind: str, messages: list[str], problems: list[dict] | None = None):
        self.kind, self.messages, self.problems = kind, list(messages), problems
        super().__init__("; ".join(self.messages))

    @property
    def exit_code(self) -> int:
        return EXIT_CODES[self.kind]

    def to_dict(self) -> dict:
        d: dict = {"kind": self.kind, "messages": self.messages}
        if self.problems is not None:   # the validator's own records: code, message, severity
            d["problems"] = self.problems
        return d


def schema(name: str) -> dict:
    """One of the JSON Schemas (draft 2020-12) shipped in `spacetope/schemas/`."""
    if name not in SCHEMAS:
        raise KeyError(f"no schema {name!r}; there are {', '.join(SCHEMAS)}")
    return json.loads((Path(__file__).parent / "schemas" / f"{name}.schema.json").read_text())
