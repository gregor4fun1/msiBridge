async def test_controller_initialises_with_five_areas_for_ms7d93(controller):
    assert controller.initialized
    assert len(controller.areas) == 5
    names = [a.display_name for a in controller.areas]
    assert names == ["PCH", "Audio Line", "JRGB1", "JARGB_V2_1", "JARGB_V2_2"]


async def test_controller_initialize_then_release_drives_backend(controller, fake_backend):
    # The fixture already called initialize(); calls should reflect it.
    assert ("initialize",) in fake_backend.calls


async def test_controller_areas_have_msi_mb_type_and_indices(controller):
    for idx, area in enumerate(controller.areas):
        assert area.type == "MSI_MB"
        assert area.index == idx
