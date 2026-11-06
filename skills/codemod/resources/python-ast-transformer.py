#!/usr/bin/env python3
"""
Zero-Dependency Python AST Transformer Template.

Provides high-performance, deterministic AST transformations across Python codebases
in <2 seconds using strictly the Python 3 standard library (ast, argparse, pathlib, sys).
Guarantees clean auto-rollback integration for scripts/codemod.sh.
"""

from __future__ import annotations

import argparse
import ast
import glob
import os
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union


@dataclass(frozen=True)
class SymbolRenameRule:
    """Rule defining identifier/function/class/attribute renaming."""
    old_name: str
    new_name: str


@dataclass(frozen=True)
class ImportRewriteRule:
    """Rule defining import module path or alias rewriting."""
    old_module: str
    new_module: str


@dataclass(frozen=True)
class AddParamRule:
    """Rule specifying a parameter addition to target function signatures."""
    func_name: str
    param_spec: str


@dataclass(frozen=True)
class RemoveParamRule:
    """Rule specifying a parameter deletion from target function signatures."""
    func_name: str
    param_name: str


@dataclass(frozen=True)
class RenameParamRule:
    """Rule specifying a parameter rename within target function signatures and bodies."""
    func_name: str
    old_param: str
    new_param: str


@dataclass
class TransformOptions:
    """Configuration options for AST transformation run."""
    target_glob: str = ""
    files: List[Path] = field(default_factory=list)
    rename_symbols: List[SymbolRenameRule] = field(default_factory=list)
    rewrite_imports: List[ImportRewriteRule] = field(default_factory=list)
    add_params: List[AddParamRule] = field(default_factory=list)
    remove_params: List[RemoveParamRule] = field(default_factory=list)
    rename_params: List[RenameParamRule] = field(default_factory=list)
    verbose: bool = False


@dataclass(frozen=True)
class TransformResult:
    """Summary of files scanned and modified."""
    total_scanned: int
    modified_count: int
    modified_files: List[str]


class PythonASTTransformer(ast.NodeTransformer):
    """
    Standard-library AST NodeTransformer applying symbol renaming,
    import statement rewriting, and function signature updates.
    """

    def __init__(
        self,
        rename_symbols: Optional[Dict[str, str]] = None,
        rewrite_imports: Optional[Dict[str, str]] = None,
        add_params: Optional[Dict[str, List[str]]] = None,
        remove_params: Optional[Dict[str, Set[str]]] = None,
        rename_params: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> None:
        super().__init__()
        self.rename_symbols: Dict[str, str] = rename_symbols or {}
        self.rewrite_imports: Dict[str, str] = rewrite_imports or {}
        self.add_params: Dict[str, List[str]] = add_params or {}
        self.remove_params: Dict[str, Set[str]] = remove_params or {}
        self.rename_params: Dict[str, Dict[str, str]] = rename_params or {}
        self.modified: bool = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        """Transforms synchronous function definitions and signatures."""
        original_name = node.name
        if original_name in self.rename_symbols:
            node.name = self.rename_symbols[original_name]
            self.modified = True

        # Check signature modifications under original or renamed name
        lookup_name = original_name if original_name in self.add_params or original_name in self.remove_params or original_name in self.rename_params else node.name
        self._modify_function_signature(node, lookup_name)

        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        """Transforms asynchronous function definitions and signatures."""
        original_name = node.name
        if original_name in self.rename_symbols:
            node.name = self.rename_symbols[original_name]
            self.modified = True

        lookup_name = original_name if original_name in self.add_params or original_name in self.remove_params or original_name in self.rename_params else node.name
        self._modify_function_signature(node, lookup_name)

        return self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        """Transforms class definitions matching renamed symbols."""
        if node.name in self.rename_symbols:
            node.name = self.rename_symbols[node.name]
            self.modified = True
        return self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> ast.AST:
        """Transforms variable and function identifier references."""
        if node.id in self.rename_symbols:
            node.id = self.rename_symbols[node.id]
            self.modified = True
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        """Transforms attribute and method calls matching renamed symbols."""
        if node.attr in self.rename_symbols:
            node.attr = self.rename_symbols[node.attr]
            self.modified = True
        return self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> ast.AST:
        """Transforms import statements matching rewritten modules."""
        for alias in node.names:
            if alias.name in self.rewrite_imports:
                alias.name = self.rewrite_imports[alias.name]
                self.modified = True
            else:
                for old_mod, new_mod in self.rewrite_imports.items():
                    if alias.name.startswith(f"{old_mod}."):
                        alias.name = f"{new_mod}.{alias.name[len(old_mod) + 1:]}"
                        self.modified = True
        return node

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST:
        """Transforms from-import statements matching rewritten modules."""
        if node.module:
            if node.module in self.rewrite_imports:
                node.module = self.rewrite_imports[node.module]
                self.modified = True
            else:
                for old_mod, new_mod in self.rewrite_imports.items():
                    if node.module.startswith(f"{old_mod}."):
                        node.module = f"{new_mod}.{node.module[len(old_mod) + 1:]}"
                        self.modified = True

            # Check if imported symbols match explicit module.symbol rewrite rules
            for alias in node.names:
                full_symbol = f"{node.module}.{alias.name}"
                if full_symbol in self.rewrite_imports:
                    target_symbol = self.rewrite_imports[full_symbol]
                    if "." in target_symbol:
                        new_mod, new_alias = target_symbol.rsplit(".", 1)
                        node.module = new_mod
                        alias.name = new_alias
                    else:
                        alias.name = target_symbol
                    self.modified = True

        return node

    def _modify_function_signature(
        self,
        node: Union[ast.FunctionDef, ast.AsyncFunctionDef],
        func_name: str,
    ) -> None:
        """Applies parameter renaming, removal, and addition to function arguments."""
        # 1. Rename parameters
        if func_name in self.rename_params:
            param_map = self.rename_params[func_name]
            all_args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            for arg_node in all_args:
                if arg_node.arg in param_map:
                    old_id = arg_node.arg
                    new_id = param_map[old_id]
                    arg_node.arg = new_id
                    self.modified = True

                    # Rename identifier occurrences inside function body
                    class ScopeParamRenamer(ast.NodeTransformer):
                        def visit_Name(self, name_node: ast.Name) -> ast.AST:
                            if name_node.id == old_id:
                                name_node.id = new_id
                            return name_node

                    for stmt in node.body:
                        ScopeParamRenamer().visit(stmt)

        # 2. Remove parameters
        if func_name in self.remove_params:
            to_remove = self.remove_params[func_name]
            # Handle standard positional/keyword args and default value alignment
            num_args = len(node.args.args)
            num_defaults = len(node.args.defaults)
            non_default_offset = num_args - num_defaults

            new_args: List[ast.arg] = []
            new_defaults: List[ast.expr] = []

            for idx, arg_node in enumerate(node.args.args):
                has_default = idx >= non_default_offset
                default_expr = node.args.defaults[idx - non_default_offset] if has_default else None

                if arg_node.arg in to_remove:
                    self.modified = True
                    continue

                new_args.append(arg_node)
                if default_expr is not None:
                    new_defaults.append(default_expr)

            node.args.args = new_args
            node.args.defaults = new_defaults

            # Handle kwonlyargs
            new_kwonlyargs: List[ast.arg] = []
            new_kw_defaults: List[Optional[ast.expr]] = []
            for kwarg_node, default_expr in zip(node.args.kwonlyargs, node.args.kw_defaults):
                if kwarg_node.arg in to_remove:
                    self.modified = True
                    continue
                new_kwonlyargs.append(kwarg_node)
                new_kw_defaults.append(default_expr)

            node.args.kwonlyargs = new_kwonlyargs
            node.args.kw_defaults = new_kw_defaults

        # 3. Add parameters
        if func_name in self.add_params:
            for spec in self.add_params[func_name]:
                dummy_src = f"def _dummy({spec}): pass"
                dummy_tree = ast.parse(dummy_src)
                dummy_func = dummy_tree.body[0]
                if not isinstance(dummy_func, ast.FunctionDef):
                    continue

                dummy_args = dummy_func.args
                # Standard args
                for idx, new_arg in enumerate(dummy_args.args):
                    has_default = idx < len(dummy_args.defaults)
                    if has_default:
                        new_default = dummy_args.defaults[idx]
                        node.args.args.append(new_arg)
                        node.args.defaults.append(new_default)
                    else:
                        if node.args.defaults:
                            non_def_count = len(node.args.args) - len(node.args.defaults)
                            node.args.args.insert(non_def_count, new_arg)
                        else:
                            node.args.args.append(new_arg)
                    self.modified = True

                # Kwonly args
                for idx, new_kwarg in enumerate(dummy_args.kwonlyargs):
                    node.args.kwonlyargs.append(new_kwarg)
                    node.args.kw_defaults.append(
                        dummy_args.kw_defaults[idx] if idx < len(dummy_args.kw_defaults) else None
                    )
                    self.modified = True


def transform_ast(
    tree_or_source: Union[ast.AST, str],
    rename_symbols: Optional[Dict[str, str]] = None,
    rewrite_imports: Optional[Dict[str, str]] = None,
    add_params: Optional[Dict[str, List[str]]] = None,
    remove_params: Optional[Dict[str, Set[str]]] = None,
    rename_params: Optional[Dict[str, Dict[str, str]]] = None,
) -> Union[ast.AST, str]:
    """
    Public architectural seam for AST and source code transformation.
    Accepts either an ast.AST node or a source code string and returns the transformed object.
    """
    transformer = PythonASTTransformer(
        rename_symbols=rename_symbols,
        rewrite_imports=rewrite_imports,
        add_params=add_params,
        remove_params=remove_params,
        rename_params=rename_params,
    )

    if isinstance(tree_or_source, str):
        shebang_header = ""
        if tree_or_source.startswith("#!"):
            shebang_header = tree_or_source.splitlines(keepends=True)[0]

        parsed_tree = ast.parse(tree_or_source)
        transformed_tree = transformer.visit(parsed_tree)
        ast.fix_missing_locations(transformed_tree)
        unparsed = ast.unparse(transformed_tree)

        if shebang_header and not unparsed.startswith("#!"):
            return f"{shebang_header}{unparsed}\n"
        return f"{unparsed}\n"

    transformed_node = transformer.visit(tree_or_source)
    if isinstance(transformed_node, ast.AST):
        ast.fix_missing_locations(transformed_node)
        return transformed_node
    return tree_or_source


def transform_file(file_path: Path, transformer: PythonASTTransformer) -> bool:
    """
    Transforms a single Python source file on disk.
    Preserves shebang headers, top-level docstrings, and file execution permissions.
    Returns True if the file content was modified.
    """
    original_content = file_path.read_text(encoding="utf-8")

    shebang_header = ""
    if original_content.startswith("#!"):
        shebang_header = original_content.splitlines(keepends=True)[0]

    # Parsing error handling for syntax errors [ERR-PY-AST-01]
    try:
        tree = ast.parse(original_content, filename=str(file_path))
    except SyntaxError as err:
        sys.stderr.write(
            f"SyntaxError in {file_path}:{err.lineno}:{err.offset}: {err.msg}\n"
        )
        raise

    transformer.modified = False
    transformed_tree = transformer.visit(tree)
    ast.fix_missing_locations(transformed_tree)

    if not transformer.modified:
        return False

    unparsed_code = ast.unparse(transformed_tree)
    new_content = f"{shebang_header}{unparsed_code}\n" if shebang_header else f"{unparsed_code}\n"

    # Idempotent check: if emitted content is identical, do not touch mtime [EDGE-PY-AST-02]
    if new_content == original_content:
        return False

    # Target file write permission error handling [ERR-PY-AST-03]
    try:
        file_stat = file_path.stat()
        file_path.write_text(new_content, encoding="utf-8")
        file_path.chmod(file_stat.st_mode)
    except (PermissionError, OSError) as err:
        sys.stderr.write(f"PermissionError: Cannot write to {file_path}: {err}\n")
        raise

    return True


def run_transform(options: TransformOptions) -> TransformResult:
    """
    Executes AST transformations across all resolved target files.
    """
    rename_symbols_map = {r.old_name: r.new_name for r in options.rename_symbols}
    rewrite_imports_map = {r.old_module: r.new_module for r in options.rewrite_imports}

    add_params_map: Dict[str, List[str]] = {}
    for rule in options.add_params:
        add_params_map.setdefault(rule.func_name, []).append(rule.param_spec)

    remove_params_map: Dict[str, Set[str]] = {}
    for remove_rule in options.remove_params:
        remove_params_map.setdefault(remove_rule.func_name, set()).add(remove_rule.param_name)

    rename_params_map: Dict[str, Dict[str, str]] = {}
    for rename_rule in options.rename_params:
        rename_params_map.setdefault(rename_rule.func_name, {})[rename_rule.old_param] = rename_rule.new_param

    transformer = PythonASTTransformer(
        rename_symbols=rename_symbols_map,
        rewrite_imports=rewrite_imports_map,
        add_params=add_params_map,
        remove_params=remove_params_map,
        rename_params=rename_params_map,
    )

    modified_files: List[str] = []
    total_scanned = 0

    for target_file in options.files:
        total_scanned += 1
        was_modified = transform_file(target_file, transformer)
        if was_modified:
            modified_files.append(str(target_file))
            if options.verbose:
                print(f"[python-ast] Transformed: {target_file}")

    return TransformResult(
        total_scanned=total_scanned,
        modified_count=len(modified_files),
        modified_files=modified_files,
    )


def parse_cli_args(argv: Sequence[str]) -> Tuple[Optional[TransformOptions], int]:
    """
    Parses and validates CLI arguments adhering to [ERR-PY-AST-02].
    Returns (options, exit_code).
    """
    parser = argparse.ArgumentParser(
        prog="python-ast-transformer.py",
        description="Zero-Dependency Python AST Transformer Template for high-performance macro-refactoring.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "-t", "--target",
        dest="target",
        help="Target file or glob pattern (e.g. '**/*.py').",
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Explicit positional Python source files to transform.",
    )
    parser.add_argument(
        "--rename-symbol",
        action="append",
        default=[],
        help="Rename symbol or function in format 'old_name:new_name'.",
    )
    parser.add_argument(
        "--rewrite-import",
        action="append",
        default=[],
        help="Rewrite import module path in format 'old_module:new_module'.",
    )
    parser.add_argument(
        "--add-param",
        action="append",
        default=[],
        help="Add parameter to function signature in format 'func_name:param_spec'.",
    )
    parser.add_argument(
        "--remove-param",
        action="append",
        default=[],
        help="Remove parameter from function signature in format 'func_name:param_name'.",
    )
    parser.add_argument(
        "--rename-param",
        action="append",
        default=[],
        help="Rename parameter in function signature and body in format 'func_name:old_param:new_param'.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose transformation logging.",
    )

    args = parser.parse_args(argv)

    # Empty target validation [ERR-PY-AST-02]
    if args.target is not None and not args.target.strip():
        sys.stderr.write("Error: --target cannot be empty. Use --help for usage.\n")
        return None, 1

    # Delimiter validation for --rename-symbol
    symbol_rules: List[SymbolRenameRule] = []
    for item in args.rename_symbol:
        if ":" not in item:
            sys.stderr.write(
                f"Error: --rename-symbol '{item}' missing ':' delimiter (expected format 'old_symbol:new_symbol').\n"
            )
            return None, 1
        parts = item.split(":", 1)
        if not parts[0].strip() or not parts[1].strip():
            sys.stderr.write(
                f"Error: --rename-symbol '{item}' contains empty identifier name.\n"
            )
            return None, 1
        symbol_rules.append(SymbolRenameRule(old_name=parts[0].strip(), new_name=parts[1].strip()))

    # Delimiter validation for --rewrite-import
    import_rules: List[ImportRewriteRule] = []
    for item in args.rewrite_import:
        if ":" not in item:
            sys.stderr.write(
                f"Error: --rewrite-import '{item}' missing ':' delimiter (expected format 'old_module:new_module').\n"
            )
            return None, 1
        parts = item.split(":", 1)
        if not parts[0].strip() or not parts[1].strip():
            sys.stderr.write(
                f"Error: --rewrite-import '{item}' contains empty module name.\n"
            )
            return None, 1
        import_rules.append(ImportRewriteRule(old_module=parts[0].strip(), new_module=parts[1].strip()))

    # Delimiter validation for --add-param
    add_param_rules: List[AddParamRule] = []
    for item in args.add_param:
        if ":" not in item:
            sys.stderr.write(
                f"Error: --add-param '{item}' missing ':' delimiter (expected format 'func_name:param_spec').\n"
            )
            return None, 1
        parts = item.split(":", 1)
        if not parts[0].strip() or not parts[1].strip():
            sys.stderr.write(
                f"Error: --add-param '{item}' contains empty function name or parameter specification.\n"
            )
            return None, 1
        add_param_rules.append(AddParamRule(func_name=parts[0].strip(), param_spec=parts[1].strip()))

    # Delimiter validation for --remove-param
    remove_param_rules: List[RemoveParamRule] = []
    for item in args.remove_param:
        if ":" not in item:
            sys.stderr.write(
                f"Error: --remove-param '{item}' missing ':' delimiter (expected format 'func_name:param_name').\n"
            )
            return None, 1
        parts = item.split(":", 1)
        if not parts[0].strip() or not parts[1].strip():
            sys.stderr.write(
                f"Error: --remove-param '{item}' contains empty function name or parameter name.\n"
            )
            return None, 1
        remove_param_rules.append(RemoveParamRule(func_name=parts[0].strip(), param_name=parts[1].strip()))

    # Delimiter validation for --rename-param
    rename_param_rules: List[RenameParamRule] = []
    for item in args.rename_param:
        parts = item.split(":")
        if len(parts) < 3 or not parts[0].strip() or not parts[1].strip() or not parts[2].strip():
            sys.stderr.write(
                f"Error: --rename-param '{item}' requires 'func_name:old_param:new_param' format.\n"
            )
            return None, 1
        rename_param_rules.append(
            RenameParamRule(
                func_name=parts[0].strip(),
                old_param=parts[1].strip(),
                new_param=parts[2].strip(),
            )
        )

    # Resolve target files
    resolved_files: List[Path] = []
    if args.files:
        for f in args.files:
            resolved_files.append(Path(f).resolve())

    target_pattern = args.target or ""
    if target_pattern:
        if any(c in target_pattern for c in ("*", "?", "[")):
            matched = glob.glob(target_pattern, recursive=True)
            resolved_files.extend(Path(p).resolve() for p in matched if Path(p).is_file())
        else:
            p = Path(target_pattern).resolve()
            if p.is_file():
                resolved_files.append(p)
            elif p.is_dir():
                resolved_files.extend(f.resolve() for f in p.glob("**/*.py") if f.is_file())

    # De-duplicate file list
    unique_files = sorted(set(resolved_files))

    options = TransformOptions(
        target_glob=target_pattern,
        files=unique_files,
        rename_symbols=symbol_rules,
        rewrite_imports=import_rules,
        add_params=add_param_rules,
        remove_params=remove_param_rules,
        rename_params=rename_param_rules,
        verbose=args.verbose,
    )
    return options, 0


def main(argv: Optional[List[str]] = None) -> int:
    """
    Main CLI entrypoint for python-ast-transformer.py.
    """
    raw_args = sys.argv[1:] if argv is None else argv
    options, exit_code = parse_cli_args(raw_args)
    if exit_code != 0 or options is None:
        return exit_code

    if not options.files:
        # Zero-match glob handling [EDGE-PY-AST-03]
        target_info = options.target_glob or "target pattern"
        print(f"Info: No files matched pattern '{target_info}'. Zero files transformed.")
        return 0

    try:
        result = run_transform(options)
    except SyntaxError:
        return 1
    except (PermissionError, OSError):
        return 1

    if options.verbose:
        print(f"[python-ast] Complete. Scanned: {result.total_scanned}, Modified: {result.modified_count} files.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
