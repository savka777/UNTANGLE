"""Java AST parser using Tree-sitter for code structure extraction."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import tree_sitter as ts
import tree_sitter_java as ts_java

# Initialize Java language and parser
JAVA_LANGUAGE = ts.Language(ts_java.language())


@dataclass
class JavaMethod:
    """Represents a Java method definition."""

    name: str
    line_start: int
    line_end: int
    parameters: list[str] = field(default_factory=list)
    return_type: str = "void"
    modifiers: list[str] = field(default_factory=list)
    is_constructor: bool = False

    @property
    def is_static(self) -> bool:
        return "static" in self.modifiers

    @property
    def visibility(self) -> str:
        if "public" in self.modifiers:
            return "public"
        elif "protected" in self.modifiers:
            return "protected"
        elif "private" in self.modifiers:
            return "private"
        return "package"


@dataclass
class JavaField:
    """Represents a Java field definition."""

    name: str
    field_type: str
    line: int
    modifiers: list[str] = field(default_factory=list)


@dataclass
class JavaClass:
    """Represents a Java class definition."""

    name: str
    line_start: int
    line_end: int
    superclass: str | None = None
    interfaces: list[str] = field(default_factory=list)
    methods: list[JavaMethod] = field(default_factory=list)
    fields: list[JavaField] = field(default_factory=list)
    inner_classes: list["JavaClass"] = field(default_factory=list)
    modifiers: list[str] = field(default_factory=list)
    is_interface: bool = False
    is_enum: bool = False
    is_abstract: bool = False


@dataclass
class JavaFile:
    """Represents a parsed Java file."""

    path: str
    package: str = ""
    imports: list[str] = field(default_factory=list)
    classes: list[JavaClass] = field(default_factory=list)
    interfaces: list[JavaClass] = field(default_factory=list)
    enums: list[JavaClass] = field(default_factory=list)
    line_count: int = 0

    @property
    def all_methods(self) -> list[JavaMethod]:
        """Get all methods from all classes."""
        methods: list[JavaMethod] = []
        for cls in self.classes + self.interfaces + self.enums:
            methods.extend(cls.methods)
            for inner in cls.inner_classes:
                methods.extend(inner.methods)
        return methods

    @property
    def total_method_count(self) -> int:
        return len(self.all_methods)

    @property
    def all_classes(self) -> list[JavaClass]:
        """Get all top-level and inner classes."""
        all_classes: list[JavaClass] = []
        for cls in self.classes + self.interfaces + self.enums:
            all_classes.append(cls)
            all_classes.extend(cls.inner_classes)
        return all_classes


class JavaParser:
    """Parser for Java source files using Tree-sitter."""

    def __init__(self) -> None:
        self.parser = ts.Parser(JAVA_LANGUAGE)

    def parse_file(self, file_path: str | Path) -> JavaFile:
        """Parse a Java file and extract its structure."""
        path = Path(file_path)
        content = path.read_text(encoding="utf-8", errors="replace")
        return self.parse_string(content, str(path))

    def parse_string(self, code: str, path: str = "<string>") -> JavaFile:
        """Parse Java code from a string."""
        tree = self.parser.parse(bytes(code, "utf-8"))
        root = tree.root_node

        java_file = JavaFile(
            path=path,
            line_count=code.count("\n") + 1,
        )

        # Extract top-level constructs
        for node in root.children:
            if node.type == "package_declaration":
                java_file.package = self._extract_package(node, code)
            elif node.type == "import_declaration":
                java_file.imports.append(self._extract_import(node, code))
            elif node.type == "class_declaration":
                java_file.classes.append(self._parse_class(node, code))
            elif node.type == "interface_declaration":
                interface = self._parse_class(node, code)
                interface.is_interface = True
                java_file.interfaces.append(interface)
            elif node.type == "enum_declaration":
                enum_cls = self._parse_enum(node, code)
                java_file.enums.append(enum_cls)

        return java_file

    def _get_node_text(self, node: ts.Node, code: str) -> str:
        """Get the source text for a node."""
        return code[node.start_byte : node.end_byte]

    def _extract_package(self, node: ts.Node, code: str) -> str:
        """Extract package name from package declaration."""
        for child in node.children:
            if child.type == "scoped_identifier" or child.type == "identifier":
                return self._get_node_text(child, code)
        return ""

    def _extract_import(self, node: ts.Node, code: str) -> str:
        """Extract import path from import declaration."""
        for child in node.children:
            if child.type in ("scoped_identifier", "identifier"):
                return self._get_node_text(child, code)
        return ""

    def _extract_modifiers(self, node: ts.Node, code: str) -> list[str]:
        """Extract modifiers from a modifiers node."""
        modifiers: list[str] = []
        for child in node.children:
            if child.type == "modifiers":
                for mod_child in child.children:
                    mod_text = self._get_node_text(mod_child, code)
                    if mod_text in (
                        "public",
                        "private",
                        "protected",
                        "static",
                        "final",
                        "abstract",
                        "synchronized",
                        "volatile",
                        "transient",
                        "native",
                    ):
                        modifiers.append(mod_text)
        return modifiers

    def _parse_class(self, node: ts.Node, code: str) -> JavaClass:
        """Parse a class or interface declaration node."""
        name = ""
        superclass = None
        interfaces: list[str] = []
        methods: list[JavaMethod] = []
        fields: list[JavaField] = []
        inner_classes: list[JavaClass] = []
        modifiers: list[str] = []
        is_abstract = False

        # Extract modifiers
        for child in node.children:
            if child.type == "modifiers":
                for mod_child in child.children:
                    mod_text = self._get_node_text(mod_child, code)
                    modifiers.append(mod_text)
                    if mod_text == "abstract":
                        is_abstract = True

        # Extract class name
        for child in node.children:
            if child.type == "identifier":
                name = self._get_node_text(child, code)
                break

        # Extract superclass and interfaces
        for child in node.children:
            if child.type == "superclass":
                for sc_child in child.children:
                    if sc_child.type in ("type_identifier", "generic_type"):
                        superclass = self._get_node_text(sc_child, code)
            elif child.type == "super_interfaces":
                for iface_child in child.children:
                    if iface_child.type == "type_list":
                        for type_node in iface_child.children:
                            if type_node.type in ("type_identifier", "generic_type"):
                                interfaces.append(self._get_node_text(type_node, code))
            elif child.type == "extends_interfaces":
                # For interfaces extending other interfaces
                for ext_child in child.children:
                    if ext_child.type == "type_list":
                        for type_node in ext_child.children:
                            if type_node.type in ("type_identifier", "generic_type"):
                                interfaces.append(self._get_node_text(type_node, code))

        # Extract body (methods, fields, inner classes)
        for child in node.children:
            if child.type == "class_body" or child.type == "interface_body":
                for body_child in child.children:
                    if body_child.type == "method_declaration":
                        methods.append(self._parse_method(body_child, code))
                    elif body_child.type == "constructor_declaration":
                        methods.append(self._parse_constructor(body_child, code))
                    elif body_child.type == "field_declaration":
                        fields.extend(self._parse_field(body_child, code))
                    elif body_child.type == "class_declaration":
                        inner_classes.append(self._parse_class(body_child, code))
                    elif body_child.type == "interface_declaration":
                        inner = self._parse_class(body_child, code)
                        inner.is_interface = True
                        inner_classes.append(inner)

        return JavaClass(
            name=name,
            line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1,
            superclass=superclass,
            interfaces=interfaces,
            methods=methods,
            fields=fields,
            inner_classes=inner_classes,
            modifiers=modifiers,
            is_abstract=is_abstract,
        )

    def _parse_enum(self, node: ts.Node, code: str) -> JavaClass:
        """Parse an enum declaration node."""
        cls = self._parse_class(node, code)
        cls.is_enum = True
        return cls

    def _parse_method(self, node: ts.Node, code: str) -> JavaMethod:
        """Parse a method declaration node."""
        name = ""
        return_type = "void"
        parameters: list[str] = []
        modifiers: list[str] = []

        for child in node.children:
            if child.type == "modifiers":
                for mod_child in child.children:
                    modifiers.append(self._get_node_text(mod_child, code))
            elif child.type in (
                "type_identifier",
                "void_type",
                "generic_type",
                "array_type",
                "integral_type",
                "floating_point_type",
                "boolean_type",
            ):
                return_type = self._get_node_text(child, code)
            elif child.type == "identifier":
                name = self._get_node_text(child, code)
            elif child.type == "formal_parameters":
                parameters = self._parse_parameters(child, code)

        return JavaMethod(
            name=name,
            line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1,
            parameters=parameters,
            return_type=return_type,
            modifiers=modifiers,
        )

    def _parse_constructor(self, node: ts.Node, code: str) -> JavaMethod:
        """Parse a constructor declaration node."""
        name = ""
        parameters: list[str] = []
        modifiers: list[str] = []

        for child in node.children:
            if child.type == "modifiers":
                for mod_child in child.children:
                    modifiers.append(self._get_node_text(mod_child, code))
            elif child.type == "identifier":
                name = self._get_node_text(child, code)
            elif child.type == "formal_parameters":
                parameters = self._parse_parameters(child, code)

        return JavaMethod(
            name=name,
            line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1,
            parameters=parameters,
            return_type="",
            modifiers=modifiers,
            is_constructor=True,
        )

    def _parse_parameters(self, node: ts.Node, code: str) -> list[str]:
        """Parse formal parameters node."""
        params: list[str] = []
        for child in node.children:
            if child.type == "formal_parameter" or child.type == "spread_parameter":
                param_type = ""
                param_name = ""
                for param_child in child.children:
                    if param_child.type in (
                        "type_identifier",
                        "generic_type",
                        "array_type",
                        "integral_type",
                        "floating_point_type",
                        "boolean_type",
                    ):
                        param_type = self._get_node_text(param_child, code)
                    elif param_child.type == "identifier":
                        param_name = self._get_node_text(param_child, code)
                if param_type and param_name:
                    params.append(f"{param_type} {param_name}")
        return params

    def _parse_field(self, node: ts.Node, code: str) -> list[JavaField]:
        """Parse a field declaration node."""
        fields: list[JavaField] = []
        field_type = ""
        modifiers: list[str] = []

        for child in node.children:
            if child.type == "modifiers":
                for mod_child in child.children:
                    modifiers.append(self._get_node_text(mod_child, code))
            elif child.type in (
                "type_identifier",
                "generic_type",
                "array_type",
                "integral_type",
                "floating_point_type",
                "boolean_type",
            ):
                field_type = self._get_node_text(child, code)
            elif child.type == "variable_declarator":
                for decl_child in child.children:
                    if decl_child.type == "identifier":
                        fields.append(
                            JavaField(
                                name=self._get_node_text(decl_child, code),
                                field_type=field_type,
                                line=node.start_point[0] + 1,
                                modifiers=list(modifiers),
                            )
                        )

        return fields

    def iter_java_files(self, root_path: str | Path) -> Iterator[Path]:
        """Iterate over all Java files in a directory tree."""
        root = Path(root_path)
        if root.is_file():
            if root.suffix == ".java":
                yield root
        else:
            # Skip common non-source directories
            skip_dirs = {
                "target",
                "build",
                ".git",
                ".gradle",
                ".idea",
                "node_modules",
                "__pycache__",
                ".mvn",
            }
            for java_file in root.rglob("*.java"):
                # Skip files in excluded directories
                if not any(part in skip_dirs for part in java_file.parts):
                    yield java_file
