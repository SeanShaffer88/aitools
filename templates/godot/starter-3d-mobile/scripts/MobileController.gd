extends Node3D

@export var move_speed: float = 6.0
var move_axis: Vector2 = Vector2.ZERO

func set_joystick_axis(axis: Vector2) -> void:
	move_axis = axis.limit_length(1.0)

func _process(delta: float) -> void:
	if move_axis.length_squared() > 0.001:
		translate(Vector3(move_axis.x, 0.0, move_axis.y) * move_speed * delta)
