from __future__ import annotations

from dataclasses import dataclass, field

from alembic.config import Config
from alembic.script import ScriptDirectory


@dataclass
class MigrationGraphReport:
    roots: list[str] = field(default_factory=list)
    heads: list[str] = field(default_factory=list)
    revisions: list[str] = field(default_factory=list)
    linear_chain: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def analyze_migration_graph(config: Config | None = None) -> MigrationGraphReport:
    """Validate single root, single head, and one connected linear revision chain."""
    cfg = config or Config("alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    report = MigrationGraphReport()

    all_revs = list(script.walk_revisions(base="base", head="heads"))
    report.revisions = [r.revision for r in all_revs]

    roots = [r.revision for r in all_revs if r.down_revision is None]
    heads = script.get_heads()
    report.roots = roots
    report.heads = heads

    if len(roots) != 1:
        report.errors.append(
            f"Expected exactly one migration root, found {len(roots)}: {roots or '(none)'}"
        )
    if len(heads) != 1:
        report.errors.append(
            f"Expected exactly one migration head, found {len(heads)}: {heads or '(none)'}"
        )

    if len(heads) == 1:
        chain: list[str] = []
        rev = script.get_revision(heads[0])
        while rev is not None:
            chain.append(rev.revision)
            if rev.down_revision is None:
                break
            down = rev.down_revision
            if isinstance(down, tuple):
                report.errors.append(
                    f"Revision {rev.revision} has multiple down_revisions {down}; branched history is not allowed"
                )
                break
            rev = script.get_revision(down)
        chain.reverse()
        report.linear_chain = chain

        if len(chain) != len(all_revs):
            missing = set(report.revisions) - set(chain)
            extra = set(chain) - set(report.revisions)
            if missing:
                report.errors.append(
                    f"Disconnected revision(s) not on head→root path: {sorted(missing)}"
                )
            if extra:
                report.errors.append(f"Unexpected revision(s) on path: {sorted(extra)}")

        for r in all_revs:
            if isinstance(r.down_revision, tuple):
                report.errors.append(
                    f"Revision {r.revision} merges branches (down_revision={r.down_revision}); merge revisions are prohibited"
                )

    return report
