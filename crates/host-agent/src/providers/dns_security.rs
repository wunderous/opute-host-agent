//! D62: the DNS security capability, `opute.capability.dns-security.v1`.
//!
//! Provider-neutral: the five operations, their inputs, which CAA records the
//! agent set, and the signing status. A provider implements [`ZoneApi`] for
//! its DNS API; nothing here names one.
//!
//! ```text
//!   ensure-caa-records   live CAA set at a name -> refuse a record the agent
//!                        did not set -> create missing, delete stale -> record
//!   remove-caa-records   refuse a foreign record -> delete the agent's -> forget
//!   ensure-signing       off -> turn on; pending | active -> unchanged
//! ```
//!
//! The agent's CAA set is kept per provider in its state directory, since a
//! DNS API need not offer record comments (Route 53 has none).

use crate::provider::definition::{GoSlice, Operation, ResourceCost};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value as J};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

pub const CAPABILITY: &str = "opute.capability.dns-security.v1";
pub const SERVICE: &str = "opute.capability.dns-security";
const PREFIX: &str = "opute.capability.dns-security.";
const MAX_ISSUERS: usize = 8;

/// One CAA record's data (RFC 8659).
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct Caa {
    pub flags: u8,
    pub tag: String,
    pub value: String,
}

/// A CAA record as the provider lists it.
#[derive(Clone, Debug)]
pub struct LiveCaa {
    pub id: String,
    pub caa: Caa,
}

/// The zone's signing state in the capability's terms.
#[derive(Clone, Debug, PartialEq)]
pub enum Signing {
    Off,
    /// Signed; the parent zone has no DS record for it yet.
    Pending,
    Active,
    /// Being turned off at the provider.
    TurningOff,
}

/// RFC 4034 DS record data.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Ds {
    pub key_tag: i64,
    pub algorithm: i64,
    pub digest_type: i64,
    pub digest: String,
}

#[derive(Clone, Debug)]
pub struct SigningState {
    pub signing: Signing,
    /// The provider's own status word, reported as is.
    pub provider_status: String,
    pub ds: Option<Ds>,
}

/// What a provider's DNS API offers this capability, for the one zone it
/// serves.
pub trait ZoneApi {
    fn zone_name(&mut self) -> Result<String, String>;
    fn list_caa(&mut self, name: &str) -> Result<Vec<LiveCaa>, String>;
    fn create_caa(&mut self, name: &str, caa: &Caa) -> Result<(), String>;
    fn delete_caa(&mut self, record: &LiveCaa) -> Result<(), String>;
    fn signing(&mut self) -> Result<SigningState, String>;
    fn turn_signing_on(&mut self) -> Result<SigningState, String>;
}

// --- Service Definition ----------------------------------------------------------

fn operation(id: &str, effect: &str, input: J, output: J) -> Operation {
    let read = effect == "read";
    Operation {
        id: format!("{PREFIX}{id}"),
        version: 1,
        input_schema: input.as_object().cloned(),
        output_schema: output.as_object().cloned(),
        effect: effect.into(),
        resource_kinds: GoSlice(Some(vec!["dns-zone".into()])),
        idempotent: true,
        supports_readiness: !read,
        task_support: if read { "sync_only" } else { "bridged" }.into(),
        resource_cost: (!read).then(|| ResourceCost {
            class: "control".into(),
            ..ResourceCost::default()
        }),
        ..Operation::default()
    }
}

const ZONE_NOTE: &str = "The DNS zone, such as example.com; the provider must serve it.";
const NAME_NOTE: &str = "A name in the zone; the zone apex when absent. A CAA set governs this name and the names below it.";
const DOMAIN: &str = r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]([a-z0-9-]{0,61}[a-z0-9])?$";

fn zone_input(extra: J) -> J {
    let mut properties = json!({
        "zone": {"type": "string", "minLength": 3, "maxLength": 253, "description": ZONE_NOTE},
    });
    if let (Some(p), Some(e)) = (properties.as_object_mut(), extra.as_object()) {
        p.extend(e.clone());
    }
    json!({"type": "object", "required": ["zone"], "additionalProperties": false, "properties": properties})
}

fn caa_output() -> J {
    json!({"type": "object", "required": ["contractVersion", "zone", "name", "records"], "properties": {
        "contractVersion": {"type": "string"},
        "zone": {"type": "string"},
        "name": {"type": "string"},
        "changed": {"type": "boolean"},
        "records": {"type": "array", "items": {"type": "object", "properties": {
            "flags": {"type": "integer"},
            "tag": {"type": "string"},
            "value": {"type": "string"},
            "setByAgent": {"type": "boolean"},
        }}},
    }})
}

fn signing_output() -> J {
    json!({"type": "object", "required": ["contractVersion", "zone", "status"], "properties": {
        "contractVersion": {"type": "string"},
        "zone": {"type": "string"},
        "status": {"type": "string", "enum": ["off", "pending", "active"]},
        "providerStatus": {"type": "string"},
        "changed": {"type": "boolean"},
        "ds": {"type": "object", "properties": {
            "keyTag": {"type": "integer"},
            "algorithm": {"type": "integer"},
            "digestType": {"type": "integer"},
            "digest": {"type": "string"},
            "record": {"type": "string"},
        }},
        "registrarStep": {"type": "string"},
    }})
}

/// The capability's five operations, as every provider declares them.
pub fn operations() -> Vec<Operation> {
    let name = json!({"name": {"type": "string", "minLength": 3, "maxLength": 253, "description": NAME_NOTE}});
    let issuers = |note: &str, min: usize| {
        json!({"type": "array", "minItems": min, "maxItems": MAX_ISSUERS, "uniqueItems": true,
               "items": {"type": "string", "pattern": DOMAIN, "maxLength": 253}, "description": note})
    };
    let mut ensure = name.clone();
    ensure.as_object_mut().unwrap().extend(
        json!({
            "issuers": issuers("Certificate authorities, by their CAA domain (letsencrypt.org), that may issue for the name: issue records.", 1),
            "wildcardIssuers": issuers("Certificate authorities that may issue wildcard certificates: issuewild records. Absent, issue records govern wildcards too.", 0),
            "iodef": {"type": "string", "pattern": r"^(mailto:|https://)[^\s]+$", "maxLength": 255,
                      "description": "Where a certificate authority reports a refused request: an iodef record."},
        })
        .as_object()
        .unwrap()
        .clone(),
    );
    let mut ensure_input = zone_input(ensure);
    ensure_input["required"] = json!(["zone", "issuers"]);
    vec![
        operation("ensure-caa-records", "mutation", ensure_input, caa_output()),
        operation(
            "get-caa-records",
            "read",
            zone_input(name.clone()),
            caa_output(),
        ),
        operation(
            "remove-caa-records",
            "destructive",
            zone_input(name),
            caa_output(),
        ),
        operation(
            "ensure-signing",
            "mutation",
            zone_input(json!({})),
            signing_output(),
        ),
        operation(
            "get-signing-status",
            "read",
            zone_input(json!({})),
            signing_output(),
        ),
    ]
}

/// Whether `operation` belongs to this capability.
pub fn owns(operation: &str) -> bool {
    operation.starts_with(PREFIX)
}

// --- inputs ----------------------------------------------------------------------

/// A lowercase DNS name of at least two labels, without a trailing dot.
pub fn dns_name(raw: &str, what: &str) -> Result<String, String> {
    let name = raw.trim().trim_end_matches('.').to_ascii_lowercase();
    let label_ok = |l: &str| {
        (1..=63).contains(&l.len())
            && l.bytes()
                .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
            && !l.starts_with('-')
            && !l.ends_with('-')
    };
    if name.len() > 253 || name.split('.').count() < 2 || !name.split('.').all(label_ok) {
        return Err(format!(
            "{what} {} is not a DNS name",
            crate::goerr::quote(raw)
        ));
    }
    Ok(name)
}

fn text(args: &Map<String, J>, key: &str) -> Result<Option<String>, String> {
    match args.get(key) {
        None | Some(J::Null) => Ok(None),
        Some(J::String(s)) => Ok(Some(s.clone())),
        Some(_) => Err(format!("{key} must be a string")),
    }
}

fn names(args: &Map<String, J>, key: &str, min: usize) -> Result<Vec<String>, String> {
    let items = match args.get(key) {
        None | Some(J::Null) => Vec::new(),
        Some(J::Array(items)) => items.clone(),
        Some(_) => {
            return Err(format!(
                "{key} must be an array of certificate authority domains"
            ))
        }
    };
    if items.len() < min || items.len() > MAX_ISSUERS {
        return Err(format!(
            "{key} must name {min} to {MAX_ISSUERS} certificate authorities"
        ));
    }
    let mut out = BTreeSet::new();
    for item in items {
        let J::String(s) = item else {
            return Err(format!(
                "{key} must be an array of certificate authority domains"
            ));
        };
        out.insert(dns_name(&s, "certificate authority")?);
    }
    Ok(out.into_iter().collect())
}

/// The zone, checked against the one the provider serves, and the name in it.
fn target(api: &mut dyn ZoneApi, args: &Map<String, J>) -> Result<(String, String), String> {
    let zone = dns_name(&text(args, "zone")?.unwrap_or_default(), "zone")?;
    let served = dns_name(&api.zone_name()?, "served zone")?;
    if zone != served {
        return Err(format!(
            "zone {} is not served by this provider; it serves {}",
            crate::goerr::quote(&zone),
            crate::goerr::quote(&served)
        ));
    }
    let name = match text(args, "name")? {
        Some(raw) => dns_name(&raw, "name")?,
        None => zone.clone(),
    };
    if name != zone && !name.ends_with(&format!(".{zone}")) {
        return Err(format!(
            "name {} is not in zone {}",
            crate::goerr::quote(&name),
            crate::goerr::quote(&zone)
        ));
    }
    Ok((zone, name))
}

fn desired(args: &Map<String, J>) -> Result<BTreeSet<Caa>, String> {
    let record = |tag: &str, value: String| Caa {
        flags: 0,
        tag: tag.into(),
        value,
    };
    let mut set: BTreeSet<Caa> = names(args, "issuers", 1)?
        .into_iter()
        .map(|v| record("issue", v))
        .collect();
    set.extend(
        names(args, "wildcardIssuers", 0)?
            .into_iter()
            .map(|v| record("issuewild", v)),
    );
    if let Some(iodef) = text(args, "iodef")? {
        let iodef = iodef.trim().to_string();
        let scheme_ok = iodef.starts_with("mailto:") || iodef.starts_with("https://");
        if !scheme_ok
            || iodef.len() > 255
            || iodef.chars().any(|c| c.is_whitespace() || c.is_control())
        {
            return Err("iodef must be a mailto: or https:// URI of at most 255 characters".into());
        }
        set.insert(record("iodef", iodef));
    }
    Ok(set)
}

// --- the agent's CAA sets ----------------------------------------------------------

/// The CAA set the agent last wrote at each name, under the provider's state
/// directory.
pub struct Store {
    dir: PathBuf,
}

#[derive(Serialize, Deserialize)]
struct Written {
    zone: String,
    name: String,
    records: BTreeSet<Caa>,
}

impl Store {
    /// `$XDG_STATE_HOME/opute/providers/<provider>/dns-security`, with
    /// `~/.local/state` when `XDG_STATE_HOME` is unset.
    pub fn open(provider: &str) -> Result<Store, String> {
        let state = match std::env::var("XDG_STATE_HOME") {
            Ok(dir) if dir.starts_with('/') => PathBuf::from(dir),
            _ => {
                let home = std::env::var("HOME").unwrap_or_default();
                if !home.starts_with('/') {
                    return Err("DNS security state needs HOME or XDG_STATE_HOME".into());
                }
                Path::new(&home).join(".local/state")
            }
        };
        Ok(Store::at(
            state.join(format!("opute/providers/{provider}/dns-security")),
        ))
    }

    pub fn at(dir: PathBuf) -> Store {
        Store { dir }
    }

    /// Both are checked DNS names, so they are safe file names.
    fn path(&self, zone: &str, name: &str) -> PathBuf {
        self.dir.join(zone).join(format!("{name}.json"))
    }

    fn get(&self, zone: &str, name: &str) -> Result<BTreeSet<Caa>, String> {
        match std::fs::read(self.path(zone, name)) {
            Ok(body) => serde_json::from_slice::<Written>(&body)
                .map(|w| w.records)
                .map_err(|e| format!("read the CAA set written at {name}: {e}")),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(BTreeSet::new()),
            Err(e) => Err(format!("read the CAA set written at {name}: {e}")),
        }
    }

    /// Written to a private temporary, then renamed; an empty set is removed.
    fn put(&self, zone: &str, name: &str, records: &BTreeSet<Caa>) -> Result<(), String> {
        use std::io::Write;
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
        let path = self.path(zone, name);
        let failed =
            |what: &str, e: std::io::Error| format!("{what} the CAA set written at {name}: {e}");
        if records.is_empty() {
            return match std::fs::remove_file(&path) {
                Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(failed("remove", e)),
                _ => Ok(()),
            };
        }
        let dir = path.parent().expect("zone directory");
        std::fs::DirBuilder::new()
            .recursive(true)
            .mode(0o700)
            .create(dir)
            .map_err(|e| failed("create the directory of", e))?;
        let temporary = dir.join(format!(".{name}.{}.tmp", std::process::id()));
        let body = serde_json::to_vec_pretty(&Written {
            zone: zone.into(),
            name: name.into(),
            records: records.clone(),
        })
        .expect("CAA set");
        let written = std::fs::OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(0o600)
            .open(&temporary)
            .and_then(|mut file| file.write_all(&body).and_then(|_| file.sync_all()))
            .and_then(|_| std::fs::rename(&temporary, &path));
        if let Err(e) = written {
            let _ = std::fs::remove_file(&temporary);
            return Err(failed("write", e));
        }
        Ok(())
    }
}

// --- operations --------------------------------------------------------------------

fn describe(records: &[&LiveCaa]) -> String {
    records
        .iter()
        .map(|r| {
            format!(
                "{} {} {}",
                r.caa.flags,
                r.caa.tag,
                crate::goerr::quote(&r.caa.value)
            )
        })
        .collect::<Vec<_>>()
        .join(", ")
}

fn caa_result(zone: &str, name: &str, records: Vec<(Caa, bool)>, changed: Option<bool>) -> J {
    let mut out = json!({
        "contractVersion": CAPABILITY, "zone": zone, "name": name,
        "records": records.into_iter().map(|(c, ours)| json!({
            "flags": c.flags, "tag": c.tag, "value": c.value, "setByAgent": ours,
        })).collect::<Vec<_>>(),
    });
    if let Some(changed) = changed {
        out["changed"] = J::Bool(changed);
    }
    out
}

/// Refuses while a live record is one the agent did not set.
fn refuse_foreign(
    name: &str,
    live: &[LiveCaa],
    ours: &BTreeSet<Caa>,
    verb: &str,
) -> Result<(), String> {
    let foreign: Vec<&LiveCaa> = live.iter().filter(|r| !ours.contains(&r.caa)).collect();
    if foreign.is_empty() {
        return Ok(());
    }
    Err(format!(
        "refused: {name} has CAA records the agent did not set ({}); the agent does not {verb} them",
        describe(&foreign)
    ))
}

fn ensure_caa(api: &mut dyn ZoneApi, store: &Store, args: &Map<String, J>) -> Result<J, String> {
    let (zone, name) = target(api, args)?;
    let want = desired(args)?;
    let live = api.list_caa(&name)?;
    let recorded = store.get(&zone, &name)?;
    refuse_foreign(&name, &live, &recorded, "replace")?;
    let mut ours: BTreeSet<Caa> = live.iter().map(|r| r.caa.clone()).collect();
    let mut changed = false;
    // Additions first, so the name never has an empty set in between.
    let mut outcome = Ok(());
    for caa in want
        .iter()
        .filter(|c| !ours.contains(*c))
        .cloned()
        .collect::<Vec<_>>()
    {
        if let Err(e) = api.create_caa(&name, &caa) {
            outcome = Err(e);
            break;
        }
        ours.insert(caa);
        changed = true;
    }
    if outcome.is_ok() {
        for record in live.iter().filter(|r| !want.contains(&r.caa)) {
            if let Err(e) = api.delete_caa(record) {
                outcome = Err(e);
                break;
            }
            ours.remove(&record.caa);
            changed = true;
        }
    }
    // What was written is the agent's, even when a later step failed.
    store.put(&zone, &name, &ours)?;
    outcome?;
    let records = ours.into_iter().map(|c| (c, true)).collect();
    Ok(caa_result(&zone, &name, records, Some(changed)))
}

fn get_caa(api: &mut dyn ZoneApi, store: &Store, args: &Map<String, J>) -> Result<J, String> {
    let (zone, name) = target(api, args)?;
    let live = api.list_caa(&name)?;
    let recorded = store.get(&zone, &name)?;
    let mut records: Vec<(Caa, bool)> = live
        .into_iter()
        .map(|r| {
            let ours = recorded.contains(&r.caa);
            (r.caa, ours)
        })
        .collect();
    records.sort();
    Ok(caa_result(&zone, &name, records, None))
}

fn remove_caa(api: &mut dyn ZoneApi, store: &Store, args: &Map<String, J>) -> Result<J, String> {
    let (zone, name) = target(api, args)?;
    let live = api.list_caa(&name)?;
    let recorded = store.get(&zone, &name)?;
    refuse_foreign(&name, &live, &recorded, "remove")?;
    let mut ours: BTreeSet<Caa> = live.iter().map(|r| r.caa.clone()).collect();
    let mut removed = Vec::new();
    let mut outcome = Ok(());
    for record in &live {
        if let Err(e) = api.delete_caa(record) {
            outcome = Err(e);
            break;
        }
        ours.remove(&record.caa);
        removed.push((record.caa.clone(), true));
    }
    store.put(&zone, &name, &ours)?;
    outcome?;
    let changed = !removed.is_empty();
    Ok(caa_result(&zone, &name, removed, Some(changed)))
}

fn signing_result(zone: &str, state: &SigningState, changed: Option<bool>) -> Result<J, String> {
    let status = match state.signing {
        Signing::Off => "off",
        Signing::Pending => "pending",
        Signing::Active => "active",
        Signing::TurningOff => "off",
    };
    let mut out = json!({
        "contractVersion": CAPABILITY, "zone": zone, "status": status,
        "providerStatus": state.provider_status,
    });
    if let Some(changed) = changed {
        out["changed"] = J::Bool(changed);
    }
    if let Some(ds) = &state.ds {
        let record = format!(
            "{zone}. IN DS {} {} {} {}",
            ds.key_tag, ds.algorithm, ds.digest_type, ds.digest
        );
        out["ds"] = json!({"keyTag": ds.key_tag, "algorithm": ds.algorithm,
                           "digestType": ds.digest_type, "digest": ds.digest, "record": record});
        if state.signing == Signing::Pending {
            out["registrarStep"] = J::String(format!(
                "add the DS record to {zone} at its registrar; the status becomes active once the parent zone publishes it"
            ));
        }
    }
    Ok(out)
}

fn ensure_signing(api: &mut dyn ZoneApi, args: &Map<String, J>) -> Result<J, String> {
    let (zone, _) = target(api, args)?;
    let state = api.signing()?;
    match state.signing {
        Signing::TurningOff => Err(format!(
            "refused: signing for {zone} is being turned off at the provider; ensure-signing does not reverse that"
        )),
        Signing::Off => signing_result(&zone, &api.turn_signing_on()?, Some(true)),
        Signing::Pending | Signing::Active => signing_result(&zone, &state, Some(false)),
    }
}

fn get_signing(api: &mut dyn ZoneApi, args: &Map<String, J>) -> Result<J, String> {
    let (zone, _) = target(api, args)?;
    signing_result(&zone, &api.signing()?, None)
}

/// Runs one of the capability's operations. Nothing changes before every
/// input check has passed.
pub fn dispatch(
    api: &mut dyn ZoneApi,
    store: &Store,
    operation: &str,
    args: &Map<String, J>,
) -> Result<J, String> {
    let allowed: &[&str] = match operation.strip_prefix(PREFIX) {
        Some("ensure-caa-records") => &["zone", "name", "issuers", "wildcardIssuers", "iodef"],
        Some("get-caa-records" | "remove-caa-records") => &["zone", "name"],
        Some("ensure-signing" | "get-signing-status") => &["zone"],
        _ => {
            return Err(format!(
                "unknown DNS security operation {}",
                crate::goerr::quote(operation)
            ))
        }
    };
    if let Some(key) = args.keys().find(|k| !allowed.contains(&k.as_str())) {
        return Err(format!(
            "{operation} does not take {}",
            crate::goerr::quote(key)
        ));
    }
    match &operation[PREFIX.len()..] {
        "ensure-caa-records" => ensure_caa(api, store, args),
        "get-caa-records" => get_caa(api, store, args),
        "remove-caa-records" => remove_caa(api, store, args),
        "ensure-signing" => ensure_signing(api, args),
        _ => get_signing(api, args),
    }
}

#[cfg(test)]
mod tests;
