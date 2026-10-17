"""
Unit and structural tests for the Generative UI Design Tokens and Report Preset.
Conforms strictly to Ticket 02 acceptance criteria and ADR 0003.
Zero external dependencies; uses Python standard library unittest.
"""

import os
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"
TOKENS_CSS_PATH = TEMPLATES_DIR / "report-tokens.css"
REPORT_TEMPLATE_PATH = TEMPLATES_DIR / "report-template.html"


class TestReportTokensCss(unittest.TestCase):
    """Verifies templates/report-tokens.css meets design token specification."""

    def setUp(self):
        self.assertTrue(
            TOKENS_CSS_PATH.exists(),
            f"Missing required design tokens stylesheet: {TOKENS_CSS_PATH}",
        )
        self.css_content = TOKENS_CSS_PATH.read_text(encoding="utf-8")

    def test_surface_tokens_declared(self):
        """Verifies semantic surface tokens exist in light mode."""
        for token in [
            "--surface-canvas",
            "--surface-card",
            "--surface-subtle",
            "--surface-elevated",
        ]:
            self.assertIn(
                token,
                self.css_content,
                f"Required surface token {token} missing from report-tokens.css",
            )

    def test_text_contrast_tokens_declared(self):
        """Verifies semantic text contrast tokens exist."""
        for token in [
            "--text-primary",
            "--text-secondary",
            "--text-muted",
        ]:
            self.assertIn(
                token,
                self.css_content,
                f"Required text token {token} missing from report-tokens.css",
            )

    def test_seam_and_leakage_tokens_declared(self):
        """Verifies architectural seam, leakage (crimson), and deep module tokens."""
        for token in [
            "--seam-border",
            "--seam-test",
            "--seam-leak",
            "--seam-deep",
        ]:
            self.assertIn(
                token,
                self.css_content,
                f"Required seam token {token} missing from report-tokens.css",
            )
        # Verify crimson / red tones associated with leakage
        self.assertTrue(
            re.search(r"--seam-leak\s*:\s*#[a-fA-F0-9]{3,6}", self.css_content)
            or "crimson" in self.css_content
            or "rgb" in self.css_content,
            "--seam-leak must specify an emphatic red/crimson color",
        )

    def test_recommendation_badge_tokens_declared(self):
        """Verifies recommendation badge tokens exist for all 3 Ousterhout tiers."""
        for token in [
            "--badge-strong",
            "--badge-exploring",
            "--badge-speculative",
        ]:
            self.assertIn(
                token,
                self.css_content,
                f"Required badge token {token} missing from report-tokens.css",
            )

    def test_dual_theme_support(self):
        """Verifies both media query and data-theme attribute dark theme overrides exist."""
        self.assertIn(
            "@media (prefers-color-scheme: dark)",
            self.css_content,
            "Automatic system dark theme media query missing",
        )
        self.assertTrue(
            re.search(r'\[data-theme=["\']dark["\']\]', self.css_content),
            "Manual data-theme='dark' attribute selector override missing",
        )


class TestReportTemplateHtml(unittest.TestCase):
    """Verifies templates/report-template.html meets visual report preset criteria."""

    def setUp(self):
        self.assertTrue(
            REPORT_TEMPLATE_PATH.exists(),
            f"Missing required report template: {REPORT_TEMPLATE_PATH}",
        )
        self.html_content = REPORT_TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_html5_scaffold_and_meta_tags(self):
        """Verifies valid HTML5 structure and responsive viewport meta tags."""
        lower_html = self.html_content.lower()
        self.assertTrue(
            lower_html.startswith("<!doctype html>") or "<!doctype html>" in lower_html,
            "Document must begin with <!doctype html>",
        )
        self.assertIn('<meta charset="utf-8"', lower_html)
        self.assertIn('<meta name="viewport"', lower_html)
        self.assertIn("<title>", lower_html)

    def test_hybrid_cdn_and_offline_tokens_link(self):
        """Verifies Tailwind CDN, Mermaid ESM loader, and report-tokens.css link."""
        self.assertIn("cdn.tailwindcss.com", self.html_content)
        self.assertIn("mermaid", self.html_content)
        self.assertIn("mermaid.initialize", self.html_content)
        self.assertIn("report-tokens.css", self.html_content)

    def test_header_section_and_legend(self):
        """Verifies header contains audit metadata, domain glossary anchor, and visual legend."""
        self.assertIn("<header", self.html_content)
        # Glossary reference
        self.assertTrue(
            "GLOSSARY.md" in self.html_content or "domain glossary" in self.html_content.lower(),
            "Header must link or refer to domain glossary (GLOSSARY.md)",
        )
        # Visual schematic legend items
        legend_items = ["Module", "Seam", "Leakage", "Deep Module"]
        for item in legend_items:
            self.assertIn(
                item,
                self.html_content,
                f"Legend must define '{item}' symbol representation",
            )

    def test_candidate_cards_structure(self):
        """Verifies candidate cards contain side-by-side Mermaid diagrams, files, problem/solution, and wins."""
        self.assertIn('id="candidates"', self.html_content)
        self.assertIn("<article", self.html_content)

        # Mermaid flowchart blocks
        self.assertTrue(
            "flowchart TD" in self.html_content or "flowchart LR" in self.html_content,
            "Candidate cards must include Mermaid flowchart diagrams",
        )

        # Affected files list font-mono text-xs
        self.assertIn("font-mono", self.html_content)

        # Problem & Solution headers / labels
        self.assertTrue(
            "Problem:" in self.html_content or "<strong>Problem</strong>" in self.html_content,
            "Candidate card must present a distinct Problem statement",
        )
        self.assertTrue(
            "Solution:" in self.html_content or "<strong>Solution</strong>" in self.html_content,
            "Candidate card must present a distinct Solution statement",
        )

        # Badges
        self.assertTrue(
            "Strong" in self.html_content or "Worth exploring" in self.html_content,
            "Candidate card must include Ousterhout recommendation badges",
        )

    def test_top_recommendation_card(self):
        """Verifies a highlighted summary card for the highest-leverage candidate."""
        self.assertTrue(
            'id="top-recommendation"' in self.html_content
            or "top-recommendation" in self.html_content.lower(),
            "Report must include a top recommendation section",
        )
        self.assertIn("Top Recommendation", self.html_content)

    def test_domain_vocabulary_conformance(self):
        """Verifies adherence to canonical domain terminology from GLOSSARY.md."""
        canonical_terms = ["module", "interface", "depth", "seam", "leverage", "locality"]
        lower_html = self.html_content.lower()
        for term in canonical_terms:
            self.assertIn(
                term,
                lower_html,
                f"Report template must employ canonical domain term '{term}'",
            )


if __name__ == "__main__":
    unittest.main()
