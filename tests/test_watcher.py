from ha_api.watcher import printer_signature, should_notify


def test_first_observation_notifies_only_active_prints():
    printing = {"status": "PRINTING", "task_name": "26072241AC16.stl"}
    idle = {"status": "IDLE", "task_name": None}
    assert should_notify(None, printing) is True
    assert should_notify(None, idle) is False


def test_later_observations_notify_when_status_or_task_name_changes():
    previous = printer_signature({"status": "PRINTING", "task_name": "26072241AC16.stl"})
    assert should_notify(previous, {"status": "PRINTING", "task_name": "26072241AC16.stl"}) is False
    assert should_notify(previous, {"status": "PAUSED", "task_name": "26072241AC16.stl"}) is True
    assert should_notify(previous, {"status": "PRINTING", "task_name": "26072241AC16-2.stl"}) is True
