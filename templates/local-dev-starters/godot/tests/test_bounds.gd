extends GutTest

func test_lower_bound() -> void:
	assert_eq(clampi(-3, 0, 10), 0)

func test_upper_bound() -> void:
	var expected := 11 if OS.get_environment("TOOLBOX_GUT_NEGATIVE") == "1" else 10
	assert_eq(clampi(14, 0, 10), expected)
