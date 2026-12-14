"""The compatibility report printed by codegen (docs/design/schema-evolution.md section 8.3)."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from classifier import Change, ChangeClass

SUMMARY_LABEL = '**Release summary:**'


@dataclass
class MessageResult:
    kind: str
    name: str
    base: Optional[Dict[str, Any]]
    resolved: Optional[Dict[str, Any]]
    changes: List[Change]
    migrations: List[Any] = field(default_factory=list)

    @property
    def schema_changed(self) -> bool:
        return any(c.change_class != ChangeClass.COSMETIC for c in self.changes)

    def has(self, change_class: ChangeClass) -> bool:
        return any(c.change_class == change_class for c in self.changes)


def render(results: List[MessageResult], base_description: str) -> str:
    lines = ['# Schema compatibility report', '', f'{SUMMARY_LABEL} {_summary(results)}', '',
             f'Compared against: {base_description}']

    new = [r for r in results if r.base is None]
    if new:
        lines.extend(['', '## New messages', ''])
        for r in new:
            lines.append(f"- `{r.kind}/{r.name}` (r{r.resolved['revision']})")
            lines.extend(_migration_lines(r))

    for result in results:
        if result.base is None or not result.changes:
            continue
        lines.extend(['', f'## `{result.kind}/{result.name}` {_revisions(result)}', ''])
        for change in result.changes:
            lines.append(f'- **{change.change_class.value}**: {change.description}')
            lines.extend(f'  - {action}' for action in change.actions)
        lines.extend(_migration_lines(result, indent=''))

    if not any(r.changes for r in results):
        lines.extend(['', 'No schema changes.'])
    return '\n'.join(lines) + '\n'


def _migration_lines(result: MessageResult, indent: str = '  ') -> List[str]:
    lines = []
    for migration in result.migrations:
        phase = 'post-deploy' if migration.path.name.endswith('__post.sql') else 'pre-deploy'
        flags = ' (DESTRUCTIVE)' if migration.destructive else ''
        flags += ' (needs hand-written SQL)' if migration.todos else ''
        lines.append(f'{indent}- Migration, {phase}: `{migration.path.as_posix()}`{flags}')
    return lines


def _revisions(result: MessageResult) -> str:
    if result.resolved is None:
        return f"(r{result.base['revision']}, removed)"
    return f"(r{result.base['revision']} -> r{result.resolved['revision']})"


def _summary(results: List[MessageResult]) -> str:
    rejected = [r.name for r in results if r.has(ChangeClass.REJECTED)]
    if rejected:
        return f"REJECTED changes ({', '.join(rejected)}). Codegen fails until they are fixed."
    cutover = [r.name for r in results if r.has(ChangeClass.CUTOVER)]
    if cutover:
        return f"CUTOVER required ({', '.join(cutover)})."
    if any(r.schema_changed for r in results):
        return 'Rolling deploy.'
    return 'No deploy steps.'
