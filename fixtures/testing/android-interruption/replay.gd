extends SceneTree

class Fixture extends Node:
	var owner_touch := -1
	var points := 0

	func _input(event: InputEvent) -> void:
		if event is InputEventScreenTouch:
			if event.pressed and not event.canceled and owner_touch == -1:
				owner_touch = event.index
			elif (not event.pressed or event.canceled) and owner_touch == event.index:
				owner_touch = -1
		elif event is InputEventScreenDrag and owner_touch == event.index:
			points += 1

	func _notification(what: int) -> void:
		if what == NOTIFICATION_APPLICATION_PAUSED:
			owner_touch = -1
			var file := FileAccess.open(save_path, FileAccess.WRITE)
			file.store_32(points)
			file.close()

	var save_path: String

func _initialize() -> void:
	call_deferred("replay")

func replay() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 2:
		quit(2)
		return
	var request: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	var fixture := Fixture.new()
	fixture.save_path = args[1] + ".save"
	root.add_child(fixture)
	var states: Array = []
	var assertions: Array = []
	var save_load: Dictionary = {}
	for event: Dictionary in request.events:
		var data: Dictionary = event.get("data", {})
		match event.type:
			"press", "release", "cancel":
				var touch := InputEventScreenTouch.new()
				touch.index = int(data.index)
				touch.pressed = event.type == "press"
				touch.canceled = event.type == "cancel"
				fixture._input(touch)
			"drag":
				var drag := InputEventScreenDrag.new()
				drag.index = int(data.index)
				fixture._input(drag)
			"pause":
				fixture.notification(NOTIFICATION_APPLICATION_PAUSED)
			"resume":
				fixture.notification(NOTIFICATION_APPLICATION_RESUMED)
			"reopen":
				var location := fixture.save_path
				var before := str(fixture.points).sha256_text()
				fixture.free()
				fixture = Fixture.new()
				fixture.save_path = location
				root.add_child(fixture)
				var file := FileAccess.open(location, FileAccess.READ)
				if file == null:
					quit(2)
					return
				fixture.points = file.get_32()
				file.close()
				save_load = {"beforeHash": before, "afterHash": str(fixture.points).sha256_text()}
			_:
				quit(2)
				return
		if data.has("assertion"):
			assertions.append({"id": data.assertion, "passed": fixture.points == int(data.points) and fixture.owner_touch == int(data.owner)})
		var tick := int(event.tick)
		if request.get("checkpoints", []).any(func(value): return int(value) == tick):
			var state := {"owner": fixture.owner_touch, "points": fixture.points}
			states.append({"tick": tick, "state": state, "stateHash": JSON.stringify(state).sha256_text()})
	var result := {"schemaVersion": 1, "states": states, "assertions": assertions}
	if not save_load.is_empty():
		result.saveLoad = save_load
	var out := FileAccess.open(args[1], FileAccess.WRITE)
	out.store_string(JSON.stringify(result))
	out.close()
	quit()

