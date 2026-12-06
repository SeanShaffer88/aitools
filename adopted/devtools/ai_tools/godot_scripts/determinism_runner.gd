extends SceneTree

const MARKER := "DEVTOOLS_DETERMINISM "

func _initialize() -> void:
	call_deferred("_run")

func _arguments() -> Dictionary:
	var values := {}
	var args := OS.get_cmdline_user_args()
	var index := 0
	while index < args.size():
		if index + 1 < args.size() and args[index].begins_with("--"):
			values[args[index].substr(2)] = args[index + 1]
			index += 2
		else:
			index += 1
	return values

func _run() -> void:
	var args := _arguments()
	var scene_path := str(args.get("scene", ""))
	var test_seed := int(args.get("seed", "1"))
	var frame_count := int(args.get("frames", "120"))
	if scene_path.is_empty() or frame_count < 1:
		push_error("scene and positive frames are required")
		quit(2)
		return
	seed(test_seed)
	var packed: PackedScene = load(scene_path)
	if packed == null:
		push_error("scene could not be loaded: " + scene_path)
		quit(2)
		return
	var instance := packed.instantiate()
	if instance == null:
		push_error("scene could not be instantiated: " + scene_path)
		quit(2)
		return
	root.add_child(instance)
	for _index in range(frame_count):
		await process_frame
		await physics_frame
	var nodes: Array[Dictionary] = []
	_capture(instance, nodes)
	nodes.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return a["path"] < b["path"])
	var snapshot := {
		"schemaVersion": 1,
		"scene": scene_path,
		"seed": test_seed,
		"requestedFrames": frame_count,
		"nodes": nodes
	}
	print(MARKER + JSON.stringify(snapshot))
	instance.queue_free()
	await process_frame
	quit()

func _capture(node: Node, output: Array[Dictionary]) -> void:
	var record: Dictionary = {"path": str(node.get_path()), "class": node.get_class()}
	if node is Node2D:
		record["transform2d"] = [
			snappedf(node.global_position.x, 0.000001),
			snappedf(node.global_position.y, 0.000001),
			snappedf(node.global_rotation, 0.000001),
			snappedf(node.global_scale.x, 0.000001),
			snappedf(node.global_scale.y, 0.000001)
		]
	elif node is Node3D:
		var transform := node.global_transform
		record["transform3d"] = [
			snappedf(transform.origin.x, 0.000001), snappedf(transform.origin.y, 0.000001), snappedf(transform.origin.z, 0.000001),
			snappedf(transform.basis.x.x, 0.000001), snappedf(transform.basis.x.y, 0.000001), snappedf(transform.basis.x.z, 0.000001),
			snappedf(transform.basis.y.x, 0.000001), snappedf(transform.basis.y.y, 0.000001), snappedf(transform.basis.y.z, 0.000001),
			snappedf(transform.basis.z.x, 0.000001), snappedf(transform.basis.z.y, 0.000001), snappedf(transform.basis.z.z, 0.000001)
		]
	var rngs: Dictionary = {}
	for property in node.get_property_list():
		var value = node.get(property["name"])
		if value is RandomNumberGenerator:
			rngs[property["name"]] = {"seed": value.seed, "state": value.state}
	if not rngs.is_empty():
		record["randomGenerators"] = rngs
	output.append(record)
	for child in node.get_children():
		_capture(child, output)
