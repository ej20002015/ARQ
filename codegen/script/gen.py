"""
ARQ Code Generation Script

This script generates C++ code from TOML entity definitions using Jinja2 templates.
It supports multiple entity types (refdata, mktdata, etc.) and can generate code
for specific types or all types at once.
"""

import tomli
from jinja2 import Environment, FileSystemLoader, meta
import os
import argparse
import sys
from pathlib import Path
import re
from typing import List, Dict, Optional, Tuple, Any
import json
import hashlib
import time


class CodeGenerationError(Exception):
    """Custom exception for code generation errors."""
    pass


# Protobuf field-number limits (https://protobuf.dev/programming-guides/proto3/#assigning)
PROTOBUF_MAX_FIELD_NUMBER = 536_870_911
PROTOBUF_RESERVED_RANGE = range(19_000, 20_000)


def validate_ids(items: List[Tuple[str, Any]], owner: str, what: str) -> None:
    """Validate a set of explicit, permanent ids (field numbers or entity ids).

    Every id must be an explicit integer that is a legal Protobuf field number and
    unique within its owner. Ids are permanent identities, so they must never be
    derived from declaration order.
    """
    seen: Dict[int, str] = {}
    for item_name, item_id in items:
        label = f"{owner}: {what} '{item_name}'"
        if item_id is None:
            raise CodeGenerationError(f"{label} is missing its permanent 'id'")
        # bool is a subclass of int, so reject it explicitly
        if type(item_id) is not int:
            raise CodeGenerationError(f"{label} has non-integer id {item_id!r}")
        if not 1 <= item_id <= PROTOBUF_MAX_FIELD_NUMBER:
            raise CodeGenerationError(
                f"{label} has id {item_id}, which must be between 1 and {PROTOBUF_MAX_FIELD_NUMBER}"
            )
        if item_id in PROTOBUF_RESERVED_RANGE:
            raise CodeGenerationError(
                f"{label} has id {item_id}, which is in the range reserved by Protobuf "
                f"({PROTOBUF_RESERVED_RANGE.start}-{PROTOBUF_RESERVED_RANGE.stop - 1})"
            )
        if item_id in seen:
            raise CodeGenerationError(f"{label} uses id {item_id}, already used by '{seen[item_id]}'")
        seen[item_id] = item_name


class EntityDefinition:
    """Represents a single entity definition with its metadata."""
    
    def __init__(self, data: Dict[str, Any], entity_type: str, source_file: str, types_data: Dict[str, Any]):
        self.data = data
        self.entity_type = entity_type
        self.source_file = source_file
        self.types_data = types_data.get('types', {})
        self.name = data.get('name', '')
        self.key = data.get('key')
        self.key_type = None
        self.has_indices = False
        
        self._validate_and_process()
    
    def _validate_and_process(self) -> None:
        """Validate the entity definition, process key type, process indices and process members."""
        if not self.name:
            raise CodeGenerationError(f"Entity in {self.source_file} is missing a name")

        validate_ids(
            [(member.get('name'), member.get('id')) for member in self.data.get('members', [])],
            f"Entity '{self.name}' in {self.source_file}",
            "member",
        )
        
        # Process key type if a key is defined
        if self.key:
            for member in self.data.get('members', []):
                if member.get('name') == self.key:
                    self.key_type = member.get('type')
                    break
            
            if not self.key_type:
                raise CodeGenerationError(
                    f"Entity '{self.name}' in {self.source_file} defines key '{self.key}' "
                    f"but no matching member found"
                )
            
        # Store the processed key_type back in the data
        self.data['key_type'] = self.key_type

        # Check if the entity has indices
        for member in self.data.get('members', []):
            if member.get('index_type', 'None') != 'None':
                if member.get('type') != 'string':
                    raise CodeGenerationError( f"Entity {self.name} in {self.source_file} has specified index type on a non-string member - this is not supported")
                self.has_indices = True
                break

        # Store has_indices in template data
        self.data['has_indices'] = self.has_indices

        self.process_members()
    
    def process_members(self) -> None:
        """Process each member of the entity and add default values."""
        for member in self.data.get('members', []):

            # Add default values for 'format'
            if 'format' not in member:
                if   member.get('type') == 'string':                                                member['format'] = 'String'
                elif member.get('type').startswith('int') or member.get('type').startswith('uint'): member['format'] = 'Integer'
                elif member.get('type') in ['double']:                                              member['format'] = 'Decimal'
                elif member.get('type') in ['bool']:                                                member['format'] = 'Boolean'
                elif member.get('type') in ['date']:                                                member['format'] = 'Date'
                elif member.get('type') in ['datetime']:                                            member['format'] = 'DateTime'
                else:
                    raise CodeGenerationError(f"Entity '{self.name}' in {self.source_file} has member '{member.get('name')}' with unsupported type '{member.get('type')}' - cannot determine format")
                
            # Add default value for ui_read_only (false for all members by default)
            if 'ui_read_only' not in member:
                member['ui_read_only'] = False
            # Add default value for optional (false for all members by default)
            if 'optional' not in member:
                member['optional'] = False

            cpp_type = self.types_data.get(member.get('type')).get('cpp')
            member['cpp_storage_type'] = cpp_type if not member['optional'] else f"std::optional<{cpp_type}>"

class TemplateMetadata:
    """Represents metadata extracted from a template file."""
    
    def __init__(self, template_path: Path):
        self.template_path = template_path
        self.metadata = self._parse_metadata()
    
    def _parse_metadata(self) -> Dict[str, str]:
        """Parse metadata from template comments."""
        metadata = {}
        meta_regex = re.compile(r"//\s*(\w+):\s*(.*)")
        
        try:
            with open(self.template_path, 'r', encoding='utf-8') as f:
                in_metadata_block = False
                for line in f:
                    line = line.strip()
                    if line == "{#":
                        continue
                    if line == "// codegen-metadata":
                        in_metadata_block = True
                        continue
                    if in_metadata_block and line == "#}":
                        break
                    if in_metadata_block:
                        match = meta_regex.match(line)
                        if match:
                            key, value = match.groups()
                            metadata[key.strip()] = value.strip()
        except Exception as e:
            raise CodeGenerationError(f"Failed to parse metadata from {self.template_path}: {e}")
        
        return metadata
    
    @property
    def output_path(self) -> Optional[str]:
        """Get the output path from metadata."""
        return self.metadata.get('output_path')
    
    @property
    def is_valid(self) -> bool:
        """Check if the template has valid metadata."""
        return self.output_path is not None


class CodeGenerator:
    """Main code generator class that orchestrates the generation process."""
    
    def __init__(
        self,
        definitions_dir: Path,
        template_dir: Path,
        output_dir: Path,
        cache_file: Optional[Path] = None,
    ):
        self.definitions_dir = definitions_dir
        self.template_dir = template_dir
        self.output_dir = output_dir
        self.types_data = {}
        self.entities_by_type: Dict[str, List[EntityDefinition]] = {}
        self.jinja_env = None
        self.cache_file = cache_file or Path(__file__).parent.resolve() / '.codegen_cache.json'
        self._cache: Dict[str, Any] = {}
        self._load_cache()
    
    def get_available_entity_types(self) -> List[str]:
        """Get a list of available entity types from the definitions directory."""
        entity_types = []
        try:
            for filename in os.listdir(self.definitions_dir):
                if filename.endswith('_entities.toml'):
                    entity_type = filename.replace('_entities.toml', '')
                    entity_types.append(entity_type)
        except OSError as e:
            raise CodeGenerationError(f"Failed to list definitions directory: {e}")
        
        return sorted(entity_types)
    
    def load_types_definition(self) -> None:
        """Load the base types definition from types.toml."""
        types_path = self.definitions_dir / 'types.toml'
        print(f"Loading base types from: {types_path}")
        
        try:
            with open(types_path, 'rb') as f:
                self.types_data = tomli.load(f)
        except Exception as e:
            raise CodeGenerationError(f"Could not load 'types.toml': {e}")
    
    def load_entity_definitions(self) -> None:
        """Load all entity definitions from TOML files."""
        print(f"Loading entity definitions from: {self.definitions_dir}")
        
        try:
            filenames = sorted(os.listdir(self.definitions_dir))
        except OSError as e:
            raise CodeGenerationError(f"Failed to list definitions directory: {e}")
        
        for filename in filenames:
            if filename == 'types.toml' or not filename.endswith('.toml'):
                continue
            
            filepath = self.definitions_dir / filename
            print(f"  - Processing {filepath.name}...")
            
            # Extract entity type from filename
            entity_type = filename.replace('_entities.toml', '')
            
            try:
                with open(filepath, 'rb') as f:
                    entity_file_data = tomli.load(f)
            except Exception as e:
                raise CodeGenerationError(f"Failed to load {filepath}: {e}")
            
            if 'entities' not in entity_file_data:
                continue
            
            # Process entities for this type
            entities = []
            for entity_data in entity_file_data['entities']:
                try:
                    entity = EntityDefinition(entity_data, entity_type, filepath.name, self.types_data)
                    entities.append(entity)
                except CodeGenerationError as e:
                    raise CodeGenerationError(f"Error processing entity in {filepath.name}: {e}")
            
            validate_ids(
                [(entity.name, entity.data.get('id')) for entity in entities],
                f"{filepath.name}",
                "entity",
            )

            self.entities_by_type[entity_type] = entities
    
    def setup_jinja_environment(self) -> None:
        """Set up the Jinja2 environment for template rendering."""
        self.jinja_env = Environment(
            loader=FileSystemLoader(self.template_dir),
            trim_blocks=True,
            lstrip_blocks=True
        )
        
        # Add custom filters
        self.jinja_env.filters['capitalise_first'] = self._capitalise_first_filter
        self.jinja_env.filters['pascal_case'] = self._pascal_case_filter
        self.jinja_env.filters['camel_case'] = self._camel_case_filter
        self.jinja_env.filters['snake_case'] = self._snake_case_filter
    
    def _capitalise_first_filter(self, text: str) -> str:
        """Jinja2 filter to capitalize the first letter of a string."""
        if not text:
            return text
        return text[0].upper() + text[1:]
    
    def _pascal_case_filter(self, text: str) -> str:
        """Jinja2 filter to convert text to PascalCase."""
        if not text:
            return text
        # Split on underscores, spaces, or hyphens and capitalize each word
        words = re.split(r'[_\s-]+', text)
        return ''.join(word.capitalize() for word in words if word)
    
    def _camel_case_filter(self, text: str) -> str:
        """Jinja2 filter to convert text to (lower)camelCase."""
        if not text:
            return text
        pascal_case = self._pascal_case_filter(text)
        return pascal_case[0].lower() + pascal_case[1:] if pascal_case else pascal_case
    
    def _snake_case_filter(self, text: str) -> str:
        """Jinja2 filter to convert text to snake_case."""
        if not text:
            return text
        
        # Handle sequences of consecutive uppercase letters followed by lowercase
        # This converts "FXRate" to "FX_Rate" first
        text = re.sub('([A-Z]+)([A-Z][a-z])', r'\1_\2', text)
        
        # Insert underscore before uppercase letters that follow lowercase letters
        # This converts "FX_Rate" to "FX_rate" and handles cases like "myVariable"
        text = re.sub('([a-z])([A-Z])', r'\1_\2', text)
        
        return text.lower()
    
    def generate_for_entity_type(self, entity_type: str) -> None:
        """Generate code for a specific entity type."""
        if entity_type not in self.entities_by_type:
            available_types = list(self.entities_by_type.keys())
            raise CodeGenerationError(
                f"Entity type '{entity_type}' not found. Available types: {available_types}"
            )
        
        entities = self.entities_by_type[entity_type]
        print(f"\nProcessing templates for entity type: {entity_type}")
        
        # Check if template directory exists for this entity type
        entity_template_dir = self.template_dir / entity_type
        if not entity_template_dir.exists():
            print(f"  - No template directory found for {entity_type} (expected: {entity_template_dir})")
            return
        
        # Prepare data model for templates
        entity_data_model = {
            'types': self.types_data.get('types', {}),
            'entities': [entity.data for entity in entities],
            'entities_by_type': {et: [e.data for e in ents] for et, ents in self.entities_by_type.items()},
            'current_entity_type': entity_type,
        }
        
        # Find and process all .j2 templates
        template_paths = list(entity_template_dir.rglob('*.j2'))
        if not template_paths:
            print(f"  - No templates found in {entity_template_dir}")
            return
        
        for template_path in template_paths:
            self._process_template(template_path, entity_data_model)
    
    def _process_template(self, template_path: Path, data_model: Dict[str, Any]) -> None:
        """Process a single template file."""
        relative_template_path = template_path.relative_to(self.template_dir).as_posix()
        
        try:
            metadata = TemplateMetadata(template_path)
            
            if not metadata.is_valid:
                print(f"  - Skipping {relative_template_path} (no 'output_path' defined in metadata)")
                return

            cache_entry = self._cache.get(relative_template_path, {})
            input_signature = self._calculate_input_signature(relative_template_path)

            output_path = self.output_dir / metadata.output_path

            if cache_entry.get('input_signature') == input_signature and output_path.exists():
                print(f"  (-) Skipping {relative_template_path} (inputs unchanged, output exists)")
                return

            template = self.jinja_env.get_template(relative_template_path)
            output_content = template.render(data_model)

            # Write the output file
            output_path.parent.mkdir(parents=True, exist_ok=True)

            print(f"  (+) Writing {output_path}")
            with open(output_path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(output_content)

            # Update the cache only after the output has been written
            self._cache[relative_template_path] = {
                'input_signature': input_signature,
                'output_path': metadata.output_path,
                'written_at': time.time()
            }
            self._save_cache()
                
        except Exception as e:
            raise CodeGenerationError(f"Failed to process template {template_path}: {e}")

    def _calculate_input_signature(self, relative_template_path: str) -> str:
        """Hash every source input that can affect a generated artifact."""
        hasher = hashlib.sha256()

        script_dir = Path(__file__).parent.resolve()
        generator_paths = sorted(
            (path for path in script_dir.rglob('*.py') if path.is_file()),
            key=lambda path: path.relative_to(script_dir).as_posix(),
        )
        definition_paths = sorted(
            (path for path in self.definitions_dir.rglob('*.toml') if path.is_file()),
            key=lambda path: path.relative_to(self.definitions_dir).as_posix(),
        )
        template_names = sorted(self._get_template_dependencies(relative_template_path))

        self._update_signature(hasher, 'generator', script_dir, generator_paths)
        self._update_signature(hasher, 'definition', self.definitions_dir, definition_paths)

        for template_name in template_names:
            template_path = self.template_dir / template_name
            self._update_signature(
                hasher,
                'template',
                self.template_dir,
                [template_path],
            )

        return hasher.hexdigest()

    def _get_template_dependencies(self, template_name: str) -> set[str]:
        """Return the transitive set of statically referenced Jinja templates."""
        dependencies: set[str] = set()
        pending = [template_name]

        while pending:
            dependency = pending.pop()
            if dependency in dependencies:
                continue

            dependencies.add(dependency)
            source, _, _ = self.jinja_env.loader.get_source(self.jinja_env, dependency)
            referenced = meta.find_referenced_templates(self.jinja_env.parse(source))

            for referenced_template in referenced:
                if referenced_template is None:
                    # A dynamic include/import cannot be resolved statically, so
                    # conservatively depend on every template.
                    return {
                        path.relative_to(self.template_dir).as_posix()
                        for path in self.template_dir.rglob('*.j2')
                        if path.is_file()
                    }
                pending.append(referenced_template)

        return dependencies

    @staticmethod
    def _update_signature(
        hasher: Any,
        input_kind: str,
        root: Path,
        paths: List[Path],
    ) -> None:
        """Add paths and contents to a fingerprint without relying on mtimes."""
        for path in paths:
            relative_path = path.relative_to(root).as_posix()
            hasher.update(input_kind.encode('utf-8'))
            hasher.update(b'\0')
            hasher.update(relative_path.encode('utf-8'))
            hasher.update(b'\0')
            hasher.update(path.read_bytes())
            hasher.update(b'\0')
    
    def generate_all(self, target_entity_type: Optional[str] = None) -> None:
        """Generate code for all entity types or a specific one."""
        print("\n--- Generating Files ---")
        
        if target_entity_type:
            print(f"Filtering to entity type: {target_entity_type}")
            self.generate_for_entity_type(target_entity_type)
        else:
            print("Generating for all entity types")
            for entity_type in self.entities_by_type.keys():
                self.generate_for_entity_type(entity_type)
        
        print("\nCode generation complete.")

    def _load_cache(self) -> None:
        """Load the template mtime cache from disk (silent if missing)."""
        try:
            if self.cache_file.exists():
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    self._cache = json.load(f)
            else:
                self._cache = {}
        except Exception as e:
            raise CodeGenerationError(f"Failed to read cache file {self.cache_file}: {e}")

    def _save_cache(self) -> None:
        """Persist the template mtime cache to disk."""
        try:
            # ensure output dir exists before writing cache
            self.output_dir.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            raise CodeGenerationError(f"Failed to write cache file {self.cache_file}: {e}")


def main():
    """Main entry point for the code generation script."""
    parser = argparse.ArgumentParser(
        description="ARQ Code Generation Script - Generate C++ code from TOML entity definitions"
    )
    parser.add_argument(
        '--definitions-dir', 
        required=True, 
        type=Path, 
        help="Path to the directory containing TOML definitions"
    )
    parser.add_argument(
        '--template-dir', 
        required=True, 
        type=Path, 
        help="Root path to the directory containing Jinja2 templates"
    )
    parser.add_argument(
        '--output-dir', 
        required=True, 
        type=Path, 
        help="Root path to the project source code directory for placing generated files"
    )
    parser.add_argument(
        '--entity-type', 
        type=str, 
        help="Generate code for a specific entity type (e.g., 'refdata', 'mktdata'). "
             "If not specified, generates for all entity types"
    )
    parser.add_argument(
        '--list-types', 
        action='store_true', 
        help="List available entity types and exit"
    )
    
    args = parser.parse_args()
    
    try:
        generator = CodeGenerator(args.definitions_dir, args.template_dir, args.output_dir)
        
        # Handle list types option
        if args.list_types:
            available_types = generator.get_available_entity_types()
            if available_types:
                print("Available entity types:")
                for entity_type in available_types:
                    print(f"  - {entity_type}")
            else:
                print("No entity types found in the definitions directory.")
            return
        
        # Load definitions and generate code
        generator.load_types_definition()
        generator.load_entity_definitions()
        generator.setup_jinja_environment()
        generator.generate_all(args.entity_type)
        
    except CodeGenerationError as e:
        print(f"FATAL ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"UNEXPECTED ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
