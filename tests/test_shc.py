import logging
import sys
import types

import pytest

from shadowtrackr_lib.shc import should_run


@pytest.mark.parametrize(
    "roles,expected",
    [
        ([], True),  # standalone
        (None, True),
        (["indexer", "kv_store"], True),  # roles, but none of them SHC
        (["shc_captain", "shc_member", "kv_store"], True),  # captain
        (["shc_captain"], True),
        (["shc_member", "kv_store"], False),  # member that is not the captain
        (["shc_member"], False),
    ],
)
def test_should_run_per_role_set(roles, expected):
    run, reason = should_run(roles)
    assert run is expected
    assert reason


def test_member_reason_mentions_the_captain():
    run, reason = should_run(["shc_member"])
    assert not run
    assert "captain" in reason


@pytest.fixture()
def common(monkeypatch):
    # The wiring reads the roles from splunkd via solnlib, which plain `make test`
    # does not install; `make test-bundled` runs these against the bundled libraries.
    pytest.importorskip("solnlib")
    # import_declare_test only prepends the add-on's lib/ to sys.path, which
    # PYTHONPATH already did here; it is generated, so the tests stub it.
    monkeypatch.setitem(sys.modules, "import_declare_test", types.ModuleType("import_declare_test"))
    import shadowtrackr_common

    class FakeServerInfo:
        roles = []
        error = None

        def __init__(self, session_key):
            pass

        def to_dict(self):
            if FakeServerInfo.error:
                raise FakeServerInfo.error
            return {"server_roles": FakeServerInfo.roles}

    monkeypatch.setattr(shadowtrackr_common, "ServerInfo", FakeServerInfo)
    return shadowtrackr_common, FakeServerInfo


def test_wiring_runs_standalone_quietly(common, caplog):
    shadowtrackr_common, fake = common
    fake.roles, fake.error = ["kv_store"], None
    with caplog.at_level(logging.INFO, logger="test_shc_wiring"):
        assert shadowtrackr_common.should_run_on_this_node("key", logging.getLogger("test_shc_wiring"))
    assert not caplog.records  # the "running" reason is DEBUG, not operator noise


def test_wiring_skips_member_with_info(common, caplog):
    shadowtrackr_common, fake = common
    fake.roles, fake.error = ["shc_member"], None
    with caplog.at_level(logging.DEBUG, logger="test_shc_wiring"):
        assert not shadowtrackr_common.should_run_on_this_node("key", logging.getLogger("test_shc_wiring"))
    assert [r.levelno for r in caplog.records] == [logging.INFO]
    assert "captain" in caplog.records[0].getMessage()


def test_wiring_skips_when_roles_unreadable(common, caplog):
    shadowtrackr_common, fake = common
    fake.roles, fake.error = [], RuntimeError("splunkd not ready")
    with caplog.at_level(logging.DEBUG, logger="test_shc_wiring"):
        assert not shadowtrackr_common.should_run_on_this_node("key", logging.getLogger("test_shc_wiring"))
    assert [r.levelno for r in caplog.records] == [logging.WARNING]
    assert "splunkd not ready" in caplog.records[0].getMessage()
