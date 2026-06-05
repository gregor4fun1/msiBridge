async def test_controller_initialises_with_seven_areas(controller):
    assert controller.initialized
    assert len(controller.areas) == 7


async def test_first_five_areas_are_mainboard(controller):
    mb = [a for a in controller.areas if a.type == "MSI_MB"]
    assert [a.display_name for a in mb] == \
        ["PCH", "Audio Line", "JRGB1", "JARGB_V2_1", "JARGB_V2_2"]


async def test_gpu_and_ram_areas_present(controller):
    types = {a.type for a in controller.areas}
    assert {"MSI_MB", "MSI_VGA", "MSI_DRAM"} <= types
