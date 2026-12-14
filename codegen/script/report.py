"""The compatibility report printed by codegen (docs/design/schema-evolution.md section 8.3)."""

from dataclasses import dataclass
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
        lines.extend(f"- `{r.kind}/{r.name}` (r{r.resolved['revision']})" for r in new)

    for result in results:
        if result.base is None or not result.changes:
            continue
        lines.extend(['', f'## `{result.kind}/{result.name}` {_revisions(result)}', ''])
        for change in result.changes:
            lines.append(f'- **{change.change_class.value}**: {change.description}')
            lines.extend(f'  - {action}' for action in change.actions)

    if not any(r.changes for r in results):
        lines.extend(['', 'No schema changes.'])
    return '\n'.join(lines) + '\n'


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
