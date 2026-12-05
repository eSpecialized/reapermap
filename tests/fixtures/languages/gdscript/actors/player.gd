class_name Player
extends CharacterBody2D

signal died

const MAX_HP := 10
enum State { IDLE, RUNNING }

const Fx = preload("res://actors/fx.gd")

@export var speed: float = 4.0
var hp := MAX_HP

class Inventory:
	var slots := 3

func _init() -> void:
	hp = MAX_HP

func _ready() -> void:
	died.connect(_on_died)
	Events.score_changed.connect(_on_score)
	Events.announce(1)

func take_damage(amount: int) -> void:
	hp -= amount
	if hp <= 0:
		died.emit()

func _on_died() -> void:
	Fx.spark()

func _on_score(value: int) -> void:
	pass

func _on_button_pressed() -> void:
	take_damage(1)
	create_tween().tween_callback(_on_died)
