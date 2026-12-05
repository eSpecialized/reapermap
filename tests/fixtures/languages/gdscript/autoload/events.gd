extends Node

signal score_changed(value: int)

func announce(value: int) -> void:
	score_changed.emit(value)
	emit_signal("score_changed", value)
