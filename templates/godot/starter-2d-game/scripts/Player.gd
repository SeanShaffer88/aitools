extends CharacterBody2D

@export var speed: float = 280.0
@export var max_health: int = 100
var health: int = 100

func _ready() -> void:
	health = max_health

func _physics_process(_delta: float) -> void:
	var dir := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	velocity = dir * speed
	move_and_slide()

func apply_damage(amount: int) -> int:
	health = max(0, health - max(0, amount))
	return health
