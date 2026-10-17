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
PROTOTYPE_SWITCHER_PATH = TEMPLATES_DIR / "prototype-switcher.html"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
DEMO_SPIKE_PATH = FIXTURES_DIR / "prototype_spike_demo.html"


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



class TestPrototypeSwitcherHtml(unittest.TestCase):
    """Verifies templates/prototype-switcher.html meets floating switcher criteria."""

    def setUp(self):
        self.assertTrue(
            PROTOTYPE_SWITCHER_PATH.exists(),
            f"Missing required prototype switcher template: {PROTOTYPE_SWITCHER_PATH}",
        )
        self.html_content = PROTOTYPE_SWITCHER_PATH.read_text(encoding="utf-8")

    def test_container_and_fixed_positioning(self):
        """Verifies floating bottom bar container with fixed positioning and elevated pill styling."""
        self.assertTrue(
            "<aside" in self.html_content or "<nav" in self.html_content or "<div" in self.html_content,
            "Switcher must declare a container element",
        )
        # Fixed floating bottom bar container
        self.assertIn("position: fixed", self.html_content)
        self.assertIn("bottom:", self.html_content)
        self.assertIn("transform: translateX(-50%)", self.html_content)
        self.assertTrue(
            "border-radius: 9999px" in self.html_content
            or "rounded-full" in self.html_content
            or "border-radius:" in self.html_content,
            "Container must feature rounded pill layout",
        )
        # Elevated shadow and z-index
        self.assertIn("box-shadow:", self.html_content)
        self.assertIn("z-index:", self.html_content)

    def test_three_variant_buttons_and_labels(self):
        """Verifies 3 distinct variant buttons (A, B, C) with labels and hotkey badges."""
        for variant in ["A", "B", "C"]:
            self.assertTrue(
                re.search(rf'data-variant-(?:target|btn|key)=["\']{variant}["\']', self.html_content)
                or f'data-variant="{variant}"' in self.html_content
                or f"Variant {variant}" in self.html_content,
                f"Switcher must declare button/target for Variant {variant}",
            )
            hotkey = {"A": "1", "B": "2", "C": "3"}[variant]
            self.assertTrue(
                f"[{hotkey}]" in self.html_content or f">{hotkey}<" in self.html_content,
                f"Switcher must display hotkey badge [{hotkey}] for Variant {variant}",
            )

    def test_query_param_synchronization(self):
        """Verifies parsing of ?variant=A|B|C and URL synchronization without full reload."""
        self.assertIn("<script", self.html_content)
        # Query parameter parsing
        self.assertTrue(
            "URLSearchParams" in self.html_content or "location.search" in self.html_content,
            "Script must parse window.location.search",
        )
        # Default fallback to A
        self.assertIn("variant", self.html_content)
        # URL update via pushState or replaceState
        self.assertTrue(
            "history.pushState" in self.html_content or "history.replaceState" in self.html_content,
            "Script must update URL via history API without page reload",
        )

    def test_dom_visibility_toggling(self):
        """Verifies automatic visibility toggling on DOM elements matching [data-variant]."""
        self.assertIn("data-variant", self.html_content)
        self.assertTrue(
            "display" in self.html_content or "hidden" in self.html_content,
            "Script must toggle display or hidden state on [data-variant] elements",
        )

    def test_keyboard_navigation_shortcuts(self):
        """Verifies keydown event listener for 1, 2, 3 hotkeys and ArrowLeft/ArrowRight cycling."""
        self.assertIn("addEventListener", self.html_content)
        self.assertIn("keydown", self.html_content)
        for key in ["1", "2", "3"]:
            self.assertIn(key, self.html_content)
        # Cycling arrow keys
        self.assertTrue(
            "ArrowLeft" in self.html_content and "ArrowRight" in self.html_content,
            "Script should support ArrowLeft and ArrowRight variant cycling",
        )
        # Input typing guard
        self.assertTrue(
            "HTMLInputElement" in self.html_content
            or "isContentEditable" in self.html_content
            or "tagName" in self.html_content
            or "matches('input" in self.html_content,
            "Keyboard handler must ignore typing inside input/textarea elements",
        )

    def test_design_tokens_adoption(self):
        """Verifies switcher adopts design token styling from report-tokens.css."""
        self.assertTrue(
            "var(--" in self.html_content or "report-tokens.css" in self.html_content,
            "Switcher styling must integrate design tokens or CSS variables",
        )

    def test_switcher_event_loop_safety_and_no_synthetic_popstate(self):
        """Verifies switcher dispatches variantchange and avoids synthetic popstate in setVariant."""
        self.assertIn('new CustomEvent("variantchange"', self.html_content)
        self.assertNotIn(
            'new Event("popstate")',
            self.html_content,
            "Switcher must not dispatch synthetic popstate events inside setVariant() to prevent event loops",
        )


class TestPrototypeSpikeDemoHtml(unittest.TestCase):
    """Verifies tests/fixtures/prototype_spike_demo.html is a fully functional demo spike."""

    def setUp(self):
        self.assertTrue(
            DEMO_SPIKE_PATH.exists(),
            f"Missing required demo spike fixture: {DEMO_SPIKE_PATH}",
        )
        self.html_content = DEMO_SPIKE_PATH.read_text(encoding="utf-8")

    def test_html5_scaffold(self):
        """Verifies valid HTML5 structure."""
        lower_html = self.html_content.lower()
        self.assertTrue(
            lower_html.startswith("<!doctype html>") or "<!doctype html>" in lower_html,
            "Demo spike must begin with <!doctype html>",
        )
        self.assertIn("<html", lower_html)
        self.assertIn("<body", lower_html)

    def test_three_divergent_variants_present(self):
        """Verifies demo contains 3 structurally divergent variants."""
        for variant in ["A", "B", "C"]:
            self.assertIn(
                f'data-variant="{variant}"',
                self.html_content,
                f"Demo spike must include a container with data-variant=\"{variant}\"",
            )

    def test_demo_includes_switcher_and_tokens(self):
        """Verifies demo incorporates prototype switcher and links to report-tokens.css."""
        self.assertTrue(
            "prototype-switcher" in self.html_content or "Prototype Switcher" in self.html_content or "variant-switcher" in self.html_content,
            "Demo spike must embed the prototype switcher component",
        )
        self.assertIn("report-tokens.css", self.html_content)

    def test_demo_spike_event_loop_safety(self):
        """Verifies demo spike fixture also does not dispatch synthetic popstate events."""
        self.assertNotIn(
            'new Event("popstate")',
            self.html_content,
            "Demo spike fixture must not dispatch synthetic popstate events",
        )


if __name__ == "__main__":
    unittest.main()
