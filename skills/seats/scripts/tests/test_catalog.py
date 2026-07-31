import pytest

import catalog

GOOD = """
### 列挙

```seat
id: enumerate
group: breadth
runtime: grok
permission: read
tools: read, grep
withhold: 他席の存在と結果, main の当たり
```

全経路を数え上げる席。

### refuter

```seat
id: refuter
group: independence
runtime: opus
permission: read
tools: read, grep
withhold: grok 席の推論過程
```

既定を refuted に置く席。
"""


def test_parse_returns_every_seat_in_order():
    seats = catalog.parse(GOOD)
    assert [s.id for s in seats] == ["enumerate", "refuter"]


def test_parse_splits_tools_and_withhold_into_tuples():
    seats = catalog.parse(GOOD)
    assert seats[0].tools == ("read", "grep")
    assert seats[0].withhold == ("他席の存在と結果", "main の当たり")


def test_parse_keeps_runtime_and_permission():
    seats = catalog.parse(GOOD)
    assert seats[1].runtime == "opus"
    assert seats[1].permission == "read"


def test_missing_withhold_is_rejected_by_seat_id():
    text = GOOD.replace("withhold: grok 席の推論過程\n", "")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


def test_empty_withhold_is_rejected():
    text = GOOD.replace("withhold: grok 席の推論過程", "withhold:")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)


def test_duplicate_id_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(GOOD + GOOD)
    assert "enumerate" in str(exc.value)


def test_unknown_group_is_rejected():
    text = GOOD.replace("group: breadth", "group: vibes")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "vibes" in str(exc.value)


def test_unknown_runtime_is_rejected():
    text = GOOD.replace("runtime: opus", "runtime: gemini")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "gemini" in str(exc.value)


def test_unknown_permission_is_rejected():
    text = GOOD.replace("permission: read\ntools: read, grep\nwithhold: grok",
                        "permission: sudo\ntools: read, grep\nwithhold: grok")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "sudo" in str(exc.value)


def test_prose_outside_fences_is_ignored():
    seats = catalog.parse("前置き\n\n" + GOOD + "\n\nあとがき\n")
    assert len(seats) == 2


def test_shipped_catalogue_parses_and_covers_every_group():
    seats = catalog.load(catalog.DEFAULT_PATH)
    assert len(seats) >= 16
    assert {s.group for s in seats} == set(catalog.GROUPS)
    assert sum(1 for s in seats if s.runtime == "opus") == 1
    assert sum(1 for s in seats if s.permission == "write") == 1
