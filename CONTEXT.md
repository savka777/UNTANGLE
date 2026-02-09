# CONTEXT.md — Demo Repository Analysis

## Selected Repository: mongobee

**Repository**: https://github.com/mongobee/mongobee
**Language**: Java
**Build System**: Maven
**Test Framework**: JUnit 4 + Mockito

### Overview

Mongobee is a Java library for MongoDB data migrations, similar to Flyway/Liquibase for SQL databases. It allows developers to track and apply schema changes and data migrations in a versioned, repeatable manner.

### Why This Repository?

1. **Clear God Classes**: `Mongobee.java` (395 lines, 25+ methods) and `ChangeEntryDao.java` (227 lines, 26 methods) are textbook examples of the God Class anti-pattern.

2. **Manageable Size**: ~16 Java source files, ~2,500 lines of code. Large enough to demonstrate real refactoring, small enough to complete in a demo.

3. **Real-World Usage**: Used in production by many projects. Refactoring it demonstrates practical value.

4. **Test Suite**: Has JUnit tests (though they require MongoDB/Fongo mock setup).

5. **Technical Debt**: 12+ years old, accumulated complexity, good candidate for modernization.

### Code Analysis Results

```
Files analyzed: 31
Entities found: 60
Code smells detected: 7

God Classes:
- Mongobee.java (25 methods, 395 lines)
- ChangeEntryDao.java (26 methods, 227 lines)

Smell Breakdown:
- god_class: 4 (2 files, 2 classes)
- long_file: 2
- high_coupling: 1
```

### Refactoring Opportunities

| Priority | Target | Action | Risk |
|----------|--------|--------|------|
| 1 | ChangeEntryDao | Extract LockDao | Medium |
| 2 | Mongobee | Extract MongobeeRunner | Medium |
| 3 | Mongobee | Extract ChangeLogService | High |
| 4 | Mongobee | Extract ChangeLogScanner | Medium |

### Architecture Notes

```
Mongobee (Main Entry Point)
├── ChangeEntryDao (Database Operations)
│   ├── Lock management
│   ├── Change entry CRUD
│   └── Index management
├── ChangeService (Change Execution)
└── ChangeEntry (Data Model)
```

### Known Issues

1. **Java Version**: Originally targeted Java 7, updated to Java 8 for compatibility
2. **Mockito Version**: Uses Mockito 1.9.0 which has CGLIB issues on Java 17+
3. **Test Dependencies**: Tests require Fongo (fake MongoDB) which is no longer maintained

### Demo Results (2026-01-31)

UNTANGLE successfully:
- Analyzed the codebase (60 entities, 7 smells)
- Generated 7-step refactoring plan
- Executed 20 commits extracting:
  - `LockDao.java` (4.9KB) - database locking logic
  - `MongobeeRunner.java` (6.5KB) - execution engine
  - `ChangeLogService.java` (4KB) - scanning logic
  - `ChangeLogScanner.java` - classpath scanning

**Lines Changed**: +3,315 added, -658 removed across 21 files

---

## Backup Repository: typeof

**Repository**: https://github.com/nicoulaj/typeof
**Language**: Java
**Build System**: Maven

### Overview

A small Java library for runtime type checking. Simpler codebase, useful as backup if mongobee demo has issues.

### Why Backup?

- Smaller (5-6 files)
- Cleaner build (no special dependencies)
- Faster analysis/refactoring cycle
- Good for quick demo if time is limited

---

## Dataset

Full Java dataset in `data/java_repos.yaml` includes 5 repositories from FreshBrew benchmark:

1. **mongobee** - MongoDB migrations (selected)
2. **typeof** - Type checking (backup)
3. **rxjava-file** - RxJava file utilities
4. **aggregate-persistence** - DDD persistence
5. **driver-binary-downloader-maven-plugin** - Maven plugin
