; privrepomap C tags. Spec: docs/languages/c/SUPPORTS.md
; Kinds are refined in extract.py (_c_refine): a function name inside a
; declaration (no body) becomes a prototype; file-scope variables only.

; ---- definitions ------------------------------------------------------------

; Functions and prototypes, through any pointer / parenthesized declarators.
(function_declarator declarator: (identifier) @name.definition.function)

(struct_specifier name: (type_identifier) @name.definition.struct body: (_))
(union_specifier name: (type_identifier) @name.definition.struct body: (_))
(enum_specifier name: (type_identifier) @name.definition.enum body: (_))
(enumerator name: (identifier) @name.definition.case)

(preproc_def name: (identifier) @name.definition.macro)
(preproc_function_def name: (identifier) @name.definition.macro)

; Variables, fields and typedef names behind any declarator chain
; (pointers, arrays, function pointers: int (*fp)(int), char *names[]).
; extract.py keeps each only under the right declaring node and drops locals.
(declaration declarator: (identifier) @name.definition.variable)
(init_declarator declarator: (identifier) @name.definition.variable)
(pointer_declarator declarator: (identifier) @name.definition.variable)
(array_declarator declarator: (identifier) @name.definition.variable)
(parenthesized_declarator (identifier) @name.definition.variable)
(field_declaration declarator: (field_identifier) @name.definition.property)
(pointer_declarator declarator: (field_identifier) @name.definition.property)
(array_declarator declarator: (field_identifier) @name.definition.property)
(parenthesized_declarator (field_identifier) @name.definition.property)
(type_definition declarator: (type_identifier) @name.definition.typealias)
(pointer_declarator declarator: (type_identifier) @name.definition.typealias)
(array_declarator declarator: (type_identifier) @name.definition.typealias)
(parenthesized_declarator (type_identifier) @name.definition.typealias)

; ---- references -------------------------------------------------------------

(call_expression function: (identifier) @name.reference.call)
(call_expression function: (field_expression field: (field_identifier) @name.reference.call))
(call_expression function: (parenthesized_expression (identifier) @name.reference.call))

(type_identifier) @name.reference.type

(field_expression field: (field_identifier) @name.reference.member)

; A function or constant passed as a value: f(cb), x = cb, {cb, ...}.
(argument_list (identifier) @name.reference.arg)
(init_declarator value: (identifier) @name.reference.arg)
(initializer_list (identifier) @name.reference.arg)
(assignment_expression right: (identifier) @name.reference.arg)

; Other reads of a name (globals, enum cases, macros).
(binary_expression [left: (identifier) right: (identifier)] @name.reference.read)
(conditional_expression (identifier) @name.reference.read)
(return_statement (identifier) @name.reference.read)
(case_statement value: (identifier) @name.reference.read)
(subscript_expression (identifier) @name.reference.read)
(unary_expression argument: (identifier) @name.reference.read)
(pointer_expression argument: (identifier) @name.reference.read)
(update_expression argument: (identifier) @name.reference.read)
(sizeof_expression (parenthesized_expression (identifier) @name.reference.read))
(enumerator value: (identifier) @name.reference.read)
(preproc_defined (identifier) @name.reference.read)
(preproc_ifdef name: (identifier) @name.reference.read)
