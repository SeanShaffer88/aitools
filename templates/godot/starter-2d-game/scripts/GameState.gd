extends Node

const SAVE_PATH := "user://save_slot_1.json"
var state: Dictionary = {"schema": 1, "level": 1, "score": 0}

func save_game() -> Error:
	var fh := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
	if fh == null:
		return FileAccess.get_open_error()
	fh.store_string(JSON.stringify(state))
	return OK

func load_game() -> Error:
	if not FileAccess.file_exists(SAVE_PATH):
		return ERR_FILE_NOT_FOUND
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(SAVE_PATH))
	if typeof(parsed) == TYPE_DICTIONARY:
		state = parsed
		return OK
	return ERR_PARSE_ERROR
