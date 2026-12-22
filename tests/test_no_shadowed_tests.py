"""A function or class defined twice in one test module or class silently drops the first.

F811 is ignored under tests/ (an imported pytest fixture taken as an argument reads as a
redefinition), so this holds the part of that rule that matters.
"""

import ast
from pathlib import Path

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _is_variant(node):
    """`@overload`, `@x.setter` and `@x.deleter` redefine a name on purpose."""
    return any(ast.unparse(d).split('.')[-1] in ('overload', 'setter', 'deleter')
               for d in node.decorator_list)


def shadowed(source):
    """`scope.name:line` of every definition that replaces an earlier one."""
    tree = ast.parse(source)
    found = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        seen = set()
        for node in scope.body:
            if isinstance(node, DEFS) and not _is_variant(node):
                if node.name in seen:
                    found.append('%s.%s:%d' % (getattr(scope, 'name', ''), node.name,
                                               node.lineno))
                seen.add(node.name)
    return found


def test_the_check_sees_a_shadowed_test():
    assert shadowed('def test_a(): pass\ndef test_a(): pass') == ['.test_a:2']
    assert shadowed('class T:\n def f(self): pass\n def f(self): pass') == ['T.f:3']


def test_no_test_module_defines_a_name_twice():
    root = Path(__file__).parent
    bad = ['%s %s' % (p.relative_to(root).as_posix(), hit)
           for p in sorted(root.rglob('*.py'))
           for hit in shadowed(p.read_text('utf-8-sig'))]
    assert not bad, '\n'.join(bad)
