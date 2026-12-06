extends SceneTree

const MARKER := "DEVTOOLS_NODE_LEAK "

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
	var after_scene_path := str(args.get("after-scene", ""))
	var settle_frames := int(args.get("settle-frames", "2"))
	if scene_path.is_empty() or settle_frames < 1:
		push_error("scene and positive settle-frames are required")
		quit(2)
		return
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
	for _index in range(settle_frames):
		await process_frame
	var refs: Array[Dictionary] = []
	_collect(instance, refs)
	var before_count := refs.size()
	instance.queue_free()
	for _index in range(2):
		await process_frame
	var survivors: Array[Dictionary] = []
	for record in refs:
		var target: Object = record["weak"].get_ref()
		if target != null:
			survivors.append({"path": record["path"], "class": record["class"]})
	var after_count := 0
	if not after_scene_path.is_empty():
		var after_packed: PackedScene = load(after_scene_path)
		if after_packed == null:
			push_error("after-scene could not be loaded: " + after_scene_path)
			quit(2)
			return
		var after_instance := after_packed.instantiate()
		root.add_child(after_instance)
		for _index in range(settle_frames):
			await process_frame
		var after_nodes: Array[Dictionary] = []
		_collect(after_instance, after_nodes)
		after_count = after_nodes.size()
	print(MARKER + JSON.stringify({
		"schemaVersion": 1,
		"scene": scene_path,
		"afterScene": after_scene_path,
		"settleFrames": settle_frames,
		"nodesBeforeTeardown": before_count,
		"nodesAfterTransition": after_count,
		"survivors": survivors,
		"survivorCount": survivors.size()
	}))
	quit()

func _collect(node: Node, output: Array[Dictionary]) -> void:
	output.append({"weak": weakref(node), "path": str(node.get_path()), "class": node.get_class()})
	for child in node.get_children():
		_collect(child, output)
