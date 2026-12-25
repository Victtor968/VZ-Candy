"""Synthetic mapping, including duplicate IDs and missing roles."""

from copy import deepcopy
from io import StringIO
import json

from homeassistant.helpers import entity_registry as er
import pytest

from scripts import plan_migration

from .test_setup import _CATALOG, _FORM, configure, legacy, stub


def sample(platform, entry, rows):
    return {
        "platform": platform,
        "model": "CBDO485TWME/1-S",
        "entry": entry,
        "entities": rows,
    }


def inventory():
    def make(prefix, platform):
        return sample(
            platform,
            prefix,
            [
                {
                    "entity_id": f"sensor.{prefix}_{n}",
                    "unique_id": f"{prefix}-wash_item_{n}",
                }
                for n in range(34)
            ],
        )

    return {"old": make("a", "candy"), "new": make("b", "vz_candy")}


async def test_real_ha_registry_in_isolated_config(hass, aioclient_mock):
    stub(aioclient_mock)
    former = legacy(hass)
    result = await configure(hass, dict(_FORM, control=True, reuse=True))
    await hass.async_block_till_done()
    entry = result["result"]
    registered = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    rows = [{"entity_id": el.entity_id, "unique_id": el.unique_id} for el in registered]
    old = sample(
        "candy",
        former.entry_id,
        [
            {
                "entity_id": "button.before_start",
                "unique_id": former.entry_id + "-wash_start_button",
            },
            {
                "entity_id": "sensor.before_delay",
                "unique_id": former.entry_id + "-wash_delay",
            },
        ],
    )
    doc = {"old": old, "new": sample("vz_candy", entry.entry_id, rows)}
    plan = plan_migration.compare(doc)
    assert not plan["unmatched_old"]
    assert len(plan["unmatched_new"]) == len(rows) - 2
    assert plan["candidates"]["button.before_start"].startswith("button.")
    assert plan["candidates"]["sensor.before_delay"].startswith("sensor.")
    assert not er.async_entries_for_config_entry(er.async_get(hass), former.entry_id)
    assert former.data["simply_fi_programs"] == _CATALOG["simply_fi_programs"]


@pytest.mark.parametrize(
    "case",
    [
        "complete",
        "extra",
        "missing",
        "wrong_domain",
        "duplicate",
        "another",
        "secret",
        "model",
        "foreign",
        "empty",
    ],
)
def test_mapping_is_local_and_non_destructive(monkeypatch, capsys, case):
    obj = inventory()
    new = obj["new"]["entities"]
    old = obj["old"]["entities"]
    expected = 2
    if case == "complete":
        new.reverse()
        expected = 0
    elif case == "extra":
        old.pop()
        expected = 1
    elif case == "missing":
        new.pop()
        expected = 1
    elif case == "wrong_domain":
        new[0]["entity_id"] = "switch.example"
        expected = 1
    elif case == "duplicate":
        new.append(new[-1])
    elif case == "another":
        new[0]["unique_id"] = "other-wash_start_button"
    elif case == "secret":
        obj["old"]["password"] = "never-print"
    elif case == "model":
        obj["old"]["model"] = "OTHER"
    elif case == "foreign":
        obj["new"]["platform"] = "candy"
    else:
        new.clear()
    before = deepcopy(obj)
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(obj)))
    assert plan_migration.main() == expected
    out, err = capsys.readouterr()
    assert "never-print" not in err + out
    if expected == 2:
        assert not out and err
        with pytest.raises(ValueError):
            plan_migration.compare(obj)
    else:
        result = plan_migration.compare(obj)
        assert json.loads(out) == result
        assert len(result["candidates"]) == 34 - expected
        assert result["candidates"]["sensor.a_5"] == "sensor.b_5"
        assert bool(result["unmatched_old"]) == (case in ("wrong_domain", "missing"))
        assert bool(result["unmatched_new"]) == (case in ("wrong_domain", "extra"))
    assert obj == before
