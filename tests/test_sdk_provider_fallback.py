"""SDK provider handoff after a game update; fixture DLLs are never loaded."""

import json
import shutil

import pytest

from cc2_mce import runtime_providers
from cc2_mce.discovery import discover
from cc2_mce.errors import InputError
from cc2_mce.filesystem import digest
from cc2_mce.workflow import analyze, apply_plan, restore_previous
from tests.test_paths_discovery import make_mod
from tests.test_signed_runtime_provider import prepare
from tests.test_signed_runtime_provider import signed_sdk as signed_sdk


@pytest.fixture
def updated_game(signed_sdk):
    game, profile, user, source, sdk, installed, update = signed_sdk
    old_runtime, descriptor = update(1, version="0.16.0-dev")
    old_descriptor = descriptor.read_bytes()
    apply_plan(prepare(signed_sdk), user, game_running=lambda: False)

    # A later mod-only apply no longer records the original DLL installation.
    make_mod(source, "old-selection", {"old.txt": b"old mod selection"})
    plan = analyze(
        game,
        discover([source]),
        ["workshop-sdk", "old-selection"],
        profile=profile,
        user_dir=user,
    )
    package = apply_plan(plan, user, game_running=lambda: False)
    active = json.loads((user / "cc2-mce/activation.json").read_bytes())
    assert active["runtime_change"] is None
    assert installed.read_bytes() == old_runtime

    game.executable.write_bytes(b"fixture game build after Steam update")
    profile.clear()
    profile.update(
        game_sha256=digest(game.executable.read_bytes()),
        baselines={},
        native_plugins={},
        runtime_sha256=None,
        runtime_api=0,
        previous_runtime_sha256=[],
    )
    return signed_sdk, package, old_runtime, old_descriptor


def add_replacement(updated_game):
    signed_sdk, _, old_runtime, old_descriptor = updated_game
    _, _, _, source, sdk, _, update = signed_sdk
    new_runtime, descriptor = update(2, version="0.11.2-dev")
    replacement = source / "current-sdk"
    shutil.copytree(sdk, replacement)
    descriptor.write_bytes(old_descriptor)
    (sdk / "content/dinput8.dll").write_bytes(old_runtime)
    return replacement, new_runtime


def updated_plan(updated_game):
    game, profile, user, source, *_ = updated_game[0]
    return analyze(
        game,
        discover([source]),
        ["workshop-sdk", "island-airfields"],
        profile=profile,
        user_dir=user,
    )


def test_stale_selected_sdk_allows_signed_handoff_after_game_update(updated_game):
    fixture, package, old_runtime, old_descriptor = updated_game
    game, _, user, _, sdk, installed, _ = fixture
    replacement, new_runtime = add_replacement(updated_game)
    old_manifest = (package / "mce-manifest.json").read_bytes()

    plan = updated_plan(updated_game)

    assert not plan.blockers
    assert plan.report["runtime_sha256"] == digest(new_runtime)
    assert plan.report["runtime_provider"]["payload"]["previous_runtime_sha256"] == []
    assert plan.report["runtime_provider_source"]["id"] == replacement.name
    assert plan.runtime_source == replacement / "content/dinput8.dll"
    assert plan.report["runtime_stale_sources"] == {"workshop-sdk": digest(old_descriptor)}
    assert plan.report["runtime_inputs"] == {"workshop-sdk": digest(old_runtime)}
    assert apply_plan(plan, user, game_running=lambda: False) == package
    assert installed.read_bytes() == new_runtime
    assert (package / "content/island.txt").read_bytes() == b"owned gameplay fixture\n"
    assert not (package / "content/old.txt").exists()
    assert not (package / "content/dinput8.dll").exists()
    assert not (package / "content" / runtime_providers.DESCRIPTOR).exists()
    assert (sdk / "content/dinput8.dll").read_bytes() == old_runtime
    assert (sdk / "content" / runtime_providers.DESCRIPTOR).read_bytes() == old_descriptor

    activation = user / "cc2-mce/activation.json"
    applied_state = activation.read_bytes()
    state = json.loads(applied_state)
    previous = user / "cc2-mce" / state["package_backup"]
    assert (previous / "mce-manifest.json").read_bytes() == old_manifest
    assert (previous / "content/old.txt").read_bytes() == b"old mod selection"
    assert json.loads((package / "mce-manifest.json").read_bytes())["game_sha256"] == digest(
        game.executable.read_bytes()
    )
    assert not updated_plan(updated_game).blockers

    with pytest.raises(InputError):
        restore_previous(user, game_running=lambda: False)

    assert installed.read_bytes() == new_runtime
    assert (package / "content/island.txt").is_file()
    assert activation.read_bytes() == applied_state
    assert not (user / "cc2-mce/pending.json").exists()


@pytest.mark.parametrize("with_replacement", [False, True])
def test_sdk_handoff_requires_compatible_provider_and_known_installed_bytes(
    updated_game, with_replacement
):
    fixture, package, _, _ = updated_game
    _, _, user, _, _, installed, _ = fixture
    if with_replacement:
        add_replacement(updated_game)
        installed.write_bytes(b"an unrelated loader fixture; never load")
    before = installed.read_bytes()
    active_manifest = (package / "mce-manifest.json").read_bytes()

    plan = updated_plan(updated_game)

    assert plan.blockers
    with pytest.raises(InputError):
        apply_plan(plan, user, game_running=lambda: False)
    assert installed.read_bytes() == before
    assert (package / "mce-manifest.json").read_bytes() == active_manifest
    assert not (user / "cc2-mce/pending.json").exists()


def test_data_only_applies_keep_the_signed_sdk_handoff_available(updated_game):
    fixture, _, old_runtime, _ = updated_game
    game, profile, user, source, _, installed, _ = fixture
    for selected in ([], ["old-selection"]):
        plan = analyze(game, discover([source]), selected, profile=profile, user_dir=user)
        assert not plan.blockers
        apply_plan(plan, user, game_running=lambda: False)
        assert installed.read_bytes() == old_runtime

    _, current_runtime = add_replacement(updated_game)
    plan = analyze(game, discover([source]), ["island-airfields"], profile=profile, user_dir=user)
    assert not plan.blockers
    assert [mod.id for mod in plan.selected] == ["island-airfields"]
    apply_plan(plan, user, game_running=lambda: False)
    assert installed.read_bytes() == current_runtime
