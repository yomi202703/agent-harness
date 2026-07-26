import pytest

from span_check import check, normalise, strip_html


def test_normalise_collapses_whitespace_and_newlines():
    assert normalise("we  walk\n the\twindow ") == "we walk the window"


def test_strip_html_removes_tags_but_keeps_text():
    assert "we walk the window" in normalise(strip_html("<p>we <b>walk</b> the window</p>"))


def test_present_span_verifies():
    # Tags sit inside the quoted phrase so the strip path is exercised on check.
    body = "<html><body><p>we  <em>walk</em> the\nwindow</p></body></html>"
    assert check("we walk the window", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


def test_absent_span_mismatches():
    assert check("we rank the window", "https://example.org/p", "paper",
                 fetcher=lambda url: "<p>we walk the window</p>") == "mismatch"


def test_fetch_failure_is_unfetchable_not_mismatch():
    def boom(url):
        raise OSError("network down")
    assert check("anything", "https://example.org/p", "paper", fetcher=boom) == "unfetchable"


def test_x_surface_is_unfetchable_by_construction():
    def never_called(url):
        raise AssertionError("the x surface must not be fetched")
    assert check("anything", "https://x.com/a/status/1", "x",
                 fetcher=never_called) == "unfetchable"


def test_empty_body_is_unfetchable_not_mismatch():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: "") == "unfetchable"


# X1: body is only tags and whitespace -> unfetchable, not mismatch
def test_tags_and_whitespace_only_body_is_unfetchable():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: "<div>  </div>\n<p></p>") == "unfetchable"


# X2: whitespace-only span -> mismatch, not verified
def test_whitespace_only_span_is_mismatch():
    assert check("   \n\t  ", "https://example.org/p", "paper",
                 fetcher=lambda url: "<p>we walk the window</p>") == "mismatch"


# X3: span only inside script -> mismatch
def test_span_only_in_script_is_mismatch():
    body = '<html><body><script>var s = "secret quote here";</script><p>other text</p></body></html>'
    assert check("secret quote here", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# X4: span only inside style -> mismatch
def test_span_only_in_style_is_mismatch():
    body = '<html><body><style>.x::before { content: "hidden span text"; }</style><p>visible</p></body></html>'
    assert check("hidden span text", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# X5: span split by a tag inside a word is verified
def test_span_split_inside_word_is_verified():
    body = "<p>hel<b>lo</b> world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X6: span whose two words are separated by a tag is verified
def test_span_words_separated_by_tag_is_verified():
    body = "<p>hello</p><p>world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X7: body with &amp; verifies a span containing the literal ampersand
def test_html_entity_ampersand_verifies_literal():
    body = "<p>cats &amp; dogs</p>"
    assert check("cats & dogs", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X8: fetcher returning an integer returns unfetchable
def test_non_string_fetcher_result_is_unfetchable():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: 42) == "unfetchable"


# X9: OSError -> unfetchable; RuntimeError propagates
def test_oserror_is_unfetchable_runtimeerror_propagates():
    def os_boom(url):
        raise OSError("network down")
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=os_boom) == "unfetchable"

    def rt_boom(url):
        raise RuntimeError("programmer error")
    with pytest.raises(RuntimeError, match="programmer error"):
        check("anything", "https://example.org/p", "paper", fetcher=rt_boom)


# X10: non-string span/url/surface each raise ValueError naming the argument
def test_non_string_args_raise_valueerror_naming_argument():
    with pytest.raises(ValueError, match="span"):
        check(123, "https://example.org/p", "paper", fetcher=lambda url: "")
    with pytest.raises(ValueError, match="url"):
        check("span", 123, "paper", fetcher=lambda url: "")
    with pytest.raises(ValueError, match="surface"):
        check("span", "https://example.org/p", 123, fetcher=lambda url: "")


# X11: x surface unfetchable without calling fetcher (AssertionError if called)
def test_x_surface_never_calls_fetcher():
    def must_not_run(url):
        raise AssertionError("fetcher must not be called for x surface")
    assert check("anything", "https://x.com/a/status/1", "x",
                 fetcher=must_not_run) == "unfetchable"


# --- Fix round 2: HTMLParser extraction (Y1-Y12) ---

# Y1: span only inside an HTML comment -> mismatch
def test_y1_span_only_in_comment_is_mismatch():
    body = "<html><body><!-- secret quote here --><p>visible text</p></body></html>"
    assert check("secret quote here", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Y2: span only inside an attribute value -> mismatch
def test_y2_span_only_in_attribute_is_mismatch():
    body = '<html><body><img alt="secret alt text" href="secret-href"><p>visible</p></body></html>'
    assert check("secret alt text", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check("secret-href", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Y3: span only inside a title element -> verified (visible page text)
def test_y3_span_in_title_is_verified():
    body = "<html><head><title>unique title phrase</title></head><body><p>other</p></body></html>"
    assert check("unique title phrase", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y4: uppercase SCRIPT and STYLE are skipped
def test_y4_uppercase_script_and_style_are_skipped():
    body = (
        "<html><body>"
        "<SCRIPT>var s = \"upper script secret\";</SCRIPT>"
        "<STYLE>.x::before { content: \"upper style secret\"; }</STYLE>"
        "<p>visible body</p>"
        "</body></html>"
    )
    assert check("upper script secret", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check("upper style secret", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Y5: script tag carrying attributes is skipped
def test_y5_script_with_attributes_is_skipped():
    body = (
        '<html><body>'
        '<script type="text/javascript" src="app.js">attr script secret</script>'
        '<p>visible</p>'
        "</body></html>"
    )
    assert check("attr script secret", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Y6: nested script does not leak the outer script's tail
def test_y6_nested_script_does_not_leak_outer_tail():
    body = (
        "<html><body>"
        "<script>outer<script>inner</script>outer_tail_secret</script>"
        "<p>after scripts</p>"
        "</body></html>"
    )
    # Depth tracking: first </script> closes the inner level only;
    # outer_tail_secret stays inside the outer script and must not verify.
    assert check("outer_tail_secret", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check("after scripts", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y7: unclosed script swallows the rest of the document
def test_y7_unclosed_script_swallows_rest():
    body = (
        "<html><body>"
        "<p>before script</p>"
        "<script>unclosed starts here"
        "<p>text after unclosed script</p>"
        "</body></html>"
    )
    assert check("text after unclosed script", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check("unclosed starts here", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check("before script", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y8: entity that decodes to angle brackets is literal text, not re-parsed as tags
def test_y8_entity_angle_brackets_are_literal():
    body = "<p>a&lt;b&gt;c</p>"
    assert check("a<b>c", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"
    # Deleting the decoded brackets (as if they were tags) must not verify.
    assert check("ac", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Y9: JSON/plain body with a fake tag-like sequence does not invent a space match
def test_y9_json_fake_tag_does_not_verify_spaced_span():
    # Space after '<' so HTMLParser does not see a start tag; body-shape guard
    # compares against the raw body. Old regex strip would turn < notag > into
    # a space and falsely verify "xy" -> "x y".
    body = '{"pair": "x < notag > y"}'
    assert check("x y", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    assert check('x < notag > y', "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y10: block boundary does not join words without a space or as one word
def test_y10_block_boundary_does_not_merge_words():
    body = "<p>hello</p><p>world</p>"
    assert check("helloworld", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"
    # Joining across the boundary with no space is the same false form.
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y11: word split by an inline tag is still verified
def test_y11_inline_tag_split_word_is_verified():
    body = "<p>hel<b>lo</b> world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# Y12: two words separated by an inline tag are still verified
def test_y12_inline_tag_between_words_is_verified():
    body = "<p>hello<em></em>world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# --- Fix round 3: template/noscript skip, no-markup unescape, empty-visible decision (Z1-Z4) ---

# Z1: span only inside a template element -> mismatch
def test_z1_span_only_in_template_is_mismatch():
    body = (
        "<html><body>"
        "<template>secret template quote</template>"
        "<p>visible text</p>"
        "</body></html>"
    )
    assert check("secret template quote", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Z2: span only inside a noscript element -> mismatch
def test_z2_span_only_in_noscript_is_mismatch():
    body = (
        "<html><body>"
        "<noscript>secret noscript quote</noscript>"
        "<p>visible text</p>"
        "</body></html>"
    )
    assert check("secret noscript quote", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Z3: no-markup body with entity sequence verifies decoded form, mismatches raw entity form
def test_z3_no_markup_entity_verifies_decoded_mismatches_raw():
    body = "cats &amp; dogs"
    assert check("cats & dogs", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"
    assert check("cats &amp; dogs", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# Z4: body that is entirely a script element -> unfetchable, not mismatch
def test_z4_entirely_script_body_is_unfetchable():
    body = '<script>var s = "only script content";</script>'
    assert check("only script content", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "unfetchable"
