# Contributing to Lead Gen Factory

Thank you for your interest in contributing to Lead Gen Factory! This document provides guidelines and instructions for contributing to the project.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Code Style Guidelines](#code-style-guidelines)
- [Testing Requirements](#testing-requirements)
- [Pull Request Process](#pull-request-process)
- [Commit Message Format](#commit-message-format)
- [Project Structure](#project-structure)
- [Reporting Issues](#reporting-issues)

## Code of Conduct

This project follows a simple code of conduct: be respectful, constructive, and collaborative. We welcome contributions from everyone.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/lead-gen-factory.git
   cd lead-gen-factory
   ```
3. **Add upstream remote**:
   ```bash
   git remote add upstream https://github.com/Catafal/lead-gen-factory.git
   ```
4. **Create a branch** for your changes:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Setup

### Prerequisites

- Python 3.12
- pip
- Git

### Installation

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate      # macOS/Linux
# .venv\Scripts\activate       # Windows

# Install dependencies
pip install -r requirements.txt

# Install playwright browsers (required for crawl4ai)
playwright install chromium
```

### Environment Setup

```bash
cp .env.example .env
# Edit .env with your API keys
```

You'll need:

- `TAVILY_API_KEY` — get one at [tavily.com](https://tavily.com)
- `OPENROUTER_API_KEY` — get one at [openrouter.ai](https://openrouter.ai)

## Code Style Guidelines

### Python

- Use **Python 3.12** features (type hints, `|` unions, etc.)
- **snake_case** for files and functions
- **PascalCase** for Pydantic models and classes
- **Max 200 lines** per function
- **Max 1000 lines** per file
- All imports at the top of the file

**Example:**

```python
from pydantic import BaseModel


class LeadSchema(BaseModel):
    business: str
    first: str | None = None
    last: str | None = None
    icp_fit_score: int
    icp_fit_reason: str
```

### Architecture Rules

- **Config:** Always use `src/config.py` for env/settings — never `os.environ` directly
- **Layer rules:** Respect the import hierarchy (see [`BACKEND_STRUCTURE.md`](BACKEND_STRUCTURE.md))
  - Agents never call other agents — the pipeline layer orchestrates
  - Schemas import nothing
  - Config imports nothing
- **Tests** go in `tests/` mirroring the `src/` structure

### Documentation

All public functions should have docstrings:

```python
def extract_lead(page_content: str, icp: ICPInput) -> LeadSchema | None:
    """Extract a structured lead from raw page content.

    Args:
        page_content: Markdown content from a crawled page.
        icp: The structured ICP to match against.

    Returns:
        A LeadSchema if a valid lead was found, None otherwise.
    """
    ...
```

## Testing Requirements

### Running Tests

```bash
# Run all tests
python -m pytest tests/

# Run specific test file
python -m pytest tests/unit/agents/test_query_generator.py

# Run with verbose output
python -m pytest tests/ -v
```

### Test Coverage

- All new features must include tests
- Test both success and error cases
- Use mocks for external API calls (Tavily, OpenRouter, crawl4ai)

### Test Structure

We use **pytest**:

```python
import pytest
from src.schemas.lead import LeadSchema


def test_lead_schema_requires_business():
    """LeadSchema should require a business name."""
    with pytest.raises(ValueError):
        LeadSchema(icp_fit_score=5, icp_fit_reason="test")


def test_lead_schema_allows_null_email():
    """Email should be optional in LeadSchema."""
    lead = LeadSchema(
        business="Acme Corp",
        icp_fit_score=7,
        icp_fit_reason="Good fit",
        date="2026-03-06",
        source_url="https://example.com",
    )
    assert lead.email is None
```

### Test Guidelines

1. **Mock external dependencies** — Don't make real API calls in tests
2. **Use descriptive test names** — Clearly state what is being tested
3. **Follow AAA pattern** — Arrange, Act, Assert
4. **Test edge cases** — Empty inputs, null values, large datasets
5. **Keep tests isolated** — No dependencies between tests

## Pull Request Process

### Before Submitting

1. **Update from upstream**:

   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Run all checks**:

   ```bash
   python -m pytest tests/
   ```

3. **Update documentation** if needed:
   - Update README.md for new features
   - Add CHANGELOG.md entry
   - Update docstrings
   - Add a memory note in `memory/learnings/` if you discover something worth documenting

### Submitting

1. **Push to your fork**:

   ```bash
   git push origin feature/your-feature-name
   ```

2. **Create Pull Request** on GitHub with:
   - Clear title describing the change
   - Detailed description of what changed and why
   - Reference any related issues (`Fixes #123`)

### PR Checklist

- [ ] Code follows style guidelines
- [ ] All tests pass
- [ ] New tests added for new features
- [ ] Documentation updated
- [ ] CHANGELOG.md updated
- [ ] Commit messages follow format
- [ ] No merge conflicts

## Commit Message Format

We follow **Conventional Commits** specification:

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Types

- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

### Examples

```
feat(agents): add ICP parser agent

Implement LLM-powered ICP parser that converts free-text markdown
into structured ICPInput Pydantic model.

Closes #12
```

```
fix(pipeline): handle empty crawl results gracefully

Fixed issue where the crawler returned empty content for some URLs,
causing the lead extractor to crash.

Fixes #8
```

```
docs: update README with pipeline architecture diagram
```

### Commit Guidelines

- Use present tense ("add feature" not "added feature")
- Use imperative mood ("move cursor to..." not "moves cursor to...")
- Keep subject line under 72 characters
- Reference issues and PRs in footer
- Explain "what" and "why", not "how"

## Project Structure

```
lead-gen-factory/
├── src/
│   ├── main.py              # CLI entry point (typer)
│   ├── config.py            # Settings from .env
│   ├── schemas/             # Pydantic models
│   │   ├── icp.py           # ICPInput schema
│   │   └── lead.py          # LeadSchema
│   ├── agents/              # LLM-powered stages
│   │   ├── icp_parser.py    # Free-text → structured ICP
│   │   ├── query_generator.py
│   │   ├── snippet_filter.py
│   │   ├── lead_extractor.py
│   │   └── icp_scorer.py
│   ├── pipeline/            # Orchestration layer
│   │   ├── searcher.py      # Tavily search (async)
│   │   ├── crawler.py       # crawl4ai crawl (async)
│   │   ├── deduplicator.py  # Fuzzy dedup
│   │   └── runner.py        # Full pipeline orchestrator
│   └── utils/
│       ├── output.py        # CSV writer + rich display
│       └── logging.py       # Logging config
├── tests/                   # Test suite
│   ├── unit/                # Unit tests (mocked)
│   └── integration/         # Integration tests
├── memory/                  # Architecture decisions & learnings
├── icp_examples/            # Example ICP files
└── docs/                    # Additional documentation
```

## Reporting Issues

### Bug Reports

Include:

- Clear description of the issue
- Steps to reproduce
- Expected vs actual behavior
- Environment (Python version, OS)
- Error messages and stack traces

### Feature Requests

Include:

- Clear description of the feature
- Use case and motivation
- Example usage
- Potential implementation approach

### Security Vulnerabilities

**Do not open public issues for security vulnerabilities.**

See [SECURITY.md](SECURITY.md) for reporting instructions.

## Development Tips

### Debugging

Enable verbose logging:

```bash
LOG_LEVEL=DEBUG python -m src.main research --icp icp.md --verbose
```

### Testing with Dry Run

```bash
# Test query generation without making search/crawl API calls
python -m src.main research --icp icp.md --dry-run
```

## License

By contributing, you agree that your contributions will be licensed under the CC BY-NC 4.0 License.

---

Thank you for contributing to Lead Gen Factory! 🏭
