//! Catalog publication.
//!
//! The pinned Go agent assembles its catalog from schema files and from
//! definitions and registration tables declared in Go code.
//! `catalog/source.json` holds those declarations, generated from the pinned
//! tree by `python3 -m parity catalog-source` (never edited by hand). This
//! module derives everything else the way Go does: canonical resource
//! bindings, capability descriptors, edges, default labels, and the catalog
//! revision, which is a SHA-256 over Go's exact `json.Marshal` bytes.

use crate::gojson::{encode, encode_float, encode_string};
use serde_json::{json, Map, Value as J};
use std::collections::BTreeMap;
use std::sync::OnceLock;

// M7 registry is not connected to public provider activation yet.
#[allow(dead_code)]
pub mod registry;
// Assembled native compiler, also exercised through the private registry fixture.
#[allow(dead_code)]
pub(crate) mod schema;

const SOURCE: &str = include_str!("../catalog/source.json");
const RESOURCE_TYPE_KEYWORD: &str = "x-opute-resource-type";

/// A tool definition as Go's `ToolDefinition` holds it.
#[derive(Clone, Debug)]
pub struct Definition {
    pub name: String,
    pub title: String,
    pub description: String,
    pub input_schema: J,
    pub output_schema: Option<J>,
    pub meta: Option<Map<String, J>>,
}

impl Definition {
    fn from_json(v: &J) -> Definition {
        let text = |k: &str| v.get(k).and_then(J::as_str).unwrap_or("").to_string();
        Definition {
            name: text("name"),
            title: text("title"),
            description: text("description"),
            input_schema: v.get("inputSchema").cloned().unwrap_or(J::Null),
            output_schema: v.get("outputSchema").filter(|s| !s.is_null()).cloned(),
            meta: v.get("_meta").and_then(J::as_object).cloned(),
        }
    }
}

struct Source {
    provider_id: String,
    /// Go's own definitions, under Go's names: the host catalog's, then
    /// those standalone adds. The D19 alias descriptors come from these;
    /// the revision test proves each pinned Go revision from them.
    #[cfg_attr(not(test), allow(dead_code))]
    go_host: Vec<Definition>,
    go_definitions: Vec<Definition>,
    host: Vec<Definition>,
    standalone: Vec<Definition>,
    standalone_from_all: Vec<Definition>,
    internal: Vec<Definition>,
    residual_effects: Map<String, J>,
    registrations: Map<String, J>,
    task_aware: Vec<String>,
}

fn source() -> &'static Source {
    static SRC: OnceLock<Source> = OnceLock::new();
    SRC.get_or_init(|| {
        let doc: J = serde_json::from_str(SOURCE).expect("catalog/source.json is valid JSON");
        let go_defs = |k: &str| -> Vec<Definition> {
            doc[k]
                .as_array()
                .map(|a| a.iter().map(Definition::from_json).collect())
                .unwrap_or_default()
        };
        let defs =
            |k: &str| -> Vec<Definition> { go_defs(k).iter().map(rename_definition).collect() };
        // Tables keyed by tool name are keyed by the published name.
        let obj = |k: &str| -> Map<String, J> {
            doc[k]
                .as_object()
                .map(|m| {
                    m.iter()
                        .map(|(name, v)| {
                            (neutral_name(name).unwrap_or(name).to_string(), v.clone())
                        })
                        .collect()
                })
                .unwrap_or_default()
        };
        let go_host = go_defs("hostDefinitions");
        let mut go_definitions = go_host.clone();
        go_definitions.extend(go_defs("standaloneDefinitions"));
        go_definitions.extend(go_defs("standaloneFromAll"));
        Source {
            provider_id: doc["providerId"].as_str().unwrap_or("incus").to_string(),
            go_host,
            go_definitions,
            host: defs("hostDefinitions"),
            standalone: defs("standaloneDefinitions"),
            standalone_from_all: defs("standaloneFromAll"),
            internal: defs("internalDefinitions"),
            residual_effects: obj("residualEffects"),
            registrations: obj("registrations"),
            task_aware: doc["taskAwareTools"]
                .as_array()
                .map(|a| {
                    a.iter()
                        .filter_map(J::as_str)
                        .map(|n| neutral_name(n).unwrap_or(n).to_string())
                        .collect()
                })
                .unwrap_or_default(),
        }
    })
}

/// A tool-keyed table's entry for a published name or a D19 alias.
fn keyed<'a>(table: &'a Map<String, J>, name: &str) -> Option<&'a J> {
    table.get(neutral_name(name).unwrap_or(name))
}

fn registration(name: &str) -> Option<&'static Map<String, J>> {
    keyed(&source().registrations, name).and_then(J::as_object)
}

/// `IsStandaloneMutation`: tools the standalone mutation gate closes.
pub fn is_standalone_mutation(name: &str) -> bool {
    registration(name)
        .and_then(|r| r.get("standaloneMutation"))
        .and_then(J::as_bool)
        .unwrap_or(false)
}

/// `tools.IsTaskAware(name) || tasks.TaskAwareTools[name]`: the call
/// crosses the MCP Tasks boundary.
pub fn is_task_aware(name: &str) -> bool {
    registration(name)
        .and_then(|r| r.get("taskAware"))
        .and_then(J::as_bool)
        .unwrap_or(false)
        || source()
            .task_aware
            .iter()
            .any(|n| n == neutral_name(name).unwrap_or(name))
}

/// `RegisteredAdmissionClass`: the class a capability declared at its
/// registration site, if it has one.
pub fn admission_class(name: &str) -> Option<String> {
    registration(name)?
        .get("admissionClass")
        .and_then(J::as_str)
        .map(str::to_string)
}

/// `StandaloneToolMetadata`.
pub fn standalone_metadata(name: &str) -> Option<&'static J> {
    registration(name)?.get("standaloneMetadata")
}

// --- D19: provider-neutral names (neutral-host-tool-names) --------------------------

const NEUTRAL_NAMES: &str = include_str!("../catalog/neutral-names.json");

/// The one D19 map: Go name to published name, and the input fields a
/// published tool renames.
struct NameMap {
    tools: Vec<(String, String)>,
    fields: BTreeMap<String, Vec<(String, String)>>,
    values: ValueMap,
}

/// D23: the selector values a published tool renames, in inputs and results.
#[derive(Default)]
struct ValueMap {
    /// Tool to the input fields whose values are mapped.
    tools: BTreeMap<String, Vec<String>>,
    /// Result keys whose mapped values are published, at any depth.
    result_fields: Vec<String>,
    /// Go value to published value.
    map: Vec<(String, String)>,
}

fn name_map() -> &'static NameMap {
    static MAP: OnceLock<NameMap> = OnceLock::new();
    MAP.get_or_init(|| {
        let doc: J =
            serde_json::from_str(NEUTRAL_NAMES).expect("catalog/neutral-names.json is valid JSON");
        let pairs = |v: &J| -> Vec<(String, String)> {
            v.as_object()
                .map(|m| {
                    m.iter()
                        .map(|(k, v)| (k.clone(), v.as_str().unwrap_or_default().to_string()))
                        .collect()
                })
                .unwrap_or_default()
        };
        let names = |v: &J| -> Vec<String> {
            v.as_array()
                .map(|items| {
                    items
                        .iter()
                        .filter_map(J::as_str)
                        .map(str::to_string)
                        .collect()
                })
                .unwrap_or_default()
        };
        let values = &doc["values"];
        NameMap {
            tools: pairs(&doc["tools"]),
            fields: doc["fields"]
                .as_object()
                .map(|m| m.iter().map(|(k, v)| (k.clone(), pairs(v))).collect())
                .unwrap_or_default(),
            values: ValueMap {
                tools: values["tools"]
                    .as_object()
                    .map(|m| m.iter().map(|(k, v)| (k.clone(), names(v))).collect())
                    .unwrap_or_default(),
                result_fields: names(&values["resultFields"]),
                map: pairs(&values["map"]),
            },
        }
    })
}

/// The published name of a Go tool name the map renames.
pub fn neutral_name(go: &str) -> Option<&'static str> {
    name_map()
        .tools
        .iter()
        .find(|(from, _)| from == go)
        .map(|(_, to)| to.as_str())
}

/// Every Go name kept as a hidden alias.
pub fn alias_names() -> Vec<String> {
    name_map().tools.iter().map(|(go, _)| go.clone()).collect()
}

/// An alias call's arguments as the published tool takes them: each
/// renamed field moves to its new name, replacing any value already there
/// (Go's handler reads only the old field).
pub fn alias_arguments(alias: &str, args: &Map<String, J>) -> Map<String, J> {
    let mut out = args.clone();
    for (from, to) in name_map().fields.get(alias).into_iter().flatten() {
        out.remove(to);
        if let Some(v) = out.remove(from) {
            out.insert(to.clone(), v);
        }
    }
    out
}

/// A call to a tool that keeps its Go name but renames a field (D21):
/// Go's field is still accepted and moves to the published name, unless the
/// caller already sent the published one.
pub fn renamed_field_arguments(name: &str, args: &Map<String, J>) -> Option<Map<String, J>> {
    let fields = name_map().fields.get(name)?;
    let mut out = args.clone();
    for (from, to) in fields {
        if let Some(v) = out.remove(from) {
            out.entry(to.clone()).or_insert(v);
        }
    }
    Some(out)
}

/// D23: `args` with each mapped field's Go value replaced, by `to_published`
/// (Go to published) or back. `None` when `name` maps no value.
fn mapped_values(name: &str, args: &Map<String, J>, to_published: bool) -> Option<Map<String, J>> {
    let map = &name_map().values;
    let fields = map.tools.get(name)?;
    let mut out = args.clone();
    for field in fields {
        let Some(J::String(value)) = out.get(field) else {
            continue;
        };
        let replacement = map.map.iter().find_map(|(go, published)| {
            let (from, to) = if to_published {
                (go, published)
            } else {
                (published, go)
            };
            (value == from).then(|| to.clone())
        });
        if let Some(replacement) = replacement {
            out.insert(field.clone(), J::String(replacement));
        }
    }
    Some(out)
}

/// D23: arguments as the published schema validates them: a mapped Go value
/// is checked as its published value.
pub fn published_value_arguments(name: &str, args: &Map<String, J>) -> Option<Map<String, J>> {
    mapped_values(name, args, true)
}

/// D23: arguments as the Consumer reads them: a published value reaches the
/// domain as Go's value, so it behaves exactly as Go.
pub fn go_value_arguments(name: &str, args: &Map<String, J>) -> Option<Map<String, J>> {
    mapped_values(name, args, false)
}

/// D23: a mapped tool's structured result with each result key's mapped Go
/// value published, at any depth. Unmapped values stay as Go returns them.
pub fn publish_result_values(name: &str, value: &mut J) {
    let map = &name_map().values;
    if !map.tools.contains_key(name) {
        return;
    }
    fn walk(value: &mut J, map: &ValueMap) {
        match value {
            J::Object(object) => {
                for (key, item) in object.iter_mut() {
                    if let J::String(text) = item {
                        if map.result_fields.iter().any(|f| f == key) {
                            if let Some((_, published)) = map.map.iter().find(|(go, _)| go == text)
                            {
                                *text = published.clone();
                            }
                        }
                    } else {
                        walk(item, map);
                    }
                }
            }
            J::Array(items) => items.iter_mut().for_each(|item| walk(item, map)),
            _ => {}
        }
    }
    walk(value, map);
}

/// Replaces every mapped Go tool name that stands as a whole word.
fn rename_text(text: &str) -> String {
    let word = |c: char| c.is_ascii_alphanumeric() || c == '_';
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    'scan: while !rest.is_empty() {
        let at_boundary = out.chars().last().is_none_or(|c| !word(c));
        if at_boundary {
            for (from, to) in &name_map().tools {
                if let Some(after) = rest.strip_prefix(from.as_str()) {
                    if after.chars().next().is_none_or(|c| !word(c)) {
                        out.push_str(to);
                        rest = after;
                        continue 'scan;
                    }
                }
            }
        }
        let c = rest.chars().next().expect("non-empty");
        out.push(c);
        rest = &rest[c.len_utf8()..];
    }
    out
}

/// Every `description` string in a schema, renamed.
fn rename_descriptions(value: &J) -> J {
    match value {
        J::Object(m) => J::Object(
            m.iter()
                .map(|(k, v)| match (k.as_str(), v) {
                    ("description", J::String(s)) => (k.clone(), J::String(rename_text(s))),
                    _ => (k.clone(), rename_descriptions(v)),
                })
                .collect(),
        ),
        J::Array(items) => J::Array(items.iter().map(rename_descriptions).collect()),
        other => other.clone(),
    }
}

/// A Go definition as Rust publishes it: the neutral name, renamed input
/// fields, and descriptions that name the neutral tools. Nothing else
/// changes.
fn rename_definition(def: &Definition) -> Definition {
    let mut out = def.clone();
    out.description = rename_text(&def.description);
    out.input_schema = rename_descriptions(&def.input_schema);
    out.output_schema = def.output_schema.as_ref().map(rename_descriptions);
    for (from, to) in name_map().fields.get(&def.name).into_iter().flatten() {
        if let Some(props) = out
            .input_schema
            .get_mut("properties")
            .and_then(J::as_object_mut)
        {
            if let Some(v) = props.remove(from) {
                props.insert(to.clone(), v);
            }
        }
        if let Some(required) = out
            .input_schema
            .get_mut("required")
            .and_then(J::as_array_mut)
        {
            for item in required.iter_mut() {
                if item.as_str() == Some(from) {
                    *item = J::from(to.clone());
                }
            }
        }
    }
    for field in name_map().values.tools.get(&def.name).into_iter().flatten() {
        if let Some(J::Array(values)) = out
            .input_schema
            .pointer_mut(&format!("/properties/{field}/enum"))
        {
            for value in values.iter_mut() {
                if let Some((_, published)) = name_map()
                    .values
                    .map
                    .iter()
                    .find(|(go, _)| value.as_str() == Some(go))
                {
                    *value = J::from(published.clone());
                }
            }
        }
    }
    mark_write_only(&def.name, &mut out.input_schema);
    if let Some(name) = neutral_name(&def.name) {
        out.name = name.to_string();
    }
    out
}

// --- D24: write-only credential fields (write-only-relay-token) ---------------------

const WRITE_ONLY: &str = include_str!("../catalog/write-only.json");

/// D24: the input property paths, by Go tool name, that Rust publishes
/// `writeOnly` where Go's catalog leaves them unmarked.
fn write_only_fields() -> &'static BTreeMap<String, Vec<Vec<String>>> {
    static FIELDS: OnceLock<BTreeMap<String, Vec<Vec<String>>>> = OnceLock::new();
    FIELDS.get_or_init(|| {
        let doc: J =
            serde_json::from_str(WRITE_ONLY).expect("catalog/write-only.json is valid JSON");
        serde_json::from_value(doc["fields"].clone())
            .expect("catalog/write-only.json fields are tool -> [[property, ...]]")
    })
}

/// D24: mark each listed property of `name`'s input schema `writeOnly`, so
/// the schema-driven storage projection redacts it as any marked field.
fn mark_write_only(name: &str, schema: &mut J) {
    for path in write_only_fields().get(name).into_iter().flatten() {
        let mut node = Some(&mut *schema);
        for key in path {
            node = node
                .and_then(|n| n.get_mut("properties"))
                .and_then(|p| p.get_mut(key));
        }
        if let Some(J::Object(property)) = node {
            property.insert("writeOnly".into(), J::Bool(true));
        }
    }
}

/// Go's descriptors for the aliased tools, under Go's names, as Go's own
/// catalog builds them (first definition per name wins).
fn alias_descriptors() -> &'static Vec<Descriptor> {
    static ALIASES: OnceLock<Vec<Descriptor>> = OnceLock::new();
    ALIASES.get_or_init(|| {
        let src = source();
        build(&src.provider_id, &canonicalize(&src.go_definitions))
            .tools
            .into_iter()
            .filter(|d| neutral_name(&d.name).is_some())
            .collect()
    })
}

// --- canonical bindings (CanonicalizeToolDefinitions) ------------------------------

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Binding {
    pub argument: String,
    pub resource_type: String,
    pub source_path: String,
    pub selector_id: String,
    pub required: bool,
}

fn explicit_bindings(meta: Option<&Map<String, J>>, key: &str) -> Vec<Binding> {
    let Some(items) = meta.and_then(|m| m.get(key)).and_then(J::as_array) else {
        return Vec::new();
    };
    items
        .iter()
        .filter_map(J::as_object)
        .filter_map(|o| {
            let resource_type = o.get("resourceType").and_then(J::as_str)?;
            if resource_type.trim().is_empty() {
                return None;
            }
            let text = |k: &str| o.get(k).and_then(J::as_str).unwrap_or("").to_string();
            Some(Binding {
                argument: text("argument"),
                resource_type: resource_type.to_string(),
                source_path: text("sourcePath"),
                selector_id: text("selectorId"),
                required: o.get("required").and_then(J::as_bool).unwrap_or(false),
            })
        })
        .collect()
}

fn annotated_bindings(schema: &J, requires: bool) -> Vec<Binding> {
    fn walk(node: &Map<String, J>, path: &str, requires: bool, out: &mut Vec<Binding>) {
        if let Some(resource_type) = node
            .get(RESOURCE_TYPE_KEYWORD)
            .and_then(J::as_str)
            .map(str::trim)
            .filter(|t| !t.is_empty())
        {
            let mut b = Binding {
                resource_type: resource_type.to_string(),
                ..Binding::default()
            };
            if requires {
                b.argument = path.to_string();
                b.required = node
                    .get("x-opute-required")
                    .and_then(J::as_bool)
                    .unwrap_or(path == "uri");
            } else {
                b.source_path = path.to_string();
            }
            out.push(b);
        }
        // Go ranges over the map in random order; materialized bindings are
        // already explicit in the generated source, so only a new annotation
        // depends on this order, and sorted is deterministic.
        if let Some(properties) = node.get("properties").and_then(J::as_object) {
            for (name, property) in properties {
                if let Some(property) = property.as_object() {
                    let child = if path.is_empty() {
                        name.clone()
                    } else {
                        format!("{path}.{name}")
                    };
                    walk(property, &child, requires, out);
                }
            }
        }
        if let Some(items) = node.get("items").and_then(J::as_object) {
            walk(items, &format!("{path}[]"), requires, out);
        }
    }
    let mut out = Vec::new();
    if let Some(root) = schema.as_object().filter(|m| !m.is_empty()) {
        walk(root, "", requires, &mut out);
    }
    out
}

fn resource_bindings(def: &Definition, requires: bool) -> Vec<Binding> {
    let key = if requires { "requires" } else { "produces" };
    let mut bindings = explicit_bindings(def.meta.as_ref(), key);
    let schema = if requires {
        &def.input_schema
    } else {
        def.output_schema.as_ref().unwrap_or(&J::Null)
    };
    for candidate in annotated_bindings(schema, requires) {
        if !bindings.iter().any(|b| {
            b.argument == candidate.argument
                && b.source_path == candidate.source_path
                && b.resource_type == candidate.resource_type
        }) {
            bindings.push(candidate);
        }
    }
    bindings
}

fn canonicalize(defs: &[Definition]) -> Vec<Definition> {
    defs.iter()
        .map(|original| {
            let mut def = original.clone();
            if def.output_schema.is_none() {
                def.output_schema = Some(json!({"type": "object"}));
            }
            let mut meta: Map<String, J> = def
                .meta
                .iter()
                .flatten()
                .filter(|(k, _)| k.as_str() != "argumentProducers")
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect();
            for requires in [true, false] {
                let bindings = resource_bindings(&def, requires);
                if bindings.is_empty() {
                    continue;
                }
                let items: Vec<J> = bindings
                    .iter()
                    .map(|b| {
                        let mut item = Map::new();
                        item.insert("resourceType".into(), J::from(b.resource_type.clone()));
                        if !b.argument.is_empty() {
                            item.insert("argument".into(), J::from(b.argument.clone()));
                        }
                        if !b.source_path.is_empty() {
                            item.insert("sourcePath".into(), J::from(b.source_path.clone()));
                        }
                        if !b.selector_id.is_empty() {
                            item.insert("selectorId".into(), J::from(b.selector_id.clone()));
                        }
                        if b.required {
                            item.insert("required".into(), J::Bool(true));
                        }
                        J::Object(item)
                    })
                    .collect();
                meta.insert(
                    if requires { "requires" } else { "produces" }.into(),
                    J::Array(items),
                );
            }
            def.meta = if meta.is_empty() { None } else { Some(meta) };
            def
        })
        .collect()
}

// --- descriptors (capabilityDescriptor) -----------------------------------------------

#[derive(Clone, Debug, Default, PartialEq)]
pub struct ResourceCost {
    pub cpu_cores: f64,
    pub memory_bytes: i64,
    pub disk_bytes: i64,
    pub tasks: i64,
    pub class: String,
    pub argument_bindings: Option<[String; 4]>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Selector {
    id: String,
    source_path: String,
    cardinality: String,
    label_path: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ResultType {
    id: String,
    version: i64,
    selectors: Vec<Selector>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Edge {
    pub source_tool: String,
    pub source_path: String,
    pub target_tool: String,
    pub target_argument: String,
    pub resource_type: String,
    pub selector_id: String,
    pub required: bool,
}

/// Go's `CapabilityDescriptor`, with the fields the built-in catalog uses.
#[derive(Clone, Debug)]
pub struct Descriptor {
    pub operation_id: String,
    pub capability_id: String,
    pub version: i64,
    pub task_support: String,
    pub validation_schema: String,
    pub observation_schema: String,
    pub generation_id: String,
    pub name: String,
    pub title: String,
    pub description: String,
    pub input_schema: J,
    pub output_schema: Option<J>,
    pub output_type: String,
    result_types: Vec<ResultType>,
    pub effect: String,
    pub privilege: String,
    pub requires_approval: bool,
    pub provider: String,
    pub implementation: String,
    resource_kinds: Vec<String>,
    required_fields: Vec<String>,
    produced_observables: Vec<String>,
    argument_producers: BTreeMap<String, Vec<String>>,
    default_labels: Option<BTreeMap<String, String>>,
    pub gate_message: String,
    pub consequence: String,
    pub resource_cost: Option<ResourceCost>,
    pub idempotent: bool,
    pub supports_readiness: bool,
    pub requires: Vec<Binding>,
    pub produces: Vec<Binding>,
    input_edges: Vec<Edge>,
    output_edges: Vec<Edge>,
    /// A provider operation's `aliasOf`: set on a hidden, deprecated alias.
    pub alias_of: String,
}

fn meta_string(meta: Option<&Map<String, J>>, key: &str, fallback: &str) -> String {
    meta.and_then(|m| m.get(key))
        .and_then(J::as_str)
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(fallback)
        .to_string()
}

fn meta_bool(meta: Option<&Map<String, J>>, key: &str) -> bool {
    meta.and_then(|m| m.get(key))
        .and_then(J::as_bool)
        .unwrap_or(false)
}

fn string_slice(v: Option<&J>) -> Vec<String> {
    v.and_then(J::as_array)
        .map(|a| {
            a.iter()
                .filter_map(J::as_str)
                .filter(|s| !s.trim().is_empty())
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default()
}

/// The key `encoding/json` would match for a struct field: exact first, then
/// case-insensitively (last match wins, as Go keeps decoding).
fn go_field<'a>(object: &'a Map<String, J>, name: &str) -> Option<&'a J> {
    object.get(name).or_else(|| {
        object
            .iter()
            .rev()
            .find(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v)
    })
}

/// `json.Unmarshal` of a number into int64: integer literals only.
fn go_int(v: &J) -> Result<i64, ()> {
    match v {
        J::Null => Ok(0),
        J::Number(n) => n.as_i64().ok_or(()),
        _ => Err(()),
    }
}

fn go_float(v: &J) -> Result<f64, ()> {
    match v {
        J::Null => Ok(0.0),
        J::Number(n) => n.as_f64().ok_or(()),
        _ => Err(()),
    }
}

fn go_str(v: &J) -> Result<String, ()> {
    match v {
        J::Null => Ok(String::new()),
        J::String(s) => Ok(s.clone()),
        _ => Err(()),
    }
}

/// `json.Unmarshal` into `ResourceCost`; any type error makes the whole
/// declaration unusable, as in Go.
fn parse_cost(v: &J) -> Option<ResourceCost> {
    let o = v.as_object()?;
    let mut cost = ResourceCost::default();
    if let Some(x) = go_field(o, "cpuCores") {
        cost.cpu_cores = go_float(x).ok()?;
    }
    if let Some(x) = go_field(o, "memoryBytes") {
        cost.memory_bytes = go_int(x).ok()?;
    }
    if let Some(x) = go_field(o, "diskBytes") {
        cost.disk_bytes = go_int(x).ok()?;
    }
    if let Some(x) = go_field(o, "tasks") {
        cost.tasks = go_int(x).ok()?;
    }
    if let Some(x) = go_field(o, "class") {
        cost.class = go_str(x).ok()?;
    }
    if let Some(x) = go_field(o, "argumentBindings") {
        if !x.is_null() {
            let b = x.as_object()?;
            let mut out: [String; 4] = Default::default();
            for (i, k) in ["cpuCores", "memoryBytes", "diskBytes", "tasks"]
                .iter()
                .enumerate()
            {
                if let Some(v) = go_field(b, k) {
                    out[i] = go_str(v).ok()?;
                }
            }
            cost.argument_bindings = Some(out);
        }
    }
    Some(cost)
}

fn resource_cost(def: &Definition) -> Option<ResourceCost> {
    if let Some(raw) = def.meta.as_ref().and_then(|m| m.get("resourceCost")) {
        if !raw.is_null() {
            return parse_cost(raw);
        }
    }
    registration(&def.name)
        .and_then(|r| r.get("resourceCost"))
        .and_then(parse_cost)
}

fn result_types(meta: Option<&Map<String, J>>) -> Vec<ResultType> {
    let Some(items) = meta.and_then(|m| m.get("resultTypes")) else {
        return Vec::new();
    };
    let parse = || -> Option<Vec<ResultType>> {
        let mut out = Vec::new();
        for item in items.as_array()? {
            let o = item.as_object()?;
            let mut rt = ResultType {
                id: go_field(o, "id")
                    .map(go_str)
                    .transpose()
                    .ok()?
                    .unwrap_or_default(),
                version: go_field(o, "version")
                    .map(go_int)
                    .transpose()
                    .ok()?
                    .unwrap_or(0),
                selectors: Vec::new(),
            };
            if let Some(selectors) = go_field(o, "selectors").filter(|s| !s.is_null()) {
                for s in selectors.as_array()? {
                    let s = s.as_object()?;
                    let text = |k: &str| -> Option<String> {
                        go_field(s, k)
                            .map(go_str)
                            .transpose()
                            .ok()
                            .map(Option::unwrap_or_default)
                    };
                    rt.selectors.push(Selector {
                        id: text("id")?,
                        source_path: text("sourcePath")?,
                        cardinality: text("cardinality")?,
                        label_path: text("labelPath")?,
                    });
                }
            }
            out.push(rt);
        }
        Some(out)
    };
    parse().unwrap_or_default()
}

fn effect(def: &Definition) -> String {
    declared_effect(def).unwrap_or_else(|| "read".to_string())
}

/// The effect a definition declares: its own metadata, its registration, the
/// residual effects, then its standalone classification. `effect` falls back
/// to `read` when nothing is declared; the D10 gate does not.
fn declared_effect(def: &Definition) -> Option<String> {
    let declared = meta_string(def.meta.as_ref(), "effect", "");
    if !declared.is_empty() {
        return Some(declared);
    }
    if let Some(e) = registration(&def.name)
        .and_then(|r| r.get("effect"))
        .and_then(J::as_str)
    {
        return Some(e.to_string());
    }
    if let Some(e) = keyed(&source().residual_effects, &def.name).and_then(J::as_str) {
        return Some(e.to_string());
    }
    let classification = standalone_metadata(&def.name)
        .and_then(|m| m.get("opute"))
        .and_then(|o| o.get("classification"))
        .and_then(J::as_str)
        .map(str::trim)
        .unwrap_or("");
    match classification {
        "" => None,
        "read_only" => Some("read".to_string()),
        other => Some(other.to_string()),
    }
}

/// Decision D10 (`standalone-read-only-gate`): whether a standalone server
/// with mutations disabled may run `name`. A tool the catalog publishes runs
/// only when its published effect is `read`; a tool it does not publish runs
/// only when a `read` effect is declared, never inferred.
pub fn standalone_read_only(catalog: &Snapshot, name: &str) -> bool {
    if is_standalone_mutation(name) {
        return false;
    }
    if let Some(d) = catalog.find(name) {
        return d.effect == "read";
    }
    source()
        .internal
        .iter()
        .find(|d| d.name == name)
        .and_then(declared_effect)
        .is_some_and(|e| e == "read")
}

/// D55: the effect a mutation refusal names: the published one, else the
/// declared one, else `mutation`. A standalone mutation is never `read`.
pub fn admission_effect(catalog: &Snapshot, name: &str) -> String {
    let effect = match catalog.find(name) {
        Some(d) => Some(d.effect.clone()),
        None => source()
            .internal
            .iter()
            .find(|d| d.name == name)
            .and_then(declared_effect),
    };
    effect
        .filter(|e| !e.is_empty() && e != "read")
        .unwrap_or_else(|| "mutation".into())
}

fn descriptor(provider: &str, def: &Definition) -> Descriptor {
    let meta = def.meta.as_ref();
    let effect = effect(def);
    let mut gate_message = meta_string(meta, "gateMessage", "");
    let mut consequence = meta_string(meta, "consequence", "");
    if effect != "read" {
        if gate_message.is_empty() {
            gate_message = "Host approval is required before this capability can execute.".into();
        }
        if consequence.is_empty() {
            consequence = format!("This capability may change host state (effect: {effect}).");
        }
    }
    let default_labels: BTreeMap<String, String> = meta
        .and_then(|m| m.get("defaultLabels"))
        .and_then(J::as_object)
        .map(|o| {
            o.iter()
                .filter_map(|(k, v)| {
                    v.as_str()
                        .filter(|s| !s.trim().is_empty())
                        .map(|s| (k.clone(), s.to_string()))
                })
                .collect()
        })
        .unwrap_or_default();
    Descriptor {
        operation_id: def.name.clone(),
        capability_id: String::new(),
        version: 1,
        task_support: String::new(),
        validation_schema: String::new(),
        observation_schema: String::new(),
        generation_id: String::new(),
        name: def.name.clone(),
        title: def.title.clone(),
        description: def.description.clone(),
        input_schema: def.input_schema.clone(),
        output_schema: def.output_schema.clone(),
        output_type: meta_string(meta, "outputType", ""),
        result_types: result_types(meta),
        privilege: meta_string(meta, "privilege", &effect),
        requires_approval: effect != "read",
        provider: provider.to_string(),
        implementation: format!("host-agent:{provider}"),
        resource_kinds: string_slice(meta.and_then(|m| m.get("resourceKinds"))),
        required_fields: def
            .input_schema
            .get("required")
            .and_then(J::as_array)
            .map(|a| a.iter().filter_map(J::as_str).map(str::to_string).collect())
            .unwrap_or_default(),
        produced_observables: string_slice(meta.and_then(|m| m.get("producedObservables"))),
        argument_producers: BTreeMap::new(),
        default_labels: (!default_labels.is_empty()).then_some(default_labels),
        gate_message,
        consequence,
        resource_cost: resource_cost(def),
        idempotent: effect == "read" || meta_bool(meta, "idempotent"),
        supports_readiness: meta_bool(meta, "supportsReadiness") || effect != "read",
        requires: resource_bindings(def, true),
        produces: resource_bindings(def, false),
        alias_of: String::new(),
        input_edges: Vec::new(),
        output_edges: Vec::new(),
        effect,
    }
}

fn default_labels(schema: &J) -> Option<BTreeMap<String, String>> {
    let properties = schema.get("properties")?.as_object()?;
    let labels: BTreeMap<String, String> = properties
        .iter()
        .filter(|(_, p)| p.as_object().is_some_and(|p| p.contains_key("default")))
        .map(|(k, _)| (k.clone(), "default".to_string()))
        .collect();
    (!labels.is_empty()).then_some(labels)
}

fn derive_edges(descriptors: &[Descriptor]) -> Vec<Edge> {
    let mut edges = Vec::new();
    for target in descriptors {
        for required in &target.requires {
            if required.argument.trim().is_empty() || required.resource_type.trim().is_empty() {
                continue;
            }
            for source in descriptors {
                if source.name == target.name {
                    continue;
                }
                for produced in &source.produces {
                    if produced.resource_type != required.resource_type
                        || produced.source_path.trim().is_empty()
                    {
                        continue;
                    }
                    edges.push(Edge {
                        source_tool: source.name.clone(),
                        source_path: produced.source_path.clone(),
                        target_tool: target.name.clone(),
                        target_argument: required.argument.clone(),
                        resource_type: required.resource_type.clone(),
                        selector_id: produced.selector_id.clone(),
                        required: required.required,
                    });
                }
            }
        }
    }
    edges.sort_by(|a, b| {
        (
            &a.source_tool,
            &a.target_tool,
            &a.target_argument,
            &a.source_path,
            &a.resource_type,
        )
            .cmp(&(
                &b.source_tool,
                &b.target_tool,
                &b.target_argument,
                &b.source_path,
                &b.resource_type,
            ))
    });
    edges
}

/// A published catalog: Go's `CapabilityCatalogSnapshot`.
#[derive(Clone, Debug)]
pub struct Snapshot {
    pub provider_id: String,
    pub revision: String,
    pub tools: Vec<Descriptor>,
    pub edges: Vec<Edge>,
    /// Provider operations declared with `aliasOf`: callable, never listed,
    /// and outside the revision.
    pub hidden: Vec<Descriptor>,
}

impl Snapshot {
    /// The descriptor a call by `name` uses: a published tool, or, for a D19
    /// alias of a tool this snapshot publishes, Go's own descriptor under
    /// the Go name, which is never listed.
    pub fn find(&self, name: &str) -> Option<&Descriptor> {
        if let Some(d) = self.tools.iter().find(|d| d.name == name) {
            return Some(d);
        }
        if let Some(d) = self.hidden.iter().find(|d| d.name == name) {
            return Some(d);
        }
        let neutral = neutral_name(name)?;
        self.tools.iter().find(|d| d.name == neutral)?;
        alias_descriptors().iter().find(|d| d.name == name)
    }

    /// `json.Marshal(CapabilityCatalogSnapshot)`.
    pub fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        o.str("providerId", &self.provider_id, false);
        o.str("catalogRevision", &self.revision, false);
        let out = o.key("tools");
        out.push('[');
        for (i, d) in self.tools.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            d.encode(out);
        }
        out.push(']');
        o.list("edges", &self.edges, Edge::encode);
        o.end();
    }
}

/// `BuildCapabilityCatalog`: first definition per name wins, sorted by
/// operation id, then defaults, edges and the revision.
pub fn build(_provider: &str, defs: &[Definition]) -> Snapshot {
    let provider = "incus";
    let mut by_name: BTreeMap<&str, &Definition> = BTreeMap::new();
    for def in defs {
        if !def.name.trim().is_empty() {
            by_name.entry(def.name.as_str()).or_insert(def);
        }
    }
    let tools: Vec<Descriptor> = by_name.values().map(|d| descriptor(provider, d)).collect();
    build_from_descriptors(provider, &tools)
}

/// Trusted dynamic descriptors enter the same default, relationship and hash path.
/// First name wins; generated edges are rebuilt rather than carried from an old snapshot.
pub fn build_from_descriptors(_provider: &str, descriptors: &[Descriptor]) -> Snapshot {
    let (hidden, listed): (Vec<Descriptor>, Vec<Descriptor>) = descriptors
        .iter()
        .cloned()
        .partition(|d| !d.alias_of.is_empty());
    let mut snapshot = build_listed(&listed);
    if !hidden.is_empty() {
        snapshot.hidden = build_listed(&hidden).tools;
    }
    snapshot
}

fn build_listed(descriptors: &[Descriptor]) -> Snapshot {
    // Pinned NormalizeProviderID resolves every supported value to incus.
    let provider = "incus";
    let mut seen = std::collections::BTreeSet::new();
    let mut tools: Vec<Descriptor> = descriptors
        .iter()
        .filter(|d| !d.name.trim().is_empty() && seen.insert(d.name.clone()))
        .cloned()
        .collect();
    tools.sort_by(|a, b| a.operation_id.cmp(&b.operation_id));
    for d in &mut tools {
        // Go clones descriptors by JSON round-trip: omitempty maps become nil.
        if d.output_schema
            .as_ref()
            .is_some_and(|s| s.as_object().is_some_and(Map::is_empty))
        {
            d.output_schema = None;
        }
        if d.default_labels.as_ref().is_some_and(BTreeMap::is_empty) {
            d.default_labels = None;
        }
        d.input_edges.clear();
        d.output_edges.clear();
        d.argument_producers.clear();
        if d.default_labels.is_none() {
            d.default_labels = default_labels(&d.input_schema);
        }
    }
    let edges = derive_edges(&tools);
    {
        let index: BTreeMap<String, usize> = tools
            .iter()
            .enumerate()
            .map(|(i, d)| (d.name.clone(), i))
            .collect();
        for edge in &edges {
            if let Some(&i) = index.get(&edge.source_tool) {
                tools[i].output_edges.push(edge.clone());
            }
            if let Some(&i) = index.get(&edge.target_tool) {
                tools[i].input_edges.push(edge.clone());
                let producers = tools[i]
                    .argument_producers
                    .entry(edge.target_argument.clone())
                    .or_default();
                if !producers.contains(&edge.source_tool) {
                    producers.push(edge.source_tool.clone());
                }
            }
        }
    }
    let mut canonical = String::from("{\"providerId\":");
    encode_string(provider, &mut canonical);
    canonical.push_str(",\"tools\":[");
    for (i, d) in tools.iter().enumerate() {
        if i > 0 {
            canonical.push(',');
        }
        d.encode(&mut canonical);
    }
    canonical.push(']');
    if !edges.is_empty() {
        canonical.push_str(",\"edges\":[");
        for (i, e) in edges.iter().enumerate() {
            if i > 0 {
                canonical.push(',');
            }
            e.encode(&mut canonical);
        }
        canonical.push(']');
    }
    canonical.push('}');
    let digest = <sha2::Sha256 as sha2::Digest>::digest(canonical.as_bytes());
    Snapshot {
        provider_id: provider.to_string(),
        revision: format!("sha256:{}", hex::encode(digest)),
        tools,
        edges,
        hidden: Vec::new(),
    }
}

/// The single manifest-operation projection used by candidate and active generations.
/// Pinned to hostmcp.providerOperationDescriptor; it does not infer host defaults.
// Public activation remains closed until the M7 runtime seam is wired.
#[cfg_attr(not(test), allow(dead_code))]
pub fn provider_descriptors(
    manifest: &crate::provider::definition::InstallManifest,
    generation: &str,
) -> Vec<Descriptor> {
    use crate::provider::definition::ResourceBinding;
    let bindings = |items: &[ResourceBinding]| {
        items
            .iter()
            .map(|b| Binding {
                argument: b.argument.clone(),
                resource_type: b.resource_type.clone(),
                source_path: b.source_path.clone(),
                selector_id: b.selector_id.clone(),
                required: b.required,
            })
            .collect()
    };
    let mut descriptors = Vec::new();
    for service in &manifest.services {
        for operation in &service.operations {
            let description = operation.description.trim();
            descriptors.push(Descriptor {
                operation_id: operation.id.clone(),
                capability_id: service.capability_id.trim().into(),
                version: if operation.version == 0 {
                    1
                } else {
                    operation.version
                },
                task_support: operation.task_support.clone(),
                validation_schema: operation.validation_schema.clone(),
                observation_schema: if operation.observation_schema.trim().is_empty() {
                    "opute-capability-observation.v1".into()
                } else {
                    operation.observation_schema.trim().into()
                },
                generation_id: generation.into(),
                name: operation.id.clone(),
                title: String::new(),
                description: if description.is_empty() {
                    format!("Provider service {} operation {}", service.id, operation.id)
                } else {
                    description.into()
                },
                input_schema: operation
                    .input_schema
                    .clone()
                    .map(J::Object)
                    .unwrap_or(J::Null),
                output_schema: operation.output_schema.clone().map(J::Object),
                output_type: operation.output_type.clone(),
                result_types: operation
                    .result_types
                    .iter()
                    .map(|r| ResultType {
                        id: r.id.clone(),
                        version: r.version,
                        selectors: r
                            .selectors
                            .iter()
                            .map(|s| Selector {
                                id: s.id.clone(),
                                source_path: s.source_path.clone(),
                                cardinality: s.cardinality.clone(),
                                label_path: s.label_path.clone(),
                            })
                            .collect(),
                    })
                    .collect(),
                effect: operation.effect.clone(),
                privilege: operation.effect.clone(),
                requires_approval: operation.effect != "read",
                provider: manifest.provider.id.clone(),
                implementation: format!("provider:{}", manifest.provider.id),
                resource_kinds: operation.resource_kinds.to_vec(),
                required_fields: operation
                    .input_schema
                    .as_ref()
                    .and_then(|m| m.get("required"))
                    .and_then(J::as_array)
                    .map(|a| a.iter().filter_map(J::as_str).map(str::to_string).collect())
                    .unwrap_or_default(),
                produced_observables: Vec::new(),
                argument_producers: BTreeMap::new(),
                default_labels: None,
                gate_message: String::new(),
                consequence: String::new(),
                resource_cost: operation.resource_cost.as_ref().map(|c| ResourceCost {
                    cpu_cores: c.cpu_cores,
                    memory_bytes: c.memory_bytes,
                    disk_bytes: c.disk_bytes,
                    tasks: c.tasks,
                    class: c.class.clone(),
                    argument_bindings: c.argument_bindings.as_ref().map(|b| {
                        [
                            b.cpu_cores.clone(),
                            b.memory_bytes.clone(),
                            b.disk_bytes.clone(),
                            b.tasks.clone(),
                        ]
                    }),
                }),
                idempotent: operation.idempotent,
                supports_readiness: operation.supports_readiness,
                requires: bindings(&operation.requires),
                produces: bindings(&operation.produces),
                input_edges: Vec::new(),
                output_edges: Vec::new(),
                alias_of: operation.alias_of.clone(),
            });
        }
    }
    descriptors
}

/// Project a candidate's own generation over the active snapshot without mutating it.
/// The runtime must still check its candidate connection and generation admission.
#[cfg_attr(not(test), allow(dead_code))]
pub fn with_provider_generation(
    active: &Snapshot,
    manifest: &crate::provider::definition::InstallManifest,
    generation: &str,
) -> Snapshot {
    let mut descriptors: Vec<Descriptor> = active
        .tools
        .iter()
        .chain(&active.hidden)
        .filter(|d| d.provider != manifest.provider.id)
        .cloned()
        .collect();
    descriptors.extend(provider_descriptors(manifest, generation));
    build_from_descriptors(&active.provider_id, &descriptors)
}

// --- encoding/json projections ----------------------------------------------------------

/// Writes struct fields in declaration order, skipping `omitempty` zeros.
struct Obj<'a> {
    out: &'a mut String,
    first: bool,
}

impl<'a> Obj<'a> {
    fn new(out: &'a mut String) -> Self {
        out.push('{');
        Obj { out, first: true }
    }
    fn key(&mut self, k: &str) -> &mut String {
        if !self.first {
            self.out.push(',');
        }
        self.first = false;
        encode_string(k, self.out);
        self.out.push(':');
        self.out
    }
    fn str(&mut self, k: &str, v: &str, omit_empty: bool) {
        if omit_empty && v.is_empty() {
            return;
        }
        let out = self.key(k);
        encode_string(v, out);
    }
    fn bool(&mut self, k: &str, v: bool, omit_empty: bool) {
        if omit_empty && !v {
            return;
        }
        self.key(k).push_str(if v { "true" } else { "false" });
    }
    fn int(&mut self, k: &str, v: i64, omit_empty: bool) {
        if omit_empty && v == 0 {
            return;
        }
        let s = v.to_string();
        self.key(k).push_str(&s);
    }
    fn value(&mut self, k: &str, v: &J) {
        let out = self.key(k);
        encode(v, out);
    }
    fn strings(&mut self, k: &str, v: &[String]) {
        if v.is_empty() {
            return;
        }
        let out = self.key(k);
        out.push('[');
        for (i, s) in v.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            encode_string(s, out);
        }
        out.push(']');
    }
    fn list<T>(&mut self, k: &str, v: &[T], f: impl Fn(&T, &mut String)) {
        if v.is_empty() {
            return;
        }
        let out = self.key(k);
        out.push('[');
        for (i, item) in v.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            f(item, out);
        }
        out.push(']');
    }
    fn end(self) {
        self.out.push('}');
    }
}

/// `map[string]any` with `omitempty`: absent or empty maps are omitted.
fn non_empty_map(v: &Option<J>) -> Option<&J> {
    v.as_ref()
        .filter(|v| !v.is_null() && v.as_object().is_none_or(|o| !o.is_empty()))
}

impl Binding {
    fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        o.str("argument", &self.argument, true);
        o.str("resourceType", &self.resource_type, false);
        o.str("sourcePath", &self.source_path, true);
        o.str("selectorId", &self.selector_id, true);
        o.bool("required", self.required, true);
        o.end();
    }
}

impl Edge {
    fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        o.str("sourceTool", &self.source_tool, false);
        o.str("sourcePath", &self.source_path, false);
        o.str("targetTool", &self.target_tool, false);
        o.str("targetArgument", &self.target_argument, false);
        o.str("resourceType", &self.resource_type, false);
        o.str("selectorId", &self.selector_id, true);
        o.bool("required", self.required, true);
        o.end();
    }
}

impl ResourceCost {
    fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        if self.cpu_cores != 0.0 {
            let out = o.key("cpuCores");
            encode_float(self.cpu_cores, out);
        }
        o.int("memoryBytes", self.memory_bytes, true);
        o.int("diskBytes", self.disk_bytes, true);
        o.int("tasks", self.tasks, true);
        o.str("class", &self.class, true);
        if let Some(b) = &self.argument_bindings {
            let out = o.key("argumentBindings");
            let mut inner = Obj::new(out);
            for (k, v) in ["cpuCores", "memoryBytes", "diskBytes", "tasks"]
                .iter()
                .zip(b)
            {
                inner.str(k, v, true);
            }
            inner.end();
        }
        o.end();
    }
}

impl ResultType {
    fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        o.str("id", &self.id, false);
        o.int("version", self.version, false);
        o.list("selectors", &self.selectors, |s, out| {
            let mut o = Obj::new(out);
            o.str("id", &s.id, false);
            o.str("sourcePath", &s.source_path, false);
            o.str("cardinality", &s.cardinality, false);
            o.str("labelPath", &s.label_path, true);
            o.end();
        });
        o.end();
    }
}

impl Descriptor {
    /// `json.Marshal(CapabilityDescriptor)`.
    pub fn encode(&self, out: &mut String) {
        let mut o = Obj::new(out);
        o.str("operationId", &self.operation_id, false);
        o.str("capabilityId", &self.capability_id, true);
        o.int("version", self.version, true);
        o.str("name", &self.name, false);
        o.str("title", &self.title, true);
        o.str("description", &self.description, true);
        o.value("inputSchema", &self.input_schema);
        if let Some(schema) = non_empty_map(&self.output_schema) {
            o.value("outputSchema", schema);
        }
        o.str("outputType", &self.output_type, true);
        o.list("resultTypes", &self.result_types, ResultType::encode);
        o.str("effect", &self.effect, false);
        o.str("privilege", &self.privilege, true);
        o.bool("requiresApproval", self.requires_approval, false);
        o.str("provider", &self.provider, false);
        o.str("implementation", &self.implementation, false);
        o.strings("resourceKinds", &self.resource_kinds);
        o.strings("requiredFields", &self.required_fields);
        o.strings("producedObservables", &self.produced_observables);
        if !self.argument_producers.is_empty() {
            let out = o.key("argumentProducers");
            let mut m = Obj::new(out);
            for (k, v) in &self.argument_producers {
                let out = m.key(k);
                out.push('[');
                for (i, s) in v.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    encode_string(s, out);
                }
                out.push(']');
            }
            m.end();
        }
        if let Some(labels) = &self.default_labels {
            let out = o.key("defaultLabels");
            let mut m = Obj::new(out);
            for (k, v) in labels {
                m.str(k, v, false);
            }
            m.end();
        }
        o.str("gateMessage", &self.gate_message, true);
        o.str("consequence", &self.consequence, true);
        if let Some(cost) = &self.resource_cost {
            let out = o.key("resourceCost");
            cost.encode(out);
        }
        o.bool("idempotent", self.idempotent, false);
        o.bool("supportsReadiness", self.supports_readiness, false);
        o.str("taskSupport", &self.task_support, true);
        o.str("validationSchema", &self.validation_schema, true);
        o.str("observationSchema", &self.observation_schema, true);
        o.str("generationId", &self.generation_id, true);
        o.list("requires", &self.requires, Binding::encode);
        o.list("produces", &self.produces, Binding::encode);
        o.list("inputEdges", &self.input_edges, Edge::encode);
        o.list("outputEdges", &self.output_edges, Edge::encode);
        o.end();
    }

    pub fn to_json(&self) -> J {
        let mut s = String::new();
        self.encode(&mut s);
        serde_json::from_str(&s).expect("descriptor encodes as JSON")
    }
}

// --- the published catalogs ----------------------------------------------------------

/// The one served catalog (`platform-neutral-host-agent`, N1): the host
/// definitions plus the profile definitions (Go's standalone sets).
/// D37: tools the descriptor source still defines, as Go v0.2.4 published
/// them, that no Host Agent build publishes: they have no owner on the host
/// (`withdraw-platform-and-legacy-provider-tools`). A call naming one is an
/// unknown tool.
pub const WITHDRAWN: &[&str] = &[
    "register_kubernetes_cluster",
    "list_agents",
    "install_provider_tools",
    "uninstall_provider_tools",
];

/// Tools an owner decision added after Go v0.2.4's published catalog: D57,
/// the removal of what `ensure_public_mcp_tunnel` installs
/// (`one-cloudflare-connector`). Only the checks against that catalog read it.
#[cfg(test)]
pub const ADDED: &[&str] = &["remove_public_mcp_tunnel"];

pub fn served() -> &'static Snapshot {
    static SERVED: OnceLock<Snapshot> = OnceLock::new();
    SERVED.get_or_init(|| {
        let src = source();
        let mut defs = src.host.clone();
        defs.extend(src.standalone.iter().cloned());
        defs.extend(src.standalone_from_all.iter().cloned());
        defs.retain(|d| !WITHDRAWN.contains(&d.name.as_str()));
        build(&src.provider_id, &canonicalize(&defs))
    })
}

/// Host-internal tools: dispatchable over `tools/call`, never listed.
pub fn internal() -> &'static Snapshot {
    static INTERNAL: OnceLock<Snapshot> = OnceLock::new();
    INTERNAL.get_or_init(|| build(&source().provider_id, &canonicalize(&source().internal)))
}

/// The `implementation` every built-in descriptor publishes.
pub fn builtin_implementation() -> String {
    format!("host-agent:{}", source().provider_id)
}

/// A descriptor from the one descriptor source, served or among the
/// host-internal tools: a built-in Service Definition.
pub fn source_descriptor(name: &str) -> Option<Descriptor> {
    [served(), internal()]
        .into_iter()
        .flat_map(|snapshot| snapshot.tools.iter())
        .find(|descriptor| descriptor.name == name)
        .cloned()
}

/// Every name the descriptor source defines, in source order.
#[cfg(test)]
pub fn source_names() -> Vec<String> {
    let src = source();
    let mut names: Vec<String> = Vec::new();
    for def in src
        .host
        .iter()
        .chain(&src.standalone)
        .chain(&src.standalone_from_all)
        .chain(&src.internal)
    {
        if !names.contains(&def.name) {
            names.push(def.name.clone());
        }
    }
    names
}

/// `HostToolNamesForProvider`: the host catalog's tool names.
pub fn host_tool_names() -> Vec<String> {
    source().host.iter().map(|d| d.name.clone()).collect()
}

/// The host tool names a provider callback may call: the published names
/// and their D19 aliases.
pub fn callable_host_tool_names() -> Vec<String> {
    let published = host_tool_names();
    let aliases: Vec<String> = alias_names()
        .into_iter()
        .filter(|go| neutral_name(go).is_some_and(|n| published.iter().any(|h| h == n)))
        .collect();
    published.into_iter().chain(aliases).collect()
}

/// `WireToolName`.
pub fn wire_name(prefix: &str, name: &str) -> String {
    let (prefix, name) = (prefix.trim(), name.trim());
    if prefix.is_empty() || name.is_empty() {
        name.to_string()
    } else {
        format!("{prefix}_{name}")
    }
}

/// The `tools/list` entries `addRegisteredCapability` publishes, sorted by
/// wire name as the SDK lists them.
pub fn published_tools(snapshot: &Snapshot, prefix: &str) -> Vec<J> {
    let mut tools: Vec<J> = snapshot
        .tools
        .iter()
        .map(|d| {
            let mut tool = Map::new();
            tool.insert(
                "_meta".into(),
                json!({"catalogRevision": snapshot.revision, "capability": d.to_json()}),
            );
            if !d.description.is_empty() {
                tool.insert("description".into(), J::from(d.description.clone()));
            }
            tool.insert("inputSchema".into(), d.input_schema.clone());
            tool.insert("name".into(), J::from(wire_name(prefix, &d.name)));
            if let Some(schema) = d.output_schema.as_ref().filter(|s| !s.is_null()) {
                tool.insert("outputSchema".into(), schema.clone());
            }
            // D55: the hints follow the published effect, for every caller.
            let annotations = if d.effect == "read" {
                json!({"readOnlyHint": true})
            } else {
                json!({"readOnlyHint": false, "destructiveHint": d.effect == "destructive"})
            };
            tool.insert("annotations".into(), annotations);
            J::Object(tool)
        })
        .collect();
    tools.sort_by(|a, b| a["name"].as_str().cmp(&b["name"].as_str()));
    tools
}

#[cfg(test)]
mod tests {
    use super::*;

    /// D28 (Q21): the published descriptor declares every input its handler
    /// reads, in both modes.
    /// D28 (Q23): restart_host_service describes user services only, and
    /// its output schema allows the result it returns.
    #[test]
    fn restart_host_service_publishes_what_it_does() {
        {
            let snapshot = served();
            let d = snapshot
                .tools
                .iter()
                .find(|d| d.name == "restart_host_service")
                .unwrap();
            assert!(!d.description.contains("Incus"), "{}", d.description);
            let output = d.output_schema.as_ref().and_then(J::as_object).unwrap();
            let result = serde_json::json!({"serviceName": "opute-bridge", "status": "scheduled",
                "uri": "host-service:local:user/opute-bridge.service"});
            crate::schema::validate_output(output, &result).unwrap();
        }
    }

    /// D28 (Q28): standalone mode publishes the service domain tools with
    /// the cluster `uri` binding their handlers read.
    /// D28 (Q21, found with Q28): the cluster-bound configure_service_domain
    /// declares the serviceName its handler requires.
    #[test]
    fn standalone_configure_service_domain_declares_service_name() {
        let d = served()
            .tools
            .iter()
            .find(|d| d.name == "configure_service_domain")
            .unwrap();
        assert!(d.input_schema["properties"].get("serviceName").is_some());
        let required = d.input_schema["required"].as_array().unwrap();
        assert!(required.contains(&J::from("serviceName")), "{required:?}");
    }

    #[test]
    fn standalone_service_domain_tools_bind_their_cluster() {
        for tool in ["configure_service_domain", "remove_service_domain"] {
            let d = served().tools.iter().find(|d| d.name == tool).unwrap();
            let required = d.input_schema["required"].as_array().unwrap();
            assert!(required.contains(&J::from("uri")), "{tool}: {required:?}");
            assert!(
                !required.contains(&J::from("vmName")),
                "{tool}: {required:?}"
            );
        }
    }

    #[test]
    fn published_schemas_declare_the_inputs_their_handlers_read() {
        {
            let snapshot = served();
            for (tool, input) in [
                ("restart_host_service", "serviceName"),
                ("provision_container", "ipv4Address"),
            ] {
                let descriptor = snapshot.tools.iter().find(|d| d.name == tool).unwrap();
                assert!(
                    descriptor.input_schema["properties"].get(input).is_some(),
                    "{tool} does not declare {input}"
                );
            }
        }
    }

    #[test]
    #[ignore = "requires the pinned provider catalog differential driver"]
    fn provider_catalog_fixture() {
        let input: J = serde_json::from_slice(
            &std::fs::read(std::env::var("PARITY_PROVIDER_CATALOG_INPUT").unwrap()).unwrap(),
        )
        .unwrap();
        let rows = input
            .as_array()
            .unwrap()
            .iter()
            .map(|row| {
                let raw = serde_json::to_string(&row["manifest"]).unwrap();
                let node = crate::gojson::parse(raw.as_bytes()).unwrap();
                let manifest = match crate::provider::definition::decode_manifest(&node) {
                    Ok(manifest) => manifest,
                    Err(error) => return json!({"error": error}),
                };
                let generation = row["generation"].as_str().unwrap_or_default();
                let descriptors = provider_descriptors(&manifest, generation);
                let mut encoded = String::from("[");
                for (i, descriptor) in descriptors.iter().enumerate() {
                    if i > 0 {
                        encoded.push(',');
                    }
                    descriptor.encode(&mut encoded);
                }
                encoded.push(']');
                let base = served();
                let mut active = base.clone();
                // Replacements compare already-materialized edges with a fresh rebuild.
                if let Some(old) = row.get("previous").filter(|p| !p.is_null()) {
                    let raw = serde_json::to_string(old).unwrap();
                    let old = crate::provider::definition::decode_manifest(
                        &crate::gojson::parse(raw.as_bytes()).unwrap(),
                    )
                    .unwrap();
                    active = with_provider_generation(&active, &old, "old-generation");
                }
                if let Some(query) = row.get("candidateLookup") {
                    let candidates = crate::provider::candidates::Candidates::default();
                    if query["manifestPresent"].as_bool().unwrap_or(false) {
                        candidates.set_manifest(generation, manifest);
                    }
                    if query["adapterPresent"].as_bool().unwrap_or(false) {
                        candidates.set_adapter(generation, None);
                    }
                    let query_generation = query["generation"].as_str().unwrap_or_default();
                    let snapshot = candidates.snapshot(&active, query_generation).map(|snapshot| {
                        let mut encoded = String::new(); snapshot.encode(&mut encoded); encoded
                    });
                    let descriptor = candidates.descriptor(query_generation, query["name"].as_str().unwrap_or_default()).map(|descriptor| {
                        let mut encoded = String::new(); descriptor.encode(&mut encoded); encoded
                    });
                    let mut active_encoded = String::new(); active.encode(&mut active_encoded);
                    return json!({"active":active_encoded,"candidate":snapshot,"descriptor":descriptor});
                }
                let private = with_provider_generation(&active, &manifest, generation);
                let mut active_encoded = String::new();
                active.encode(&mut active_encoded);
                let mut private_encoded = String::new();
                private.encode(&mut private_encoded);
                json!({"descriptors":encoded,"active":active_encoded,"candidate":private_encoded})
            })
            .collect::<Vec<_>>();
        std::fs::write(
            std::env::var("PARITY_PROVIDER_CATALOG_OUTPUT").unwrap(),
            serde_json::to_vec_pretty(&rows).unwrap(),
        )
        .unwrap();
    }

    #[test]
    fn catalog_sizes_match_go() {
        assert_eq!(served().tools.len(), 142 + ADDED.len() - WITHDRAWN.len());
        assert!(served().revision.starts_with("sha256:"));
    }

    /// X5: a catalog change needs a reviewed manifest update.
    #[test]
    fn revisions_match_manifest() {
        let manifest: J =
            serde_json::from_str(include_str!("../../../parity-manifest.json")).unwrap();
        let recorded = &manifest["catalogRevisions"];
        assert_eq!(
            recorded["standalone"]["rust"].as_str(),
            Some(served().revision.as_str())
        );
        // `platform` records the catalog Go's platform mode served, which no
        // build serves since platform-neutral-host-agent.
        // Each Go value is Go v0.2.4's own revision. Until D28 the Rust
        // catalog under Go's names hashed to it; the decided fixes (Q21)
        // changed descriptors, so the un-renamed catalog no longer does
        // and the pair only records what each side published.
        let src = source();
        let go_platform = build(&src.provider_id, &canonicalize(&src.go_host));
        for pair in [&recorded["platform"], &recorded["standalone"]] {
            assert!(pair["go"]
                .as_str()
                .is_some_and(|go| go.starts_with("sha256:")));
        }
        assert_ne!(
            recorded["platform"]["go"].as_str(),
            Some(go_platform.revision.as_str())
        );
    }

    /// D19: neutral names published in every mode, Go names only as
    /// hidden aliases carrying Go's own descriptor.
    #[test]
    fn neutral_names_replace_go_names() {
        {
            let cat = served();
            for go in alias_names() {
                assert!(cat.tools.iter().all(|d| d.name != go), "{go} is listed");
                let Some(neutral) = neutral_name(&go) else {
                    unreachable!()
                };
                match cat.tools.iter().find(|d| d.name == neutral) {
                    Some(published) => {
                        let alias = cat.find(&go).expect("alias resolves");
                        assert_eq!(alias.name, go);
                        assert_eq!(alias.effect, published.effect);
                    }
                    None => assert!(cat.find(&go).is_none(), "{go} without {neutral}"),
                }
            }
        }
        let cat = served();
        let install = cat.find("install_virtualization_stack").unwrap();
        assert!(install.input_schema["properties"]
            .get("packageName")
            .is_some());
        assert!(install.input_schema["properties"]
            .get("incusPackage")
            .is_none());
        let alias = cat.find("install_incus_stack").unwrap();
        assert!(alias.input_schema["properties"]
            .get("incusPackage")
            .is_some());
        let compact = cat.find("compact_host_vm_disk").unwrap();
        assert!(compact.description.contains("shutdown_host_vm_subsystem"));
        assert!(!compact.description.contains("shutdown_wsl"));
        assert!(cat.find("install_virtualization_stack_x").is_none());
    }

    /// m19 (S5): every declared input whose name says it is a credential
    /// is published writeOnly, so D13's storage projection redacts it.
    /// Undeclared inputs are already redacted by the fail-closed rule.
    #[test]
    fn every_declared_credential_input_is_write_only() {
        let secret = regex::Regex::new(
            r"(?i)(token|secret|password|passwd|credential|authkey|apikey|bearerkey|privatekey)s?$",
        )
        .unwrap();
        fn walk(schema: &J, at: &str, secret: &regex::Regex, out: &mut Vec<String>) {
            let Some(props) = schema.get("properties").and_then(J::as_object) else {
                return;
            };
            for (key, child) in props {
                let path = format!("{at}/{key}");
                if secret.is_match(key)
                    && child.get("type") == Some(&J::from("string"))
                    && child.get("writeOnly") != Some(&J::Bool(true))
                {
                    out.push(path.clone());
                }
                walk(child, &path, secret, out);
                if let Some(items) = child.get("items") {
                    walk(items, &format!("{path}[]"), secret, out);
                }
            }
        }
        let mut missing = Vec::new();
        for d in &served().tools {
            walk(&d.input_schema, &d.name, &secret, &mut missing);
        }
        missing.sort();
        missing.dedup();
        assert!(
            missing.is_empty(),
            "credential inputs not writeOnly: {missing:?}"
        );
    }

    /// D24: the relay token is published writeOnly in every postgres
    /// service tool, so the storage projection redacts it at the top level
    /// and under localRelay; delivery still hides only marked fields.
    #[test]
    fn d24_marks_the_relay_token_write_only() {
        let token = J::from("relay-token-0123456789abcdef0123456789");
        {
            let cat = served();
            for (tool, path) in write_only_fields()
                .iter()
                .flat_map(|(tool, paths)| paths.iter().map(move |p| (tool, p)))
            {
                let Some(d) = cat.find(tool) else {
                    assert!(tool == "remove_postgresql_service", "{tool} missing");
                    continue;
                };
                let pointer: String = path.iter().map(|k| format!("/properties/{k}")).collect();
                assert_eq!(
                    d.input_schema.pointer(&format!("{pointer}/writeOnly")),
                    Some(&J::Bool(true)),
                    "{tool} {pointer}"
                );
                let mut args = J::from("[placeholder]");
                for key in path.iter().rev() {
                    args = json!({ key: args });
                }
                *args
                    .pointer_mut(&path.iter().map(|k| format!("/{k}")).collect::<String>())
                    .unwrap() = token.clone();
                let stored = crate::evidence::redact_for_storage(&args, d.input_schema.as_object());
                assert!(
                    !stored.to_string().contains(token.as_str().unwrap()),
                    "{tool}: {stored}"
                );
            }
        }
        // Go's own definitions stay unmarked: the Go revision pairing is Go's.
        let go = source()
            .go_definitions
            .iter()
            .find(|d| d.name == "release_postgresql_service_relay")
            .unwrap();
        assert!(go.input_schema["properties"]["relayToken"]
            .get("writeOnly")
            .is_none());
    }

    #[test]
    fn d23_publishes_neutral_selector_values() {
        let snapshot = served();
        let enum_of = |tool: &str, field: &str| {
            snapshot.find(tool).unwrap().input_schema["properties"][field]["enum"].clone()
        };
        assert_eq!(
            enum_of("ensure_oci_builder", "builder"),
            json!(["auto", "container-engine", "image-builder", "build-daemon"])
        );
        assert_eq!(
            enum_of("inspect_container_storage", "runtime"),
            json!(["auto", "container-engine"])
        );
        // The Go value validates as the published one and reaches the
        // Consumer as Go's.
        let go = json!({"builder": "podman", "image": "x"});
        let published =
            published_value_arguments("build_and_push_oci_image", go.as_object().unwrap()).unwrap();
        assert_eq!(published["builder"], "container-engine");
        assert_eq!(
            go_value_arguments("build_and_push_oci_image", &published).unwrap()["builder"],
            "podman"
        );
        assert_eq!(
            go_value_arguments(
                "ensure_oci_builder",
                json!({"builder": "auto"}).as_object().unwrap()
            )
            .unwrap()["builder"],
            "auto"
        );
        assert!(published_value_arguments("get_host_info", &Map::new()).is_none());
        // Results publish mapped values at any depth; others stay.
        let mut result = json!({"builder": "buildkit", "runtime": "podman",
            "before": {"runtime": "podman", "storageDriver": "overlay"}, "other": "podman"});
        publish_result_values("cleanup_container_storage", &mut result);
        assert_eq!(
            result,
            json!({"builder": "build-daemon", "runtime": "container-engine",
            "before": {"runtime": "container-engine", "storageDriver": "overlay"}, "other": "podman"})
        );
        let mut docker = json!({"builder": "docker"});
        publish_result_values("build_and_push_oci_image", &mut docker);
        assert_eq!(docker["builder"], "docker");
    }

    #[test]
    fn alias_arguments_move_renamed_fields() {
        let args = json!({"incusPackage": "incus", "packageName": "ignored", "x": 1});
        let moved = alias_arguments("install_incus_stack", args.as_object().unwrap());
        assert_eq!(J::Object(moved), json!({"packageName": "incus", "x": 1}));
        let kept = alias_arguments("shutdown_wsl", args.as_object().unwrap());
        assert_eq!(J::Object(kept), args);
        assert_eq!(
            rename_text("shutdown_wsl, not xshutdown_wsl"),
            "shutdown_host_vm_subsystem, not xshutdown_wsl"
        );
    }

    /// D21: Go's reset name reaches the neutral tool, Go's GPU field moves to
    /// the published one, and the published catalog lists neither.
    #[test]
    fn d21_aliases_route_to_neutral_names() {
        assert_eq!(
            neutral_name("reset_incus_stack"),
            Some("reset_virtualization_stack")
        );
        assert!(alias_names().iter().any(|n| n == "reset_incus_stack"));
        let args = json!({"containerName": "box1", "wslGpuLibs": true});
        let moved =
            renamed_field_arguments("provision_container", args.as_object().unwrap()).unwrap();
        assert_eq!(
            J::Object(moved),
            json!({"containerName": "box1", "hostGpuLibs": true})
        );
        let both = json!({"wslGpuLibs": false, "hostGpuLibs": true});
        let kept =
            renamed_field_arguments("provision_container", both.as_object().unwrap()).unwrap();
        assert_eq!(J::Object(kept), json!({"hostGpuLibs": true}));
        let cat = served();
        let listed = |name: &str| cat.tools.iter().any(|d| d.name == name);
        assert!(!listed("reset_incus_stack") && listed("reset_virtualization_stack"));
        // Still callable: find resolves the hidden alias.
        assert!(cat.find("reset_incus_stack").is_some());
        let provision = cat.find("provision_container").unwrap();
        assert!(provision.input_schema["properties"]
            .get("wslGpuLibs")
            .is_none());
        assert!(provision.input_schema["properties"]
            .get("hostGpuLibs")
            .is_some());
    }

    #[test]
    fn wire_names_round_trip() {
        assert_eq!(
            wire_name("ab12cd34", "get_host_info"),
            "ab12cd34_get_host_info"
        );
        assert_eq!(wire_name("", " x "), "x");
    }

    #[test]
    fn malformed_cost_is_dropped_like_go() {
        assert!(parse_cost(&json!({"memoryBytes": 1.5})).is_none());
        assert!(parse_cost(&json!({"class": 3})).is_none());
        let c = parse_cost(&json!({"CPUCORES": 0.5, "tasks": 2})).unwrap();
        assert_eq!((c.cpu_cores, c.tasks), (0.5, 2));
    }

    /// D10: with mutations disabled, standalone runs exactly the tools whose
    /// effect is read, and internal tools only with a declared read effect.
    #[test]
    fn standalone_read_only_gate() {
        let cat = served();
        for d in &cat.tools {
            assert_eq!(
                standalone_read_only(cat, &d.name),
                d.effect == "read",
                "{}",
                d.name
            );
            if is_standalone_mutation(&d.name) {
                assert!(!standalone_read_only(cat, &d.name), "{}", d.name);
            }
        }
        for name in [
            "get_host_info",
            "list_vms",
            "get_host_capacity",
            "detect_host_platform",
            "get_capability_catalog",
        ] {
            assert!(standalone_read_only(cat, name), "{name}");
        }
        let internal: Vec<(&str, bool)> = internal()
            .tools
            .iter()
            .filter(|d| !cat.tools.iter().any(|t| t.name == d.name))
            .map(|d| (d.name.as_str(), standalone_read_only(cat, &d.name)))
            .collect();
        for (name, allowed) in &internal {
            // Inferred `read` (nothing declared) is refused.
            let declared = source()
                .internal
                .iter()
                .find(|d| d.name == *name)
                .and_then(declared_effect);
            assert_eq!(*allowed, declared.as_deref() == Some("read"), "{name}");
        }
        assert!(internal
            .iter()
            .any(|(n, a)| *n == "configure_host_network" && !a));
        assert!(internal.iter().any(|(n, a)| *n == "exec_command" && !a));
        assert!(!standalone_read_only(cat, "no_such_tool"));
        let allowed = cat
            .tools
            .iter()
            .filter(|d| standalone_read_only(cat, &d.name))
            .count();
        assert_eq!(
            allowed,
            cat.tools.iter().filter(|d| d.effect == "read").count()
        );
    }
}
