#!/usr/bin/env python3
"""
scripts/internal/verify_routing.py
Zero-dependency lexical routing evaluator and collision gate for Antigravity Plugins.
Implements TF-IDF vectorization with 2x skill name term weighting, suffix stemming,
pairwise owner assertions on negative test cases, and pairwise description collision checks.
Pure Python 3 standard library only (math, re, json, pathlib, argparse, sys).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# Standard English stop words to strip before token vectorization
STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can't", "cannot", "could", "couldn't",
    "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during",
    "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't",
    "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
    "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i",
    "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's",
    "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself", "no",
    "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our",
    "ours", "ourselves", "out", "over", "own", "same", "shan't", "she", "she'd",
    "she'll", "she's", "should", "shouldn't", "so", "some", "such", "than", "that",
    "that's", "the", "their", "theirs", "them", "themselves", "then", "there",
    "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this",
    "those", "through", "to", "too", "under", "until", "up", "very", "was", "wasn't",
    "we", "we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's",
    "when", "when's", "where", "where's", "which", "while", "who", "who's", "whom",
    "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll",
    "you're", "you've", "your", "yours", "yourself", "yourselves",
}


def stem(word: str) -> str:
    """
    Lightweight suffix stemmer for English inflectional suffixes.
    Collapses -ing, -ed, -es, -s, -al and doubled consonants.
    Preserves words with length <= 3 and double-s endings (-ss).
    """
    w = word.lower()
    if len(w) <= 3:
        return w

    # -ing suffix
    if w.endswith("ing"):
        base = w[:-3]
        if len(base) >= 3:
            if len(base) >= 3 and base[-1] == base[-2] and base[-1] in "bcdfghjklmnpqrstvwxyz":
                base = base[:-1]
            return base

    # -ed suffix
    if w.endswith("ed"):
        base = w[:-2]
        if len(base) >= 3:
            if len(base) >= 3 and base[-1] == base[-2] and base[-1] in "bcdfghjklmnpqrstvwxyz":
                base = base[:-1]
            return base

    # -es suffix
    if w.endswith("es"):
        base = w[:-2]
        if len(base) >= 3:
            return base

    # -s suffix (avoiding -ss like class, pass, and short words like is, us, as)
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        if not (w.endswith("is") or w.endswith("us") or w.endswith("as")):
            return w[:-1]

    # -al suffix
    if w.endswith("al"):
        base = w[:-2]
        if len(base) >= 3:
            return base

    return w


def tokenize(text: str, remove_stop_words: bool = True) -> list[str]:
    """
    Tokenizes text by finding alphanumeric sequences, lowercasing,
    optionally filtering stop words, and applying suffix stemming.
    """
    raw_tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    tokens: list[str] = []
    for raw in raw_tokens:
        if remove_stop_words and raw in STOP_WORDS:
            continue
        tokens.append(stem(raw))
    return tokens


@dataclass
class SkillDocument:
    """Represents a loaded skill with its name, description, and source path."""
    name: str
    description: str
    path: Path

    @property
    def term_frequencies(self) -> dict[str, float]:
        """
        Returns term frequencies applying a 2x weight multiplier to tokens
        appearing in skill names relative to description tokens.
        """
        tf: dict[str, float] = {}
        # 2x weight multiplier for skill name tokens
        for token in tokenize(self.name, remove_stop_words=True):
            tf[token] = tf.get(token, 0.0) + 2.0
        # 1x weight multiplier for description tokens
        for token in tokenize(self.description, remove_stop_words=True):
            tf[token] = tf.get(token, 0.0) + 1.0
        return tf

    @property
    def description_term_frequencies(self) -> dict[str, float]:
        """Returns term frequencies computed solely from the skill description."""
        tf: dict[str, float] = {}
        for token in tokenize(self.description, remove_stop_words=True):
            tf[token] = tf.get(token, 0.0) + 1.0
        return tf


def cosine_similarity(vec1: dict[str, float], vec2: dict[str, float]) -> float:
    """Computes cosine similarity between two sparse term vectors."""
    if not vec1 or not vec2:
        return 0.0
    dot_product = sum(val * vec2[k] for k, val in vec1.items() if k in vec2)
    norm1 = math.sqrt(sum(val * val for val in vec1.values()))
    norm2 = math.sqrt(sum(val * val for val in vec2.values()))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot_product / (norm1 * norm2)


def verify_pairwise_owner(
    target_skill: str,
    declared_owner: str,
    scores: dict[str, float],
) -> tuple[bool, str]:
    """
    Verifies that on negative prompt cases, the declared owner skill strictly outranks
    the target skill under test (owner_score > target_score).
    """
    owner_score = scores.get(declared_owner, 0.0)
    target_score = scores.get(target_skill, 0.0)
    if owner_score > target_score:
        return (
            True,
            f"Owner '{declared_owner}' ({owner_score:.4f}) strictly outranks target '{target_skill}' ({target_score:.4f})",
        )
    return (
        False,
        f"Owner '{declared_owner}' ({owner_score:.4f}) failed to outrank target '{target_skill}' ({target_score:.4f})",
    )


@dataclass
class CollisionResult:
    """Represents a pairwise collision between two skills."""
    skill_a: str
    skill_b: str
    similarity: float
    severity: str  # "WARNING" or "ERROR"


class CollisionMatrix:
    """
    Calculates pairwise cosine similarity matrix across all skill descriptions.
    Flags similarities >= warn_threshold as warnings and >= error_threshold as errors.
    """
    def __init__(
        self,
        documents: list[SkillDocument],
        warn_threshold: float = 0.50,
        error_threshold: float = 0.75,
    ) -> None:
        self.documents = sorted(documents, key=lambda d: d.name)
        self.warn_threshold = warn_threshold
        self.error_threshold = error_threshold

    def compute_collisions(self) -> list[CollisionResult]:
        n = len(self.documents)
        if n < 2:
            return []

        # Build vocabulary and IDF across description term frequencies
        vocab: set[str] = set()
        doc_tokens: dict[str, dict[str, float]] = {}
        for doc in self.documents:
            tf = doc.description_term_frequencies
            doc_tokens[doc.name] = tf
            vocab.update(tf.keys())

        df: dict[str, int] = {}
        for token in vocab:
            df[token] = sum(1 for tf in doc_tokens.values() if token in tf)

        # Smooth IDF: ln((1 + N) / (1 + df)) + 1
        idf = {token: math.log((1.0 + n) / (1.0 + df[token])) + 1.0 for token in vocab}

        # Vectorize descriptions
        vectors: dict[str, dict[str, float]] = {}
        for doc in self.documents:
            tf = doc_tokens[doc.name]
            vectors[doc.name] = {token: tf[token] * idf[token] for token in tf}

        results: list[CollisionResult] = []
        for i in range(n):
            for j in range(i + 1, n):
                doc_a = self.documents[i]
                doc_b = self.documents[j]
                sim = cosine_similarity(vectors[doc_a.name], vectors[doc_b.name])
                if sim >= self.error_threshold:
                    results.append(CollisionResult(doc_a.name, doc_b.name, sim, "ERROR"))
                elif sim >= self.warn_threshold:
                    results.append(CollisionResult(doc_a.name, doc_b.name, sim, "WARNING"))

        return results


class RoutingEngine:
    """
    TF-IDF Vector Space Routing Engine.
    Indexes skills with 2x name weighting and smooth inverse document frequency.
    Ranks skills by cosine similarity against normalized prompt vectors.
    """
    def __init__(self, documents: list[SkillDocument]) -> None:
        self.documents = sorted(documents, key=lambda d: d.name)
        self.n_skills = len(self.documents)
        self._build_index()

    def _build_index(self) -> None:
        vocab: set[str] = set()
        doc_tfs: dict[str, dict[str, float]] = {}
        for doc in self.documents:
            tf = doc.term_frequencies
            doc_tfs[doc.name] = tf
            vocab.update(tf.keys())

        df: dict[str, int] = {}
        for token in vocab:
            df[token] = sum(1 for tf in doc_tfs.values() if token in tf)

        # Smooth IDF
        self.idf = {token: math.log((1.0 + self.n_skills) / (1.0 + df[token])) + 1.0 for token in vocab}

        # Compute skill vectors
        self.skill_vectors: dict[str, dict[str, float]] = {}
        for doc in self.documents:
            tf = doc_tfs[doc.name]
            self.skill_vectors[doc.name] = {token: tf[token] * self.idf[token] for token in tf}

    def route(self, prompt: str) -> list[tuple[str, float]]:
        """
        Calculates cosine similarity between prompt vector and each skill vector.
        Returns a descending sorted list of (skill_name, similarity_score).
        """
        tokens = tokenize(prompt, remove_stop_words=True)
        query_tf: dict[str, float] = {}
        for token in tokens:
            query_tf[token] = query_tf.get(token, 0.0) + 1.0

        query_vec = {token: query_tf[token] * self.idf[token] for token in query_tf if token in self.idf}

        scores: list[tuple[str, float]] = []
        for name, skill_vec in self.skill_vectors.items():
            sim = cosine_similarity(query_vec, skill_vec)
            scores.append((name, sim))

        # Deterministic sorting: score descending, name ascending
        scores.sort(key=lambda item: (-item[1], item[0]))
        return scores

    def score_map(self, prompt: str) -> dict[str, float]:
        """Returns a mapping from skill name to similarity score for a prompt."""
        return dict(self.route(prompt))


def parse_skill_frontmatter(content: str) -> tuple[str, str]:
    """
    Extracts name and description from YAML frontmatter delimited by initial `---`.
    Pure stdlib line parser.
    """
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening frontmatter '---' delimiter")

    closing_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            closing_idx = idx
            break

    if closing_idx == -1:
        raise ValueError("Unclosed frontmatter delimiter")

    name = ""
    description_lines: list[str] = []
    in_desc = False

    for idx in range(1, closing_idx):
        line = lines[idx]
        if line.startswith("name:"):
            in_desc = False
            name = line.split(":", 1)[1].strip()
        elif line.startswith("description:"):
            in_desc = True
            val = line.split(":", 1)[1].strip()
            if val and val not in (">-", "|", ">"):
                description_lines.append(val)
        elif in_desc:
            if line.startswith("  ") or line.startswith("\t"):
                description_lines.append(line.strip())
            else:
                in_desc = False

    if not name:
        raise ValueError("Missing 'name' field in frontmatter")

    description = " ".join(description_lines).strip()
    return name, description


def load_skills(skills_dir: Path) -> list[SkillDocument]:
    """Scans skills_dir for skills/*/SKILL.md and parses SkillDocuments."""
    documents: list[SkillDocument] = []
    for skill_file in sorted(skills_dir.glob("*/SKILL.md")):
        content = skill_file.read_text(encoding="utf-8")
        try:
            name, desc = parse_skill_frontmatter(content)
            documents.append(SkillDocument(name=name, description=desc, path=skill_file))
        except Exception as e:
            raise ValueError(f"Failed to parse skill frontmatter in {skill_file}: {e}") from e
    return documents


def load_eval_cases(evals_dir: Path) -> list[dict[str, Any]]:
    """Loads all eval case JSON files from evals_dir."""
    cases: list[dict[str, Any]] = []
    for case_file in sorted(evals_dir.glob("*.json")):
        try:
            data = json.loads(case_file.read_text(encoding="utf-8"))
            data["_source_path"] = str(case_file)
            cases.append(data)
        except Exception as e:
            raise ValueError(f"Failed to parse eval case JSON in {case_file}: {e}") from e
    return cases


def run_routing_evaluation(
    skills_dir: Path,
    evals_dir: Path,
    warn_threshold: float = 0.50,
    error_threshold: float = 0.75,
    min_accuracy: float = 0.95,
) -> tuple[bool, str]:
    """
    Executes cross-catalog collision matrix and eval cases routing benchmarks.
    Returns (success, formatted_summary).
    """
    output_lines: list[str] = []
    has_errors = False

    # 1. Load Skills
    skills = load_skills(skills_dir)
    output_lines.append(f"Loaded {len(skills)} skills from {skills_dir}")

    # 2. Collision Matrix
    matrix = CollisionMatrix(skills, warn_threshold=warn_threshold, error_threshold=error_threshold)
    collisions = matrix.compute_collisions()

    output_lines.append("\n=== COLLISION GATE SUMMARY ===")
    warn_count = sum(1 for c in collisions if c.severity == "WARNING")
    error_count = sum(1 for c in collisions if c.severity == "ERROR")

    if not collisions:
        output_lines.append(f"  [PASS] 0 collisions detected (warn >= {warn_threshold:.2f}, error >= {error_threshold:.2f})")
    else:
        for c in collisions:
            tag = f"[{c.severity}]"
            msg = f"  {tag} {c.skill_a} <-> {c.skill_b} : cosine similarity {c.similarity:.4f}"
            output_lines.append(msg)
            if c.severity == "ERROR":
                has_errors = True

    output_lines.append(f"  Total Checked: {len(skills)*(len(skills)-1)//2} pairs | Warnings: {warn_count} | Errors: {error_count}")

    # 3. Routing Engine & Evals Cases
    engine = RoutingEngine(skills)
    eval_cases = load_eval_cases(evals_dir)
    output_lines.append(f"\n=== ROUTING EVALUATION SUMMARY ===")
    output_lines.append(f"Loaded {len(eval_cases)} evaluation case files from {evals_dir}")

    total_positive = 0
    passed_positive = 0
    total_negative = 0
    passed_negative = 0

    for case in eval_cases:
        skill_name = case.get("skill_name", "")
        trigger = case.get("trigger", {})
        positives = trigger.get("positive", [])
        negatives = trigger.get("negative", [])

        # Positive tests: must route to skill_name as Rank #1
        for prompt in positives:
            total_positive += 1
            ranked = engine.route(prompt)
            top_skill, top_score = ranked[0] if ranked else ("", 0.0)
            if top_skill == skill_name:
                passed_positive += 1
            else:
                has_errors = True
                output_lines.append(
                    f"  [ROUTING-FAIL] Skill '{skill_name}' expected Rank #1 for prompt: '{prompt}'\n"
                    f"                 Actual: Rank #1 is '{top_skill}' ({top_score:.4f})"
                )

        # Negative tests: declared owner must strictly outrank target skill
        for neg in negatives:
            total_negative += 1
            prompt = neg.get("prompt", "")
            declared_owner = neg.get("owner", "")
            scores = engine.score_map(prompt)
            passed, detail = verify_pairwise_owner(skill_name, declared_owner, scores)
            if passed:
                passed_negative += 1
            else:
                has_errors = True
                output_lines.append(
                    f"  [PAIRWISE-FAIL] Negative prompt for '{skill_name}': '{prompt}'\n"
                    f"                  {detail}"
                )

    accuracy = (passed_positive / total_positive) if total_positive > 0 else 0.0
    output_lines.append(f"\n  Positive Test Cases : {passed_positive}/{total_positive} ({accuracy*100:.1f}%) [Threshold: >= {min_accuracy*100:.0f}%]")
    output_lines.append(f"  Negative Pairwise   : {passed_negative}/{total_negative} passed")

    if accuracy < min_accuracy:
        has_errors = True
        output_lines.append(f"  [ACCURACY-FAIL] Rank-1 routing accuracy {accuracy*100:.1f}% is below required {min_accuracy*100:.0f}%")

    if has_errors:
        output_lines.append("\nResult: EVALUATION FAILED (One or more collision errors, routing misses, or pairwise assertion violations).")
        return False, "\n".join(output_lines)

    output_lines.append("\nResult: EVALUATION PASSED (All collision gates clean, routing accuracy >= 95%, pairwise assertions met).")
    return True, "\n".join(output_lines)


def main() -> int:
    """CLI Entrypoint for verify_routing.py."""
    parser = argparse.ArgumentParser(
        description="Zero-dependency Lexical Routing Evaluator & Collision Gate for Antigravity Plugins.",
    )
    repo_root = Path(__file__).resolve().parent.parent.parent
    parser.add_argument(
        "--skills-dir",
        type=Path,
        default=repo_root / "skills",
        help="Path to the skills directory containing skill folders (default: skills)",
    )
    parser.add_argument(
        "--evals-dir",
        type=Path,
        default=repo_root / "evals" / "cases",
        help="Path to declarative evals cases directory (default: evals/cases)",
    )
    parser.add_argument(
        "--collision-warn",
        type=float,
        default=0.50,
        help="Cosine similarity threshold for diagnostic warning (default: 0.50)",
    )
    parser.add_argument(
        "--collision-error",
        type=float,
        default=0.75,
        help="Cosine similarity threshold for mechanical failure (default: 0.75)",
    )
    parser.add_argument(
        "--min-accuracy",
        type=float,
        default=0.95,
        help="Minimum Rank-1 routing accuracy for positive test cases (default: 0.95)",
    )

    args = parser.parse_args()

    success, summary = run_routing_evaluation(
        skills_dir=args.skills_dir,
        evals_dir=args.evals_dir,
        warn_threshold=args.collision_warn,
        error_threshold=args.collision_error,
        min_accuracy=args.min_accuracy,
    )

    print(summary)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
