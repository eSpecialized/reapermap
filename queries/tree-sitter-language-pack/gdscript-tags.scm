; GDScript (Godot 4) tags query for privrepomap.
; Written for the tree-sitter-gdscript grammar shipped in tree-sitter-language-pack.
;
; Definitions: class_name, inner classes, functions (incl. static/constructors),
; signals, consts, enums + enumerators, and *member* variables (top level or
; directly in an inner class body). Function-local `var`s are deliberately not
; captured so locals do not flood the map or create false cross-file edges.
;
; References: plain calls, method calls (a.b()), every identifier in an
; attribute chain (Game.stats.kills), type annotations (incl. Array[T]),
; `extends Foo`, `is`/`as` right-hand sides, and bare identifiers passed as
; call arguments (signal callbacks such as hit.connect(_on_hit)).
; String paths (preload("res://...")) are handled in privrepomap/godot.py.

; ---- definitions -------------------------------------------------------

(class_name_statement (name) @name.definition.class) @definition.class

(class_definition (name) @name.definition.class) @definition.class

(function_definition (name) @name.definition.function) @definition.function

(constructor_definition) @definition.function

(signal_statement (name) @name.definition.signal) @definition.signal

(const_statement (name) @name.definition.constant) @definition.constant

(enum_definition (name) @name.definition.enum) @definition.enum

(enumerator (identifier) @name.definition.constant) @definition.constant

(source (variable_statement (name) @name.definition.property)) @definition.property

(class_body (variable_statement (name) @name.definition.property)) @definition.property

; ---- references --------------------------------------------------------

(call (identifier) @name.reference.call) @reference.call

(attribute_call (identifier) @name.reference.call) @reference.call

(attribute (identifier) @name.reference.member) @reference.member

(type (identifier) @name.reference.type) @reference.type

(type (subscript (subscript_arguments (identifier) @name.reference.type))) @reference.type

(extends_statement (type (identifier) @name.reference.inherits)) @reference.inherits

; extends Outer.Inner: only the last name is the base class; the qualifier is a type ref.
(extends_statement (type (attribute (identifier) @name.reference.inherits .))) @reference.inherits

(extends_statement (type (attribute (identifier) @name.reference.type))) @reference.type

(binary_operator ["is" "as"] . (identifier) @name.reference.type) @reference.type

(arguments (identifier) @name.reference.call) @reference.call

; Bare identifiers used as operands/values (`< ATTR_CAP`, `:= DEFAULT_PORT`,
; `return hp`). Function locals can match here too, but they never define a
; tag, so they only add edges when a same-named member exists elsewhere.
(binary_operator (identifier) @name.reference.member) @reference.member

(variable_statement value: (identifier) @name.reference.member) @reference.member

(const_statement value: (identifier) @name.reference.member) @reference.member

(assignment right: (identifier) @name.reference.member) @reference.member

(augmented_assignment right: (identifier) @name.reference.member) @reference.member

(return_statement (identifier) @name.reference.member) @reference.member

(subscript_arguments (identifier) @name.reference.member) @reference.member

(array (identifier) @name.reference.member) @reference.member

(pair (identifier) @name.reference.member) @reference.member
