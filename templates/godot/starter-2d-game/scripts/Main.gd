extends Node2D

@export var start_score: int = 0
var score: int = 0

func _ready() -> void:
	score = start_score

func add_score(points: int) -> int:
	score += points
	return score
