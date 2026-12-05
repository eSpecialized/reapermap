; privrepomap C++ tags. Spec: docs/languages/cpp/SUPPORTS.md
; Kinds are refined in extract.py (_c_refine): prototypes vs definitions,
; methods / constructors / destructors, out-of-line A::m containers, and
; file- or namespace-scope variables only.

; ---- definitions ------------------------------------------------------------

; Functions, methods and prototypes (free, in-class, out-of-line A::m, ~A).
(function_declarator declarator: (identifier) @name.definition.function)
(function_declarator declarator: (field_identifier) @name.definition.function)
(function_declarator declarator: (destructor_name (identifier) @name.definition.function))
(function_declarator declarator: (qualified_identifier name: (identifier) @name.definition.function))
(function_declarator declarator: (qualified_identifier name: (destructor_name (identifier) @name.definition.function)))
(function_declarator declarator: (qualified_identifier name: (qualified_identifier name: (identifier) @name.definition.function)))
(function_declarator declarator: (qualified_identifier name: (qualified_identifier name: (destructor_name (identifier) @name.definition.function))))

(class_specifier name: (type_identifier) @name.definition.class body: (_))
(struct_specifier name: (type_identifier) @name.definition.struct body: (_))
(union_specifier name: (type_identifier) @name.definition.struct body: (_))
(enum_specifier name: (type_identifier) @name.definition.enum body: (_))
(enumerator name: (identifier) @name.definition.case)
(namespace_definition name: (namespace_identifier) @name.definition.namespace)
(type_definition declarator: (type_identifier) @name.definition.typealias)
(type_definition declarator: (pointer_declarator declarator: (type_identifier) @name.definition.typealias))
(alias_declaration name: (type_identifier) @name.definition.typealias)

(preproc_def name: (identifier) @name.definition.macro)
(preproc_function_def name: (identifier) @name.definition.macro)

; Variables (locals are dropped in extract.py).
(declaration declarator: (identifier) @name.definition.variable)
(declaration declarator: (init_declarator declarator: (identifier) @name.definition.variable))
(declaration declarator: (pointer_declarator declarator: (identifier) @name.definition.variable))
(declaration declarator: (reference_declarator (identifier) @name.definition.variable))
(declaration declarator: (array_declarator declarator: (identifier) @name.definition.variable))
(declaration declarator: (init_declarator declarator: (pointer_declarator declarator: (identifier) @name.definition.variable)))
(declaration declarator: (init_declarator declarator: (reference_declarator (identifier) @name.definition.variable)))
(declaration declarator: (init_declarator declarator: (array_declarator declarator: (identifier) @name.definition.variable)))

; Data members.
(field_declaration declarator: (field_identifier) @name.definition.property)
(field_declaration declarator: (pointer_declarator declarator: (field_identifier) @name.definition.property))
(field_declaration declarator: (reference_declarator (field_identifier) @name.definition.property))
(field_declaration declarator: (array_declarator declarator: (field_identifier) @name.definition.property))

; ---- references -------------------------------------------------------------

(call_expression function: (identifier) @name.reference.call)
(call_expression function: (field_expression field: (field_identifier) @name.reference.call))
(call_expression function: (field_expression field: (template_method name: (field_identifier) @name.reference.call)))
(call_expression function: (template_function name: (identifier) @name.reference.call))
(call_expression function: (qualified_identifier name: (identifier) @name.reference.call))
(call_expression function: (qualified_identifier name: (template_function name: (identifier) @name.reference.call)))
(call_expression function: (qualified_identifier name: (qualified_identifier name: (identifier) @name.reference.call)))
(call_expression function: (qualified_identifier name: (qualified_identifier name: (template_function name: (identifier) @name.reference.call))))
(call_expression function: (parenthesized_expression (identifier) @name.reference.call))

; new T(...) constructs T: a call of its constructor.
(new_expression type: (type_identifier) @name.reference.call)
(new_expression type: (qualified_identifier name: (type_identifier) @name.reference.call))
(new_expression type: (template_type name: (type_identifier) @name.reference.call))

; Base classes.
(base_class_clause (type_identifier) @name.reference.inherits)
(base_class_clause (qualified_identifier name: (type_identifier) @name.reference.inherits))
(base_class_clause (template_type name: (type_identifier) @name.reference.inherits))
(base_class_clause (qualified_identifier name: (template_type name: (type_identifier) @name.reference.inherits)))

(type_identifier) @name.reference.type
(qualified_identifier scope: (namespace_identifier) @name.reference.type)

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
(enumerator value: (identifier) @name.reference.read)
(qualified_identifier scope: (namespace_identifier) name: (identifier) @name.reference.read)
(preproc_defined (identifier) @name.reference.read)
(preproc_ifdef name: (identifier) @name.reference.read)
