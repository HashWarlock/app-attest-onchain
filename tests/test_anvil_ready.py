"""Exercise Anvil startup without a live node or wall-clock delays."""
import subprocess
from unittest.mock import Mock

import pytest

import test_issueops as suite


@pytest.fixture
def startup(monkeypatch):
    node = Mock()
    node.poll.return_value = None
    probe = Mock(return_value="31337\n")
    monkeypatch.setattr(suite.subprocess, "check_output", probe)
    clock = Mock()
    clock.monotonic.return_value = 0
    monkeypatch.setattr(suite, "time", clock)
    return node, probe, clock


def test_ready_immediately(startup):
    node, probe, clock = startup
    suite.wait_for_anvil(node)
    assert probe.call_args.args[0] == ["cast", "chain-id", "--rpc-url", suite.RPC]
    clock.sleep.assert_not_called()


def test_retry_until_ready(startup):
    node, probe, clock = startup
    probe.side_effect = [subprocess.CalledProcessError(1, "cast"), "31337\n"]
    suite.wait_for_anvil(node)
    assert probe.call_count == 2
    clock.sleep.assert_called_once()


def test_exit_before_ready(startup):
    node, probe, _ = startup
    node.poll.return_value = node.returncode = 1
    with pytest.raises(pytest.fail.Exception, match="exited with status 1"):
        suite.wait_for_anvil(node)
    probe.assert_not_called()


def test_wrong_chain_stops_setup(startup):
    node, probe, _ = startup
    probe.return_value = "84532\n"
    with pytest.raises(pytest.fail.Exception, match="31337.*84532"):
        suite.wait_for_anvil(node)
    assert probe.call_count == 1


def test_timeout_bounds_probe_and_retries(startup):
    node, probe, clock = startup
    clock.monotonic.side_effect = [0, 0, 0.25, 0.25]
    probe.side_effect = subprocess.TimeoutExpired("cast", 0.25)
    with pytest.raises(pytest.fail.Exception, match="within 0.25s"):
        suite.wait_for_anvil(node, timeout=0.25)
    assert probe.call_args.kwargs["timeout"] == 0.25
    assert probe.call_count == 1
