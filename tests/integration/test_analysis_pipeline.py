"""Integration tests for the analysis pipeline."""

import tempfile
from pathlib import Path

import pytest

from src.analyzer.java_parser import JavaParser
from src.analyzer.smell_detector import SmellDetector
from src.analyzer.dependency_analyzer import DependencyAnalyzer
from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import CodeEntity


# Sample Java code for testing
SAMPLE_JAVA_GOD_CLASS = '''
package com.example;

import java.util.List;
import java.util.ArrayList;

public class GodClass {
    private String field1;
    private int field2;
    private List<String> items;

    public GodClass() {}

    public void method1() { System.out.println("1"); }
    public void method2() { System.out.println("2"); }
    public void method3() { System.out.println("3"); }
    public void method4() { System.out.println("4"); }
    public void method5() { System.out.println("5"); }
    public void method6() { System.out.println("6"); }
    public void method7() { System.out.println("7"); }
    public void method8() { System.out.println("8"); }
    public void method9() { System.out.println("9"); }
    public void method10() { System.out.println("10"); }
    public void method11() { System.out.println("11"); }
    public void method12() { System.out.println("12"); }
    public void method13() { System.out.println("13"); }
    public void method14() { System.out.println("14"); }
    public void method15() { System.out.println("15"); }
    public void method16() { System.out.println("16"); }
    public void method17() { System.out.println("17"); }
    public void method18() { System.out.println("18"); }
    public void method19() { System.out.println("19"); }
    public void method20() { System.out.println("20"); }
    public void method21() { System.out.println("21"); }
}
'''

SAMPLE_JAVA_SERVICE = '''
package com.example;

public class UserService {
    private UserRepository repository;

    public UserService(UserRepository repository) {
        this.repository = repository;
    }

    public User findById(Long id) {
        return repository.findById(id);
    }

    public void save(User user) {
        repository.save(user);
    }
}
'''

SAMPLE_JAVA_REPOSITORY = '''
package com.example;

public interface UserRepository {
    User findById(Long id);
    void save(User user);
}
'''


class TestJavaParserIntegration:
    """Integration tests for Java parser."""

    def test_parse_god_class(self):
        """Test parsing a god class with many methods."""
        parser = JavaParser()
        result = parser.parse_string(SAMPLE_JAVA_GOD_CLASS, "GodClass.java")

        assert result.package == "com.example"
        assert len(result.classes) == 1
        assert result.classes[0].name == "GodClass"
        assert len(result.classes[0].methods) == 22  # constructor + 21 methods
        assert len(result.classes[0].fields) == 3

    def test_parse_service_class(self):
        """Test parsing a service class with dependency injection."""
        parser = JavaParser()
        result = parser.parse_string(SAMPLE_JAVA_SERVICE, "UserService.java")

        assert result.package == "com.example"
        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.name == "UserService"
        assert len(cls.methods) == 3  # constructor + 2 methods
        assert len(cls.fields) == 1
        assert cls.fields[0].name == "repository"

    def test_parse_interface(self):
        """Test parsing an interface."""
        parser = JavaParser()
        result = parser.parse_string(SAMPLE_JAVA_REPOSITORY, "UserRepository.java")

        assert len(result.interfaces) == 1
        iface = result.interfaces[0]
        assert iface.name == "UserRepository"
        assert iface.is_interface


class TestSmellDetectorIntegration:
    """Integration tests for smell detection."""

    @pytest.fixture
    def temp_java_project(self):
        """Create a temporary Java project structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create source directory
            src_dir = Path(tmpdir) / "src" / "main" / "java" / "com" / "example"
            src_dir.mkdir(parents=True)

            # Write Java files
            (src_dir / "GodClass.java").write_text(SAMPLE_JAVA_GOD_CLASS)
            (src_dir / "UserService.java").write_text(SAMPLE_JAVA_SERVICE)
            (src_dir / "UserRepository.java").write_text(SAMPLE_JAVA_REPOSITORY)

            # Create pom.xml to mark as Java project
            (Path(tmpdir) / "pom.xml").write_text("<project></project>")

            yield tmpdir

    def test_detect_god_class(self, temp_java_project):
        """Test detection of god class smell."""
        detector = SmellDetector()
        report = detector.analyze_directory(temp_java_project)

        # Should detect god class
        god_class_smells = [s for s in report.smells if s.smell_type.value == "god_class"]
        assert len(god_class_smells) >= 1

        # GodClass should be flagged
        god_class_names = [s.entity_name for s in god_class_smells]
        assert "GodClass" in god_class_names

    def test_no_false_positives(self, temp_java_project):
        """Test that well-designed classes aren't flagged."""
        detector = SmellDetector()
        report = detector.analyze_directory(temp_java_project)

        # UserService should not be flagged as god class
        flagged_names = [s.entity_name for s in report.smells if s.smell_type.value == "god_class"]
        assert "UserService" not in flagged_names


class TestKnowledgeGraphIntegration:
    """Integration tests for knowledge graph with analysis results."""

    @pytest.fixture
    def temp_java_project(self):
        """Create a temporary Java project structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            src_dir = Path(tmpdir) / "src" / "main" / "java" / "com" / "example"
            src_dir.mkdir(parents=True)

            (src_dir / "GodClass.java").write_text(SAMPLE_JAVA_GOD_CLASS)
            (src_dir / "UserService.java").write_text(SAMPLE_JAVA_SERVICE)

            (Path(tmpdir) / "pom.xml").write_text("<project></project>")

            yield tmpdir

    def test_populate_from_analysis(self, temp_java_project):
        """Test populating knowledge graph from analysis results."""
        # Parse files
        parser = JavaParser()
        kg = KnowledgeGraph()

        src_dir = Path(temp_java_project) / "src" / "main" / "java" / "com" / "example"
        for java_file in src_dir.glob("*.java"):
            result = parser.parse_file(java_file)

            # Add file entity
            file_entity = CodeEntity(
                path=str(java_file),
                entity_type="file",
                name=java_file.stem,
                language="java",
                line_count=result.line_count,
                method_count=result.total_method_count,
            )
            kg.add_entity(file_entity)

            # Add class entities
            for cls in result.classes:
                class_entity = CodeEntity(
                    path=str(java_file),
                    entity_type="class",
                    name=cls.name,
                    language="java",
                    line_count=cls.line_end - cls.line_start + 1,
                    method_count=len(cls.methods),
                )
                kg.add_entity(class_entity)

        # Verify knowledge graph contents
        assert kg.entity_count >= 4  # 2 files + 2 classes

        files = kg.get_entities_by_type("file")
        classes = kg.get_entities_by_type("class")

        assert len(files) == 2
        assert len(classes) == 2

        class_names = [c.name for c in classes]
        assert "GodClass" in class_names
        assert "UserService" in class_names

    def test_persistence_roundtrip(self, temp_java_project):
        """Test that knowledge graph persists and loads correctly."""
        kg_path = Path(temp_java_project) / "knowledge_graph.json"

        # Create and populate
        kg1 = KnowledgeGraph(str(kg_path))
        kg1.add_entity(CodeEntity(
            path="test.java",
            entity_type="file",
            name="Test",
            language="java",
            smells=["god_class"],
        ))

        # Load in new instance
        kg2 = KnowledgeGraph(str(kg_path))
        assert kg2.entity_count == 1

        smelly = kg2.get_entities_with_smells()
        assert len(smelly) == 1
        assert smelly[0].name == "Test"


class TestFullAnalysisPipeline:
    """Integration tests for complete analysis pipeline."""

    @pytest.fixture
    def temp_java_project(self):
        """Create a temporary Java project with various code patterns."""
        with tempfile.TemporaryDirectory() as tmpdir:
            src_dir = Path(tmpdir) / "src" / "main" / "java" / "com" / "example"
            src_dir.mkdir(parents=True)

            # God class
            (src_dir / "GodClass.java").write_text(SAMPLE_JAVA_GOD_CLASS)

            # Well-designed classes
            (src_dir / "UserService.java").write_text(SAMPLE_JAVA_SERVICE)
            (src_dir / "UserRepository.java").write_text(SAMPLE_JAVA_REPOSITORY)

            # pom.xml
            (Path(tmpdir) / "pom.xml").write_text("<project></project>")

            yield tmpdir

    def test_full_pipeline(self, temp_java_project):
        """Test complete analysis pipeline: parse -> detect smells -> populate KG."""
        parser = JavaParser()
        detector = SmellDetector()
        kg = KnowledgeGraph()

        # Step 1: Parse all Java files
        src_dir = Path(temp_java_project) / "src" / "main" / "java" / "com" / "example"
        parsed_files = []

        for java_file in parser.iter_java_files(temp_java_project):
            result = parser.parse_file(java_file)
            parsed_files.append(result)

            # Add to knowledge graph
            for cls in result.all_classes:
                entity = CodeEntity(
                    path=str(java_file),
                    entity_type="class",
                    name=cls.name,
                    language="java",
                    line_count=cls.line_end - cls.line_start + 1,
                    method_count=len(cls.methods),
                )
                kg.add_entity(entity)

        assert len(parsed_files) == 3

        # Step 2: Detect smells
        report = detector.analyze_directory(temp_java_project)
        assert len(report.smells) >= 1  # At least GodClass

        # Step 3: Update entities with smells
        for smell in report.smells:
            entity_name = smell.entity_name
            for entity in kg.all_entities:
                if entity.name == entity_name:
                    smell_type = smell.smell_type.value
                    if smell_type not in entity.smells:
                        entity.smells.append(smell_type)
                    kg.update_entity(entity.id, smells=entity.smells)

        # Step 4: Verify results
        smelly_entities = kg.get_entities_with_smells()
        assert len(smelly_entities) >= 1

        # GodClass should be marked
        god_class = next((e for e in smelly_entities if e.name == "GodClass"), None)
        assert god_class is not None
        assert "god_class" in god_class.smells

        # UserService should not have smells
        user_service = next((e for e in kg.all_entities if e.name == "UserService"), None)
        assert user_service is not None
        assert len(user_service.smells) == 0

        # Summary should reflect findings
        summary = kg.summary()
        assert summary["total_entities"] >= 3
        assert summary["entities_with_smells"] >= 1
