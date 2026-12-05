"""
services/skill_extractor.py
Rule-based skill normalization and context-aware extraction.
Pairs with Gemini semantic evaluation so abbreviations and equivalents
are normalized accurately without treating ambiguous tokens as false positives.
"""

from dataclasses import dataclass
import re
from typing import Dict, List, Set, Tuple


@dataclass(frozen=True)
class CanonicalSkillSpec:
    canonical_name: str
    category: str
    aliases: Tuple[str, ...]
    # Optional context terms required when an alias is short/ambiguous (e.g., "py", "go", "r")
    context_required_aliases: Tuple[str, ...] = ()


# Curated skill dictionary for software, backend, full-stack, data, ML, cloud & DevOps roles.
SKILL_TAXONOMY: Tuple[CanonicalSkillSpec, ...] = (
    # Programming Languages
    CanonicalSkillSpec(
        "Python",
        "Programming Language",
        ("python", "python3", "python 3", "py"),
        context_required_aliases=("py",),
    ),
    CanonicalSkillSpec("JavaScript", "Programming Language", ("javascript", "js", "ecmascript", "es6")),
    CanonicalSkillSpec("TypeScript", "Programming Language", ("typescript", "ts"), context_required_aliases=("ts",)),
    CanonicalSkillSpec("Java", "Programming Language", ("java", "core java", "java 17", "java 8")),
    CanonicalSkillSpec("C++", "Programming Language", ("c++", "cpp")),
    CanonicalSkillSpec("C#", "Programming Language", ("c#", "csharp", "c-sharp")),
    CanonicalSkillSpec("Go", "Programming Language", ("golang", "go language", "go"), context_required_aliases=("go",)),
    CanonicalSkillSpec("SQL", "Programming Language", ("sql", "structured query language", "t-sql", "pl/sql")),
    CanonicalSkillSpec("Bash / Shell Scripting", "Programming Language", ("bash", "shell scripting", "shell script")),
    CanonicalSkillSpec("R", "Programming Language", ("r programming", "rstudio", "r language")),

    # Web & Backend Frameworks
    CanonicalSkillSpec("Flask", "Framework / Library", ("flask", "flask-restful", "flask-sqlalchemy")),
    CanonicalSkillSpec("Django", "Framework / Library", ("django", "django rest framework", "drf")),
    CanonicalSkillSpec("FastAPI", "Framework / Library", ("fastapi", "fast api")),
    CanonicalSkillSpec("Node.js", "Framework / Library", ("node.js", "nodejs", "node js")),
    CanonicalSkillSpec("Express.js", "Framework / Library", ("express.js", "expressjs", "express")),
    CanonicalSkillSpec("React", "Framework / Library", ("react", "react.js", "reactjs")),
    CanonicalSkillSpec("Next.js", "Framework / Library", ("next.js", "nextjs")),
    CanonicalSkillSpec("Spring Boot", "Framework / Library", ("spring boot", "springboot", "spring framework")),
    CanonicalSkillSpec("HTML5", "Web Technology", ("html5", "html")),
    CanonicalSkillSpec("CSS3", "Web Technology", ("css3", "css", "tailwind", "bootstrap")),

    # API & Architecture Concepts
    CanonicalSkillSpec(
        "REST APIs",
        "Architecture / APIs",
        ("rest api", "rest apis", "restful api", "restful apis", "restful services", "rest services", "restful web services"),
    ),
    CanonicalSkillSpec("GraphQL", "Architecture / APIs", ("graphql",)),
    CanonicalSkillSpec("Microservices", "Architecture / APIs", ("microservices", "microservice architecture")),
    CanonicalSkillSpec(
        "Object-Oriented Programming",
        "Core CS / Engineering",
        ("object-oriented programming", "object oriented programming", "oop", "oops"),
    ),
    CanonicalSkillSpec("Data Structures & Algorithms", "Core CS / Engineering", ("data structures", "dsa", "algorithms")),
    CanonicalSkillSpec("System Design", "Core CS / Engineering", ("system design", "distributed systems", "scalability")),

    # Databases
    CanonicalSkillSpec("PostgreSQL", "Database", ("postgresql", "postgres", "psql")),
    CanonicalSkillSpec("MySQL", "Database", ("mysql",)),
    CanonicalSkillSpec("MongoDB", "Database", ("mongodb", "mongo", "pymongo", "mongodb atlas")),
    CanonicalSkillSpec("Redis", "Database", ("redis",)),
    CanonicalSkillSpec("SQLite", "Database", ("sqlite", "sqlite3")),
    CanonicalSkillSpec("Database Design & Indexing", "Database", ("database design", "schema design", "normalization", "sql indexing")),

    # Data, Analytics & ML
    CanonicalSkillSpec("Pandas", "Data / ML Library", ("pandas",)),
    CanonicalSkillSpec("NumPy", "Data / ML Library", ("numpy",)),
    CanonicalSkillSpec("Scikit-learn", "Data / ML Library", ("scikit-learn", "sklearn")),
    CanonicalSkillSpec("PyTorch", "Data / ML Library", ("pytorch",)),
    CanonicalSkillSpec("TensorFlow", "Data / ML Library", ("tensorflow", "keras")),
    CanonicalSkillSpec("Data Visualization", "Data / ML Library", ("matplotlib", "seaborn", "plotly", "chart.js", "tableau", "power bi")),
    CanonicalSkillSpec("Statistics & Probability", "Data / ML Concept", ("statistics", "hypothesis testing", "regression", "a/b testing")),
    CanonicalSkillSpec("Natural Language Processing", "Data / ML Concept", ("nlp", "natural language processing", "transformers", "llm")),

    # Cloud, DevOps & Tools
    CanonicalSkillSpec("Docker", "DevOps / Cloud", ("docker", "dockerfile", "docker-compose", "docker compose")),
    CanonicalSkillSpec("Kubernetes", "DevOps / Cloud", ("kubernetes", "k8s")),
    CanonicalSkillSpec("AWS", "DevOps / Cloud", ("aws", "amazon web services", "ec2", "s3", "aws lambda")),
    CanonicalSkillSpec("Google Cloud Platform", "DevOps / Cloud", ("gcp", "google cloud", "google cloud platform")),
    CanonicalSkillSpec("Microsoft Azure", "DevOps / Cloud", ("azure", "microsoft azure")),
    CanonicalSkillSpec("CI/CD", "DevOps / Cloud", ("ci/cd", "ci cd", "github actions", "jenkins", "gitlab ci")),
    CanonicalSkillSpec("Terraform", "DevOps / Cloud", ("terraform", "infrastructure as code", "iac")),
    CanonicalSkillSpec("Linux", "Development Tool", ("linux", "ubuntu", "unix")),
    CanonicalSkillSpec("Git", "Development Tool", ("git", "github", "gitlab", "version control")),
    CanonicalSkillSpec("Unit Testing / Pytest", "Testing / Quality", ("pytest", "unittest", "unit testing", "tdd", "jest")),

    # Soft Skills
    CanonicalSkillSpec("Communication", "Soft Skill", ("communication", "technical writing", "documentation", "presented")),
    CanonicalSkillSpec("Teamwork & Collaboration", "Soft Skill", ("teamwork", "collaboration", "cross-functional", "agile team")),
    CanonicalSkillSpec("Problem Solving", "Soft Skill", ("problem solving", "problem-solving", "troubleshooting", "debugging")),
    CanonicalSkillSpec("Ownership & Leadership", "Soft Skill", ("leadership", "mentored", "led a team", "ownership")),
)

PROGRAMMING_CONTEXT_WORDS = {
    "flask", "django", "fastapi", "pandas", "numpy", "script", "code", "backend",
    "api", "developer", "programming", "software", "pip", "pytest", "oop",
}


def _build_alias_lookup() -> Dict[str, CanonicalSkillSpec]:
    lookup: Dict[str, CanonicalSkillSpec] = {}
    for spec in SKILL_TAXONOMY:
        lookup[spec.canonical_name.lower()] = spec
        for alias in spec.aliases:
            lookup[alias.lower()] = spec
    return lookup


ALIAS_LOOKUP = _build_alias_lookup()


def normalize_skill_name(raw_skill: str, context_text: str = "") -> str:
    """
    Normalize equivalent skill names (e.g. 'RESTful services' -> 'REST APIs').
    Ambiguous short tokens like 'py' only normalize to 'Python' when programming
    context is present in the surrounding text.
    """
    cleaned = (raw_skill or "").strip()
    if not cleaned:
        return ""
    key = cleaned.lower()
    spec = ALIAS_LOOKUP.get(key)
    if not spec:
        return cleaned

    if key in spec.context_required_aliases and context_text:
        lower_ctx = context_text.lower()
        if not any(word in lower_ctx for word in PROGRAMMING_CONTEXT_WORDS):
            return cleaned
    return spec.canonical_name


def extract_rule_based_skills(text: str) -> List[Dict[str, str]]:
    """
    Identify standardized skills present in text using boundary-safe regex matching
    and context checks for ambiguous abbreviations.
    Returns a sorted list of dicts: {skill_name, category, matched_alias, context_snippet}.
    """
    if not text:
        return []

    lower_text = text.lower()
    has_prog_context = any(
        re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", lower_text)
        for w in PROGRAMMING_CONTEXT_WORDS
    )

    found: Dict[str, Dict[str, str]] = {}
    for spec in SKILL_TAXONOMY:
        for alias in spec.aliases:
            if alias in spec.context_required_aliases and not has_prog_context:
                continue
            # Boundary-safe match accommodating symbols like C++, C#, Node.js, CI/CD
            pattern = rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])"
            match = re.search(pattern, lower_text)
            if match:
                start = max(0, match.start() - 45)
                end = min(len(text), match.end() + 45)
                snippet = text[start:end].replace("\n", " ").strip()
                if spec.canonical_name not in found:
                    found[spec.canonical_name] = {
                        "skill_name": spec.canonical_name,
                        "category": spec.category,
                        "matched_alias": alias,
                        "context_snippet": snippet,
                    }
                break

    return sorted(found.values(), key=lambda item: (item["category"], item["skill_name"]))


def get_canonical_skill_names(text: str) -> Set[str]:
    """Return just the set of canonical skill names matched in text."""
    return {item["skill_name"] for item in extract_rule_based_skills(text)}
