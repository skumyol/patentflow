"""Search-term escaping for GET /files?q= (spec 009).

The failure this guards is silent: without escaping, `%` and `_` typed by a
user are SQL LIKE wildcards, so searching `%` returns every file in the firm
(looking like "search is broken") and a file genuinely titled `100%_rapor`
cannot be found by typing its name.
"""

from app.routers.files import like_pattern


class TestLikePattern:
    def test_plain_term_is_wrapped_for_substring_match(self):
        assert like_pattern("sulama") == "%sulama%"

    def test_percent_is_escaped_not_treated_as_wildcard(self):
        # Searching "100%" must look for a literal percent sign.
        assert like_pattern("100%") == "%100\\%%"

    def test_underscore_is_escaped(self):
        # LIKE `_` matches any single character; a filename underscore must not.
        assert like_pattern("rapor_1") == "%rapor\\_1%"

    def test_backslash_is_escaped_first(self):
        r"""A user-typed backslash must become a literal one.

        Order matters: escaping `%`/`_` before `\` would double-escape the
        backslashes this function itself introduced, turning `\%` into `\\%`
        -- an escaped backslash followed by a live wildcard.
        """
        assert like_pattern("a\\b") == "%a\\\\b%"
        assert like_pattern("50\\%") == "%50\\\\\\%%"

    def test_lone_wildcards_cannot_match_everything(self):
        """The whole point: `%` as a search term must not become a bare `%%`."""
        assert like_pattern("%") == "%\\%%"
        assert "%%" not in like_pattern("%").strip("%")
