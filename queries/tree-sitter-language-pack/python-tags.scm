(module (expression_statement (assignment left: (identifier) @name.definition.constant) @definition.constant))

; Newer tree-sitter-python grammars put module-level assignments directly under module.
(module (assignment left: (identifier) @name.definition.constant) @definition.constant)

(class_definition
  name: (identifier) @name.definition.class) @definition.class

(function_definition
  name: (identifier) @name.definition.function) @definition.function

(call
  function: [
      (identifier) @name.reference.call
      (attribute
        attribute: (identifier) @name.reference.call)
  ]) @reference.call

; Inheritance: class A(Base, mod.Mixin)
(class_definition
  superclasses: (argument_list
    [(identifier) @name.reference.inherits
     (attribute attribute: (identifier) @name.reference.inherits)])) @reference.inherits

; Type annotations
(type (identifier) @name.reference.type) @reference.type

; from x import a as b (the source name is what a change to x.a affects)
(import_from_statement
  name: (aliased_import name: (dotted_name (identifier) @name.reference.import))) @reference.import

; from x import a, b
(import_from_statement
  name: (dotted_name (identifier) @name.reference.import)) @reference.import
