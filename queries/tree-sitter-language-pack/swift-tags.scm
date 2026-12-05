(class_declaration
  name: (type_identifier) @name.definition.class) @definition.class

(protocol_declaration
  name: (type_identifier) @name.definition.interface) @definition.interface

(class_declaration
    (class_body
        [
            (function_declaration
                name: (simple_identifier) @name.definition.method
            )
            (subscript_declaration
                (parameter (simple_identifier) @name.definition.method)
            )
            (init_declaration "init" @name.definition.method)
            (deinit_declaration "deinit" @name.definition.method)
        ]
    )
) @definition.method

(protocol_declaration
    (protocol_body
        [
            (protocol_function_declaration
                name: (simple_identifier) @name.definition.method
            )
            (subscript_declaration
                (parameter (simple_identifier) @name.definition.method)
            )
            (init_declaration "init" @name.definition.method)
        ]
    )
) @definition.method

(class_declaration
    (class_body
        [
            (property_declaration
                (pattern (simple_identifier) @name.definition.property)
            )
        ]
    )
) @definition.property

(property_declaration
    (pattern (simple_identifier) @name.definition.property)
) @definition.property

(function_declaration
    name: (simple_identifier) @name.definition.function) @definition.function

;; Extensions: `extension Foo: Bar { ... }` (the name is a user_type).
(class_declaration
    (user_type (type_identifier) @name.definition.extension)) @definition.extension

;; Enum cases and type aliases.
(enum_entry (simple_identifier) @name.definition.case) @definition.case

(typealias_declaration
    (type_identifier) @name.definition.typealias) @definition.typealias

;; Top-level init/deinit in extensions and structs.
(init_declaration "init" @name.definition.method) @definition.method

;; References (added to populate the defs->refs graph for ranking).

;; Inheritance / protocol conformance: `class A: B, P`, `extension A: P`.
(inheritance_specifier
    (user_type (type_identifier) @name.reference.inherits)) @reference.inherits

;; Imports.
(import_declaration (identifier (simple_identifier) @name.reference.import)) @reference.import


;; Type usage: annotations, parameters, return types, inheritance,
;; protocol conformance, and extension targets all surface as `user_type`.
(user_type
    (type_identifier) @name.reference.type) @reference.type

;; Direct function / initializer calls, e.g. `computeScore(x)`, `Array2D()`.
(call_expression
    (simple_identifier) @name.reference.call) @reference.call

;; Member access and method calls, e.g. `engine.process()`, `grid.clear()`.
(navigation_suffix
    (simple_identifier) @name.reference.call) @reference.call
